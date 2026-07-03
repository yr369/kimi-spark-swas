"""
Tiered AI triage with model rotation.

Logic:
1. Call cheap model (gemini-2.5-flash) for initial triage
2. If confidence < 0.6, escalate to pro model (gemini-2.5-pro)
3. If any model fails due to token exhaustion, auto-rotate to next available model
4. Retry 3 times on server errors with exponential backoff
"""

import json
import logging
import asyncio
from model_rotator import get_model_rotator, ModelCallError

logger = logging.getLogger("swas.triage")

CHEAP_MODEL = "gemini-2.5-flash"
ESCALATION_MODEL = "gemini-2.5-pro"


def _build_prompt(
    tool_name: str,
    vuln_type: str,
    evidence: str,
    target_type: str,
    past_outcomes: list[dict],
    vrt_sample: str,
) -> str:
    evidence_capped = (evidence or "")[:2000]

    history_block = ""
    if past_outcomes:
        history_block = "\nPast outcomes for similar findings:\n"
        for o in past_outcomes[:5]:
            history_block += f"- {o['outcome']}" + (f" (notes: {o['notes']})" if o.get("notes") else "") + "\n"

    return f"""You are a bug bounty triage assistant. Analyze the finding below and produce a structured assessment.

Finding:
- Tool: {tool_name}
- Vulnerability type: {vuln_type}
- Target type: {target_type}
- Evidence:
{evidence_capped}

{vrt_sample}
{history_block}

Provide a JSON object with these fields:
- "confidence": float between 0.0 and 1.0 (how sure you are this is a real, reportable issue)
- "severity": one of "critical", "high", "medium", "low", "info", or "unknown"
- "reasoning": concise explanation (max 3 sentences)
- "vrt_category": best matching VRT path like "broken_access_control > idor" or null

Output ONLY the JSON object. No markdown fences, no extra text.
"""


def _parse_response(text: str) -> dict:
    """Parse the model's JSON response."""
    # Strip markdown fences if present
    import re
    cleaned = re.sub(r"^```json\s*", "", text.strip())
    cleaned = re.sub(r"```\s*$", "", cleaned)

    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError:
        # Try extracting JSON from surrounding text
        match = re.search(r'\{[^{}]*\}', text)
        if match:
            try:
                parsed = json.loads(match.group())
            except json.JSONDecodeError:
                raise ValueError(f"Could not parse JSON from response: {text[:200]}")
        else:
            raise ValueError(f"No JSON found in response: {text[:200]}")

    return {
        "confidence": float(parsed.get("confidence", 0.5)),
        "severity": parsed.get("severity", "unknown"),
        "reasoning": str(parsed.get("reasoning", "No reasoning provided.")),
        "vrt_category": parsed.get("vrt_category") if parsed.get("vrt_category") else None,
    }


async def triage_finding(
    tool_name: str,
    vuln_type: str,
    evidence: str,
    target_type: str,
    past_outcomes: list[dict],
    vrt_sample: str,
) -> dict:
    """
    Run tiered triage with model rotation.
    Returns dict with: confidence, severity, reasoning, vrt_category, model_used
    """
    prompt = _build_prompt(tool_name, vuln_type, evidence, target_type, past_outcomes, vrt_sample)
    rotator = get_model_rotator()

    # --- Tier 1: Cheap model ---
    try:
        result = await rotator.call_gemini_with_rotation(
            prompt=prompt,
            task_type="triage_cheap",
            temperature=0.2,
            max_output_tokens=1024,
            prefer_cheap=True,
        )
        parsed = _parse_response(result["text"])
        parsed["model_used"] = result.get("model_used", CHEAP_MODEL)

    except ModelCallError as e:
        logger.error("All models failed for cheap triage: %s", e)
        return {
            "confidence": 0.0,
            "severity": "unknown",
            "reasoning": f"Triage failed: {e}",
            "vrt_category": None,
            "model_used": "failed",
        }

    # --- Tier 2: Escalation if confidence is low ---
    if parsed["confidence"] < 0.6:
        logger.info(
            "Confidence %.2f < 0.6 — escalating to pro model for tool=%s vuln=%s",
            parsed["confidence"], tool_name, vuln_type,
        )
        try:
            result = await rotator.call_gemini_with_rotation(
                prompt=prompt,
                task_type="triage_escalation",
                temperature=0.1,
                max_output_tokens=1024,
                prefer_cheap=False,  # Will pick pro model if available
            )
            escalated = _parse_response(result["text"])
            escalated["model_used"] = result.get("model_used", ESCALATION_MODEL)
            logger.info(
                "Escalation complete: confidence %.2f → %.2f (model=%s)",
                parsed["confidence"], escalated["confidence"], escalated["model_used"],
            )
            return escalated

        except ModelCallError as e:
            logger.warning("Escalation failed, falling back to cheap result: %s", e)
            return parsed

    return parsed
