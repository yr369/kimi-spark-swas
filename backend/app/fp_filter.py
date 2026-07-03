"""
Static false-positive filter — universal (always on) + strict (opt-in).
Applied to findings BEFORE they are written to the database.
"""

import os
import logging
import re

logger = logging.getLogger("swas.fp_filter")

# Universal: these are ALWAYS dropped regardless of env
UNIVERSAL_FP_PATTERNS = [
    # SSL / TLS noise — real programs never want these (see VRT + ROE)
    re.compile(r"\[ssl\]", re.I),
    re.compile(r"\[tls\]", re.I),
    re.compile(r"ssl[-_]?certificate", re.I),
    re.compile(r"weak[-_]?cipher", re.I),
    re.compile(r"self[-_]?signed", re.I),
    re.compile(r"expired[-_]?certificate", re.I),
    re.compile(r"certificate[-_]?error", re.I),
    re.compile(r"tls[-_]?version", re.I),
    # Header / config noise
    re.compile(r"x[-_]?frame[-_]?options", re.I),
    re.compile(r"x[-_]?content[-_]?type[-_]?options", re.I),
    re.compile(r"x[-_]?xss[-_]?protection", re.I),
    re.compile(r"strict[-_]?transport[-_]?security", re.I),
    re.compile(r"content[-_]?security[-_]?policy", re.I),
    re.compile(r"csp[-_]?header", re.I),
    # Banner / version disclosure
    re.compile(r"server[-_]?version", re.I),
    re.compile(r"technology[-_]?detect", re.I),
    re.compile(r"fingerprint", re.I),
    # SPF / DMARC
    re.compile(r"spf[-_]?record", re.I),
    re.compile(r"dmarc[-_]?record", re.I),
    re.compile(r"dkim[-_]?record", re.I),
    # Informational-only
    re.compile(r"robots\.txt", re.I),
    re.compile(r"sitemap", re.I),
    re.compile(r"directory[-_]?listing", re.I),
]

# Strict: only when FP_FILTER_STRICT_MODE=true
STRICT_FP_PATTERNS = [
    re.compile(r"open[-_]?redirect", re.I),       # most programs close as info
    re.compile(r"clickjacking", re.I),
    re.compile(r"missing[-_]?header", re.I),
    re.compile(r"information[-_]?disclosure", re.I),
    re.compile(r"verbose[-_]?error", re.I),
    re.compile(r"stack[-_]?trace", re.I),
]


def is_false_positive(tool_name: str, vuln_type: str, evidence: str) -> bool:
    """
    Return True if this finding should be dropped.
    Checks universal patterns first, then strict if enabled.
    """
    text = f"{tool_name} {vuln_type} {evidence or ''}"

    for pat in UNIVERSAL_FP_PATTERNS:
        if pat.search(text):
            logger.debug("FP filter (universal) matched %s on: %s", pat.pattern[:40], vuln_type)
            return True

    if os.environ.get("FP_FILTER_STRICT_MODE", "false").lower() == "true":
        for pat in STRICT_FP_PATTERNS:
            if pat.search(text):
                logger.debug("FP filter (strict) matched %s on: %s", pat.pattern[:40], vuln_type)
                return True

    return False
