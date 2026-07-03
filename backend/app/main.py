"""
SWAS mk-4 — FastAPI application with all 21 endpoints.
Lifespan: asyncpg pool init/close.
"""

import os
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from database import init_pool, close_pool
from models import (
    ProjectCreate,
    ProjectOut,
    ScopeTargetCreate,
    ScopeTargetOut,
    ParseTextRequest,
    ConfirmScopeRequest,
    PhaseRunOut,
    FindingOut,
    TriageResult,
    ReadinessCheck,
    OutcomeCreate,
    SignatureStats,
)
from checkpoint import get_phase_runs, mark_phase
from pipeline import run_pipeline
from scope_parser import parse_scope_text
from triage import triage_finding
from readiness import check_readiness
from fp_filter import is_false_positive
from vrt import get_vrt_sample
from model_rotator import get_model_rotator

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logger = logging.getLogger("swas.main")

# ---------------------------------------------------------------------------
# Lifespan
# ---------------------------------------------------------------------------

@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Starting up — connecting to Postgres")
    await init_pool()
    yield
    logger.info("Shutting down — closing pool")
    await close_pool()

# ---------------------------------------------------------------------------
# App
# ---------------------------------------------------------------------------

app = FastAPI(title="SWAS mk-4", version="0.4.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=os.environ.get("ALLOWED_ORIGINS", "http://localhost,http://localhost:5173").split(","),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

from database import get_pool  # local import after init

async def _get_projects(pool, extra_where: str = "", *args):
    rows = await pool.fetch(
        f"SELECT id, name, platform, status, created_at FROM projects {extra_where} ORDER BY created_at DESC",
        *args,
    )
    return [dict(r) for r in rows]


# ---------------------------------------------------------------------------
# 1. Health
# ---------------------------------------------------------------------------

@app.get("/api/health")
async def health():
    try:
        pool = await get_pool()
        async with pool.acquire() as conn:
            await conn.fetchval("SELECT 1")
        return {"status": "ok", "postgres": True}
    except Exception:
        return {"status": "degraded", "postgres": False}


@app.get("/api/health/models")
async def health_models():
    """Check AI model rotation status."""
    rotator = get_model_rotator()
    return rotator.get_status()


# ---------------------------------------------------------------------------
# 2-5. Projects
# ---------------------------------------------------------------------------

@app.post("/api/projects")
async def create_project(payload: ProjectCreate):
    pool = await get_pool()
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            "INSERT INTO projects (name, platform) VALUES ($1, $2) RETURNING *",
            payload.name, payload.platform,
        )
    return dict(row)


@app.get("/api/projects")
async def list_projects():
    pool = await get_pool()
    return await _get_projects(pool)


@app.get("/api/projects/{project_id}")
async def get_project(project_id: int):
    pool = await get_pool()
    async with pool.acquire() as conn:
        row = await conn.fetchrow("SELECT * FROM projects WHERE id = $1", project_id)
    if not row:
        raise HTTPException(status_code=404, detail="Project not found")
    return dict(row)


# ---------------------------------------------------------------------------
# 6-7. Scope Targets
# ---------------------------------------------------------------------------

@app.post("/api/projects/{project_id}/scope")
async def add_scope_target(project_id: int, payload: ScopeTargetCreate):
    pool = await get_pool()
    async with pool.acquire() as conn:
        # Verify project exists
        proj = await conn.fetchrow("SELECT 1 FROM projects WHERE id = $1", project_id)
        if not proj:
            raise HTTPException(status_code=404, detail="Project not found")
        row = await conn.fetchrow(
            """
            INSERT INTO scope_targets (project_id, target, target_type, in_scope, reward_range, notes)
            VALUES ($1, $2, $3, $4, $5, $6) RETURNING *
            """,
            project_id, payload.target, payload.target_type,
            payload.in_scope, payload.reward_range, payload.notes,
        )
    return dict(row)


@app.get("/api/projects/{project_id}/scope")
async def list_scope(project_id: int):
    pool = await get_pool()
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            "SELECT * FROM scope_targets WHERE project_id = $1 ORDER BY id",
            project_id,
        )
    return [dict(r) for r in rows]


# ---------------------------------------------------------------------------
# 8-10. Scope Intake (AI parsing)
# ---------------------------------------------------------------------------

@app.post("/api/scope/parse-text")
async def parse_text(payload: ParseTextRequest):
    targets = await parse_scope_text(payload.platform, payload.raw_text)
    return {"targets": targets, "count": len(targets)}


@app.post("/api/scope/parse-file")
async def parse_file(payload: dict):
    """Accepts {platform, filename, content} — content is raw text."""
    platform = payload.get("platform", "bugcrowd")
    content = payload.get("content", "")
    if not content:
        raise HTTPException(status_code=400, detail="Empty file content")
    targets = await parse_scope_text(platform, content)
    return {"targets": targets, "count": len(targets)}


@app.post("/api/scope/confirm")
async def confirm_scope(payload: ConfirmScopeRequest):
    """Create project + insert all scope targets in one transaction."""
    pool = await get_pool()
    async with pool.acquire() as conn:
        async with conn.transaction():
            proj = await conn.fetchrow(
                "INSERT INTO projects (name, platform) VALUES ($1, $2) RETURNING *",
                payload.project_name, payload.platform,
            )
            project_id = proj["id"]
            for t in payload.targets:
                await conn.execute(
                    """
                    INSERT INTO scope_targets (project_id, target, target_type, in_scope)
                    VALUES ($1, $2, $3, $4)
                    """,
                    project_id, t.target, t.target_type, t.in_scope,
                )
    return {"project_id": project_id, "targets_added": len(payload.targets)}


# ---------------------------------------------------------------------------
# 11. Findings
# ---------------------------------------------------------------------------

@app.get("/api/projects/{project_id}/findings")
async def list_findings(project_id: int):
    pool = await get_pool()
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            """
            SELECT f.*, st.target as target_name
            FROM findings f
            JOIN scope_targets st ON f.target_id = st.id
            WHERE f.project_id = $1
            ORDER BY
                CASE f.severity
                    WHEN 'critical' THEN 1
                    WHEN 'high' THEN 2
                    WHEN 'medium' THEN 3
                    WHEN 'low' THEN 4
                    WHEN 'info' THEN 5
                    ELSE 6
                END,
                f.created_at DESC
            """,
            project_id,
        )
    return [dict(r) for r in rows]


# ---------------------------------------------------------------------------
# 12-13. Triage
# ---------------------------------------------------------------------------

@app.post("/api/findings/{finding_id}/triage")
async def triage_endpoint(finding_id: int):
    pool = await get_pool()
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            SELECT f.*, st.target_type
            FROM findings f
            JOIN scope_targets st ON f.target_id = st.id
            WHERE f.id = $1
            """,
            finding_id,
        )
    if not row:
        raise HTTPException(status_code=404, detail="Finding not found")

    # Fetch past outcomes for this signature
    signature = f"{row['tool_name']}:{row['vuln_type']}:{row['target_type']}"
    async with pool.acquire() as conn:
        past = await conn.fetch(
            "SELECT outcome, notes FROM finding_outcomes WHERE signature = $1 ORDER BY recorded_at DESC LIMIT 5",
            signature,
        )

    # Fetch VRT sample
    vrt = await get_vrt_sample(max_entries=40)

    # Run triage with model rotation
    result = await triage_finding(
        tool_name=row["tool_name"],
        vuln_type=row["vuln_type"],
        evidence=row["evidence"] or "",
        target_type=row["target_type"] or "unknown",
        past_outcomes=[dict(r) for r in past],
        vrt_sample=vrt,
    )

    # Update finding with triage results
    async with pool.acquire() as conn:
        await conn.execute(
            """
            UPDATE findings
            SET severity = $2, evidence = COALESCE(evidence, '') || E'\n\n[Triage] ' || $3
            WHERE id = $1
            """,
            finding_id,
            result["severity"],
            f"Confidence: {result['confidence']:.0%} ({result['model_used']})\nReasoning: {result['reasoning']}",
        )

    return {
        "confidence": result["confidence"],
        "model_used": result["model_used"],
        "severity": result["severity"],
        "reasoning": result["reasoning"],
        "vrt_category": result.get("vrt_category"),
    }


@app.post("/api/projects/{project_id}/triage-all")
async def triage_all(project_id: int):
    """Triage all untriaged findings for a project."""
    pool = await get_pool()
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            "SELECT id FROM findings WHERE project_id = $1 AND severity = 'unknown'",
            project_id,
        )

    triaged = 0
    for row in rows:
        try:
            await triage_endpoint(row["id"])
            triaged += 1
        except Exception as e:
            logger.exception("Triage failed for finding %d: %s", row["id"], e)

    return {"triaged": triaged, "total": len(rows)}


# ---------------------------------------------------------------------------
# 14. Readiness
# ---------------------------------------------------------------------------

@app.get("/api/findings/{finding_id}/readiness")
async def readiness_endpoint(finding_id: int):
    result = await check_readiness(finding_id)
    return result


# ---------------------------------------------------------------------------
# 15-16. Outcomes
# ---------------------------------------------------------------------------

@app.post("/api/outcomes")
async def log_outcome(payload: OutcomeCreate):
    pool = await get_pool()
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            INSERT INTO finding_outcomes (finding_id, signature, outcome, platform, notes)
            VALUES ($1, $2, $3, $4, $5) RETURNING *
            """,
            payload.finding_id, payload.signature, payload.outcome,
            payload.platform, payload.notes,
        )
    return dict(row)


@app.get("/api/outcomes/signature-stats")
async def signature_stats(signature: str = ""):
    pool = await get_pool()
    async with pool.acquire() as conn:
        if signature:
            rows = await conn.fetch(
                """
                SELECT outcome, COUNT(*) as cnt
                FROM finding_outcomes
                WHERE signature = $1
                GROUP BY outcome
                """,
                signature,
            )
            total = sum(r["cnt"] for r in rows)
            return {
                "signature": signature,
                "total": total,
                "breakdown": {r["outcome"]: r["cnt"] for r in rows},
            }
        else:
            rows = await conn.fetch(
                """
                SELECT signature, outcome, COUNT(*) as cnt
                FROM finding_outcomes
                GROUP BY signature, outcome
                ORDER BY COUNT(*) DESC
                LIMIT 100
                """
            )
    return [dict(r) for r in rows]


# ---------------------------------------------------------------------------
# 17. Scan trigger
# ---------------------------------------------------------------------------

@app.post("/api/projects/{project_id}/scan")
async def start_scan(project_id: int):
    pool = await get_pool()
    async with pool.acquire() as conn:
        # Verify project exists
        proj = await conn.fetchrow("SELECT * FROM projects WHERE id = $1", project_id)
        if not proj:
            raise HTTPException(status_code=404, detail="Project not found")

        # Get in-scope targets
        targets = await conn.fetch(
            "SELECT id, target FROM scope_targets WHERE project_id = $1 AND in_scope = true",
            project_id,
        )

    if not targets:
        raise HTTPException(status_code=400, detail="No in-scope targets to scan")

    # Update project status
    async with pool.acquire() as conn:
        await conn.execute(
            "UPDATE projects SET status = 'scanning' WHERE id = $1",
            project_id,
        )

    # Launch pipeline tasks in background
    import asyncio
    for t in targets:
        asyncio.create_task(
            _run_pipeline_safe(project_id, t["id"], t["target"])
        )

    return {"message": "Scan started", "targets": len(targets)}


async def _run_pipeline_safe(project_id: int, target_id: int, target: str):
    """Wrapper that catches all pipeline exceptions."""
    try:
        await run_pipeline(project_id, target_id, target)
    except Exception as e:
        logger.exception("Pipeline crashed for target %s: %s", target, e)
    finally:
        # Mark project as completed when all phase runs are done
        try:
            pool = await get_pool()
            async with pool.acquire() as conn:
                pending = await conn.fetchval(
                    """
                    SELECT COUNT(*) FROM phase_runs
                    WHERE project_id = $1 AND status IN ('pending', 'in_progress')
                    """,
                    project_id,
                )
                if pending == 0:
                    await conn.execute(
                        "UPDATE projects SET status = 'completed' WHERE id = $1",
                        project_id,
                    )
        except Exception:
            pass


# ---------------------------------------------------------------------------
# 18. Phase Runs
# ---------------------------------------------------------------------------

@app.get("/api/projects/{project_id}/phase-runs")
async def list_phase_runs(project_id: int):
    runs = await get_phase_runs(project_id)
    return runs


# ---------------------------------------------------------------------------
# Main entrypoint (for uvicorn)
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
