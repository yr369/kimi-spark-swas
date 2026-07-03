"""
Gemini-powered scope text → structured targets.
Uses the model rotator to handle token exhaustion gracefully.
"""

import json
import logging
import re
from model_rotator import get_model_rotator, ModelCallError

logger = logging.getLogger("swas.scope_parser")


def _build_prompt(platform: str, raw_text: str) -> str:
    # Cap text to avoid huge prompts on OCI free tier
    capped = raw_text[:8000]
    return f"""You are a bug bounty scope parser. Extract every in-scope target from the text below.

Program platform: {platform}

Rules:
- Include websites, APIs, mobile apps (package names / bundle IDs), and hardware targets.
- Flag each target with its type: website, api, mobile, hardware, or unknown.
- If a target looks like a wildcard domain (*.example.com), list both the wildcard AND the bare domain.
- If a target has no sensitive actions (e.g., static marketing site), still include it but set in_scope=false.
- Exclude anything in an "Out of Scope" or "Excluded" section.
- Do NOT include staging/dev subdomains unless they are explicitly listed as in-scope.

Output ONLY a JSON array. No markdown fences, no commentary:
[
  {{"target": "example.com", "target_type": "website", "in_scope": true}},
  {{"target": "com.example.app", "target_type": "mobile", "in_scope": true}}
]

--- SCOPE TEXT ---
{capped}
"""


async def parse_scope_text(platform: str, raw_text: str) -> list[dict]:
    """
    Parse raw scope text into structured targets.
    Returns list of dicts with keys: target, target_type, in_scope.
    """
    prompt = _build_prompt(platform, raw_text)
    rotator = get_model_rotator()

    try:
        result = await rotator.call_gemini_with_rotation(
            prompt=prompt,
            task_type="scope_parsing",
            temperature=0.1,
            max_output_tokens=4096,
            prefer_cheap=True,
        )
        raw = result.get("text", "")
        model_used = result.get("model_used", "unknown")

    except ModelCallError as e:
        logger.error("All models failed for scope parsing: %s", e)
        # Fallback: regex extraction
        return _regex_fallback(raw_text)

    # Extract JSON from response
    try:
        # Strip markdown fences if present
        cleaned = re.sub(r"^```json\s*", "", raw.strip())
        cleaned = re.sub(r"```\s*$", "", cleaned)
        parsed = json.loads(cleaned)
    except json.JSONDecodeError:
        logger.warning("Failed to parse JSON from model response, trying regex fallback. Model: %s", model_used)
        return _regex_fallback(raw_text)

    if not isinstance(parsed, list):
        logger.warning("Model returned non-list JSON, using regex fallback. Model: %s", model_used)
        return _regex_fallback(raw_text)

    # Normalize entries
    normalized = []
    for entry in parsed:
        if not isinstance(entry, dict) or "target" not in entry:
            continue
        target = entry["target"].strip().lower()
        if not target or len(target) < 3:
            continue
        # Clean wildcard prefix for storage
        target = target.removeprefix("*.")
        normalized.append({
            "target": target,
            "target_type": entry.get("target_type", "unknown"),
            "in_scope": bool(entry.get("in_scope", True)),
        })

    logger.info("Scope parser extracted %d targets using %s", len(normalized), model_used)
    return normalized


def _regex_fallback(raw_text: str) -> list[dict]:
    """
    Regex-based scope extraction when AI models fail.
    Extracts domains, URLs, and app identifiers.
    """
    logger.info("Using regex fallback for scope extraction")
    targets = []

    # Domain patterns
    domain_pattern = re.compile(
        r'(?:https?://)?(?:\*\.)?([a-zA-Z0-9][-a-zA-Z0-9]*\.[a-zA-Z0-9][-a-zA-Z0-9.]+)',
        re.I
    )
    # Mobile app patterns (bundle IDs)
    app_pattern = re.compile(
        r'([a-zA-Z0-9]+\.[a-zA-Z0-9]+\.[a-zA-Z0-9]+)',
        re.I
    )
    # IP addresses
    ip_pattern = re.compile(
        r'(\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}(?:/\d{1,2})?)'
    )

    found = set()

    for match in domain_pattern.finditer(raw_text):
        domain = match.group(1).lower()
        if domain not in found and not _is_common_false_positive(domain):
            found.add(domain)
            targets.append({"target": domain, "target_type": "website", "in_scope": True})

    for match in app_pattern.finditer(raw_text):
        app = match.group(1)
        if app not in found and '.' in app and len(app) > 5:
            found.add(app)
            targets.append({"target": app, "target_type": "mobile", "in_scope": True})

    for match in ip_pattern.finditer(raw_text):
        ip = match.group(1)
        if ip not in found:
            found.add(ip)
            targets.append({"target": ip, "target_type": "api", "in_scope": True})

    logger.info("Regex fallback extracted %d targets", len(targets))
    return targets


def _is_common_false_positive(domain: str) -> bool:
    """Check if a domain is a common false positive in scope text."""
    fp = {
        "bugcrowd.com", "hackerone.com", "example.com",
        "localhost", "127.0.0.1", "0.0.0.0",
    }
    return domain in fp
