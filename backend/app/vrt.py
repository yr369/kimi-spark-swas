"""
Live Bugcrowd VRT fetch + caching via Redis.
Cache TTL: 24 hours.
"""

import os
import json
import logging
from datetime import datetime, timezone

import httpx

logger = logging.getLogger("swas.vrt")

VRT_URL = "https://raw.githubusercontent.com/bugcrowd/vulnerability-rating-taxonomy/master/vulnerability-rating-taxonomy.json"
CACHE_TTL = 86400  # seconds


def _redis_client():
    import redis as _redis_lib  # lazy import
    return _redis_lib.from_url(os.environ.get("REDIS_URL", "redis://redis:6379/0"))


async def fetch_vrt() -> dict:
    """Fetch VRT from Bugcrowd GitHub with Redis caching."""
    redis = _redis_client()
    cached = redis.get("swas:vrt")
    if cached:
        try:
            return json.loads(cached)
        except json.JSONDecodeError:
            logger.warning("Corrupt VRT cache, refetching")

    try:
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.get(VRT_URL)
            resp.raise_for_status()
            data = resp.json()
    except Exception as e:
        logger.exception("Failed to fetch VRT from GitHub: %s", e)
        # Return stale cache if available
        if cached:
            return json.loads(cached)
        # Return empty skeleton
        return {"content": []}

    redis.setex("swas:vrt", CACHE_TTL, json.dumps(data))
    return data


def _walk_categories(node: dict, path: str = "") -> list[str]:
    """Recursively walk VRT to produce flat priority strings."""
    results = []
    name = node.get("name", "")
    current_path = f"{path} > {name}" if path else name

    # Check if leaf node (has priority)
    if "priority" in node:
        priority = node["priority"]
        if priority != "Varies":
            results.append(f"{current_path} (Priority: P{priority})")
        else:
            results.append(f"{current_path} (Priority: Varies)")

    # Recurse into children
    for child in node.get("children", []):
        results.extend(_walk_categories(child, current_path))

    return results


async def get_vrt_sample(max_entries: int = 40) -> str:
    """Return a formatted sample of VRT entries for triage prompts."""
    data = await fetch_vrt()
    all_entries = []
    for top in data.get("content", []):
        all_entries.extend(_walk_categories(top))

    # Take first N — enough context without bloating prompt
    sample = all_entries[:max_entries]
    return "Bugcrowd VRT Reference (sample):\n" + "\n".join(f"- {e}" for e in sample)
