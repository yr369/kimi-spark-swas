"""
Submission readiness checklist — 5 checks before a finding is flagged ready.
Enforced by RULE-10: AI-generated reports without manual verification are
explicitly rejected by real bug bounty programs.
"""

from database import get_pool


async def check_readiness(finding_id: int) -> dict:
    """
    Run 5 readiness checks on a finding.
    Returns dict with: ready (bool), failed_checks (list of str).
    """
    pool = await get_pool()
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            SELECT f.severity, f.evidence, f.status,
                   st.in_scope, st.target_type
            FROM findings f
            JOIN scope_targets st ON f.target_id = st.id
            WHERE f.id = $1
            """,
            finding_id,
        )

    if row is None:
        return {"ready": False, "failed_checks": ["Finding not found"]}

    checks = [
        ("severity_triaged", row["severity"] not in (None, "unknown")),
        ("has_evidence", len(row["evidence"] or "") >= 20),
        ("still_in_scope", row["in_scope"] == True),
        ("not_already_handled", row["status"] not in ("submitted", "dismissed")),
        ("severity_worth_reporting", row["severity"] != "info"),
    ]

    failed = []
    for name, passed in checks:
        if not passed:
            failed.append(_human_readable(name, row))

    return {"ready": len(failed) == 0, "failed_checks": failed}


def _human_readable(check_name: str, row) -> str:
    mapping = {
        "severity_triaged": "Severity has not been triaged (still 'unknown')",
        "has_evidence": "Evidence is too short (< 20 characters)",
        "still_in_scope": "Target is no longer in scope",
        "not_already_handled": f"Finding is already '{row['status']}'",
        "severity_worth_reporting": "Severity is 'info' — not worth submitting alone",
    }
    return mapping.get(check_name, check_name)
