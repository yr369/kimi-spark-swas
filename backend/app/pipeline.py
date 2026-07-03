"""
5-phase pipeline orchestrator.

Phase 1 — RECON:    subfinder
Phase 2 — PROBE:    httpx-pd + gau + waybackurls
Phase 3 — FUZZ:     arjun (conditional on live hosts)
Phase 4 — SCAN:     nuclei + dalfox (conditional) + sqlmap (conditional)
Phase 5 — NOTIFY:   notify (if configured)

Every phase writes checkpoints before and after.
"""

import os
import json
import logging
from pathlib import Path

from database import get_pool
from checkpoint import (
    create_phase_runs,
    mark_phase,
    mark_remaining_phases_skipped,
    PHASES,
)
from tools import (
    run_subfinder,
    run_httpx,
    run_gau,
    run_waybackurls,
    run_nuclei,
    run_arjun,
    run_dalfox,
    run_sqlmap,
    run_notify,
)
from fp_filter import is_false_positive

logger = logging.getLogger("swas.pipeline")

SCAN_DATA_DIR = Path("/data/scans")


async def run_pipeline(project_id: int, target_id: int, target: str):
    """Execute the full 5-phase pipeline for a single target."""
    await create_phase_runs(project_id, target_id)

    domain = target.strip().lower()
    live_hosts: list[str] = []
    tech_stack: dict[str, list[str]] = {}
    discovered_urls: list[str] = []
    params_found: dict[str, bool] = {}

    # ------------------------------------------------------------------
    # Phase 1 — RECON
    # ------------------------------------------------------------------
    await mark_phase(project_id, target_id, "recon", "in_progress")
    try:
        subdomains_raw = await run_subfinder(domain)
        subdomains = [s.strip() for s in subdomains_raw.splitlines() if s.strip()]
        if domain not in subdomains:
            subdomains.insert(0, domain)  # Always scan the root domain
        logger.info("[recon] Found %d subdomains for %s", len(subdomains), domain)
        await mark_phase(project_id, target_id, "recon", "completed")
    except Exception as e:
        logger.exception("[recon] Failed for %s: %s", domain, e)
        await mark_phase(project_id, target_id, "recon", "failed", str(e))
        subdomains = [domain]  # Fallback to just the root domain

    # ------------------------------------------------------------------
    # Phase 2 — PROBE
    # ------------------------------------------------------------------
    await mark_phase(project_id, target_id, "probe", "in_progress")
    try:
        httpx_out = await run_httpx(subdomains)
        for line in httpx_out.strip().splitlines():
            if not line.strip():
                continue
            try:
                obj = json.loads(line)
                url = obj.get("url", "")
                if url:
                    live_hosts.append(url)
                    tech_stack[url] = obj.get("tech", [])
            except json.JSONDecodeError:
                # Plain text fallback
                live_hosts.append(line.strip())

        # Fetch URLs from gau and waybackurls
        gau_out = await run_gau(domain)
        wb_out = await run_waybackurls(domain)
        discovered_urls = list(set(
            gau_out.splitlines() + wb_out.splitlines()
        ))

        logger.info("[probe] %d live hosts for %s", len(live_hosts), domain)
        await mark_phase(project_id, target_id, "probe", "completed")

    except Exception as e:
        logger.exception("[probe] Failed for %s: %s", domain, e)
        await mark_phase(project_id, target_id, "probe", "failed", str(e))

    # EARLY ABORT: no live hosts → skip remaining phases
    if not live_hosts:
        logger.info("[probe] No live hosts for %s — skipping remaining phases", domain)
        await mark_remaining_phases_skipped(project_id, target_id, "probe")
        return

    # SCOPE DRIFT: re-read in_scope before continuing
    pool = await get_pool()
    async with pool.acquire() as conn:
        scope_row = await conn.fetchrow(
            "SELECT in_scope FROM scope_targets WHERE id = $1", target_id
        )
    if scope_row and not scope_row["in_scope"]:
        logger.info("Target %s went out of scope — halting pipeline", domain)
        await mark_remaining_phases_skipped(project_id, target_id, "probe")
        return

    # ------------------------------------------------------------------
    # Phase 3 — FUZZ
    # ------------------------------------------------------------------
    await mark_phase(project_id, target_id, "fuzz", "in_progress")
    try:
        for host in live_hosts:
            try:
                arjun_out = await run_arjun(host)
                if arjun_out.strip():
                    params_found[host] = True
            except Exception as e:
                logger.exception("[fuzz] arjun failed for %s: %s", host, e)
        logger.info("[fuzz] Found params on %d hosts", len(params_found))
        await mark_phase(project_id, target_id, "fuzz", "completed")
    except Exception as e:
        logger.exception("[fuzz] Failed for %s: %s", domain, e)
        await mark_phase(project_id, target_id, "fuzz", "failed", str(e))

    # ------------------------------------------------------------------
    # Phase 4 — SCAN
    # ------------------------------------------------------------------
    await mark_phase(project_id, target_id, "scan", "in_progress")
    try:
        for host in live_hosts:
            # Always run nuclei
            try:
                nuc_out = await run_nuclei(host)
                await _store_findings(project_id, target_id, "nuclei", nuc_out, host)
            except Exception as e:
                logger.exception("[scan] nuclei failed for %s: %s", host, e)

            # Conditional: dalfox only if params found
            if params_found.get(host):
                try:
                    dal_out = await run_dalfox(host)
                    await _store_findings(project_id, target_id, "dalfox", dal_out, host)
                except Exception as e:
                    logger.exception("[scan] dalfox failed for %s: %s", host, e)

                # Conditional: sqlmap only if params found (RULE-04)
                try:
                    sql_out = await run_sqlmap(host)
                    await _store_findings(project_id, target_id, "sqlmap", sql_out, host)
                except Exception as e:
                    logger.exception("[scan] sqlmap failed for %s: %s", host, e)

        logger.info("[scan] Completed for %s", domain)
        await mark_phase(project_id, target_id, "scan", "completed")

    except Exception as e:
        logger.exception("[scan] Failed for %s: %s", domain, e)
        await mark_phase(project_id, target_id, "scan", "failed", str(e))

    # ------------------------------------------------------------------
    # Phase 5 — NOTIFY
    # ------------------------------------------------------------------
    await mark_phase(project_id, target_id, "notify", "in_progress")
    try:
        msg = f"SWAS scan complete for {domain}. Check findings in dashboard."
        await run_notify(msg)
        await mark_phase(project_id, target_id, "notify", "completed")
    except Exception as e:
        logger.exception("[notify] Failed: %s", e)
        await mark_phase(project_id, target_id, "notify", "failed", str(e))


async def _store_findings(project_id: int, target_id: int, tool: str,
                          raw_output: str, host: str):
    """Parse tool output and store individual findings."""
    if not raw_output.strip():
        return

    pool = await get_pool()
    lines = raw_output.strip().splitlines()

    for line in lines:
        line = line.strip()
        if not line:
            continue

        # Parse severity from nuclei output format:
        # [template-name] [protocol] [severity] url
        severity = "unknown"
        vuln_type = "unknown"

        if tool == "nuclei":
            parts = line.split("]")
            if len(parts) >= 3:
                # severity is typically in the 3rd bracket
                sev_part = parts[2].strip(" [").lower()
                if sev_part in ("critical", "high", "medium", "low", "info"):
                    severity = sev_part
                vuln_type = parts[0].strip(" []")
            evidence = line
        elif tool == "dalfox":
            severity = "high"  # XSS findings from dalfox
            vuln_type = "xss"
            evidence = line
        elif tool == "sqlmap":
            severity = "critical"  # SQL injection
            vuln_type = "sql_injection"
            evidence = line[:2000]
        else:
            evidence = line

        # FP filter (RULE-04 enforcement)
        if is_false_positive(tool, vuln_type, evidence):
            logger.debug("FP filtered: %s %s on %s", tool, vuln_type, host)
            continue

        # Write to DB (RULE-06: checkpoints before/after)
        try:
            async with pool.acquire() as conn:
                await conn.execute(
                    """
                    INSERT INTO findings
                        (project_id, target_id, tool_name, vuln_type, severity, evidence)
                    VALUES ($1, $2, $3, $4, $5, $6)
                    """,
                    project_id, target_id, tool, vuln_type, severity, evidence,
                )
        except Exception as e:
            logger.exception("Failed to store finding: %s", e)
