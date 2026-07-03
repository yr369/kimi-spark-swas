"""
Phase-run state tracking — crash-recovery via Postgres.
Every pipeline phase writes checkpoints before and after execution.
"""

from datetime import datetime, timezone
from database import get_pool


PHASES = ["recon", "probe", "fuzz", "scan", "notify"]


async def create_phase_runs(project_id: int, target_id: int):
    """Insert 5 phase_run rows for a new target."""
    pool = await get_pool()
    async with pool.acquire() as conn:
        for phase in PHASES:
            await conn.execute(
                """
                INSERT INTO phase_runs (project_id, target_id, phase_name, status)
                VALUES ($1, $2, $3, 'pending')
                """,
                project_id, target_id, phase,
            )


async def mark_phase(project_id: int, target_id: int, phase: str, status: str,
                     error_message: str | None = None):
    """Atomic update of a phase_run row."""
    pool = await get_pool()
    async with pool.acquire() as conn:
        if status == "in_progress":
            await conn.execute(
                """
                UPDATE phase_runs
                SET status = $4, started_at = $5, error_message = NULL
                WHERE project_id = $1 AND target_id = $2 AND phase_name = $3
                """,
                project_id, target_id, phase, status,
                datetime.now(timezone.utc),
            )
        elif status in ("completed", "failed", "needs_attention"):
            await conn.execute(
                """
                UPDATE phase_runs
                SET status = $4, completed_at = $5, error_message = $6,
                    retry_count = retry_count + 1
                WHERE project_id = $1 AND target_id = $2 AND phase_name = $3
                """,
                project_id, target_id, phase, status,
                datetime.now(timezone.utc), error_message,
            )
        else:
            await conn.execute(
                """
                UPDATE phase_runs
                SET status = $4
                WHERE project_id = $1 AND target_id = $2 AND phase_name = $3
                """,
                project_id, target_id, phase, status,
            )


async def get_phase_runs(project_id: int) -> list[dict]:
    pool = await get_pool()
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            """
            SELECT id, project_id, target_id, phase_name, status,
                   started_at, completed_at, error_message, retry_count, created_at
            FROM phase_runs
            WHERE project_id = $1
            ORDER BY created_at DESC
            """,
            project_id,
        )
    return [dict(r) for r in rows]


async def mark_remaining_phases_skipped(project_id: int, target_id: int,
                                        from_phase: str):
    """After early-abort (e.g. empty probe), mark later phases as completed."""
    pool = await get_pool()
    idx = PHASES.index(from_phase)
    skipped = PHASES[idx + 1:]
    async with pool.acquire() as conn:
        for phase in skipped:
            await conn.execute(
                """
                UPDATE phase_runs
                SET status = 'completed', completed_at = $4, error_message = 'skipped (early abort)'
                WHERE project_id = $1 AND target_id = $2 AND phase_name = $3
                """,
                project_id, target_id, phase,
                datetime.now(timezone.utc),
            )
