"""
Async subprocess wrappers for all 10 scanning tools.
Each wrapper enforces timeout, captures output, and injects the
researcher-identification header where applicable.
"""

import os
import asyncio
import logging
from pathlib import Path

logger = logging.getLogger("swas.tools")

DEFAULT_TIMEOUT = 300  # seconds
SCAN_DATA_DIR = Path("/data/scans")


def _env():
    e = os.environ.copy()
    e["NO_COLOR"] = "1"
    return e


def _header_flag():
    name = os.environ.get("RESEARCH_HEADER_NAME", "")
    value = os.environ.get("RESEARCH_HEADER_VALUE", "")
    if name and value:
        return f"{name}: {value}"
    return None


async def run_subfinder(domain: str) -> str:
    cmd = ["subfinder", "-d", domain, "-silent"]
    return await _run(cmd, timeout=120)


async def run_httpx(hosts: list[str]) -> str:
    # httpx-pd renamed to avoid Python httpx collision (BUG-01)
    cmd = ["httpx-pd", "-silent", "-td", "-json"]
    header = _header_flag()
    if header:
        cmd += ["-H", header]
    for h in hosts:
        cmd += ["-u", h]  # BUG-04: always use -u flag
    return await _run(cmd, timeout=180)


async def run_gau(domain: str) -> str:
    cmd = ["gau", domain]
    return await _run(cmd, timeout=120)


async def run_waybackurls(domain: str) -> str:
    cmd = ["waybackurls"]
    # waybackurls reads domain from stdin
    proc = await asyncio.create_subprocess_exec(
        *cmd,
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        env=_env(),
    )
    stdout, stderr = await asyncio.wait_for(
        proc.communicate(input=domain.encode()), timeout=120
    )
    if proc.returncode != 0:
        logger.warning("waybackurls exited %d: %s", proc.returncode, stderr.decode().strip())
    return stdout.decode()


async def run_nuclei(host: str, templates_dir: str | None = None) -> str:
    cmd = ["nuclei", "-u", host, "-silent", "-no-color"]
    header = _header_flag()
    if header:
        cmd += ["-H", header]
    if templates_dir:
        cmd += ["-t", templates_dir]
    return await _run(cmd, timeout=300)


async def run_arjun(url: str) -> str:
    cmd = ["arjun", "-u", url, "-q"]
    header = _header_flag()
    if header:
        cmd += ["--headers", header]  # BUG-08: always pass value
    return await _run(cmd, timeout=180)


async def run_dalfox(url: str) -> str:
    cmd = ["dalfox", "url", url, "--silence"]
    header = _header_flag()
    if header:
        cmd += ["--header", header]
    return await _run(cmd, timeout=240)


async def run_sqlmap(url: str) -> str:
    cmd = [
        "sqlmap", "-u", url,
        "--batch", "--disable-coloring",
        "--level=1", "--risk=1",
        "--timeout=30",
    ]
    header = _header_flag()
    if header:
        cmd += ["--headers", header]
    return await _run(cmd, timeout=300)


async def run_ffuf(
    url: str,
    wordlist: str,
    method: str = "GET",
    extensions: str | None = None,
) -> str:
    cmd = [
        "ffuf", "-u", url, "-w", wordlist,
        "-mc", "200,204,301,302,307,401,403,405,500",
        "-t", "50", "-s",
    ]
    if method != "GET":
        cmd += ["-X", method]
    if extensions:
        cmd += ["-e", extensions]
    return await _run(cmd, timeout=180)


async def run_notify(message: str) -> str:
    webhook = os.environ.get("NOTIFY_WEBHOOK_URL")
    if not webhook:
        return ""
    cmd = ["notify", "-silent", "-msg", message, "-bulk", webhook]
    return await _run(cmd, timeout=60)


async def _run(cmd: list[str], timeout: int = DEFAULT_TIMEOUT) -> str:
    logger.debug("Running: %s", " ".join(cmd))
    proc = await asyncio.create_subprocess_exec(
        *cmd,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        env=_env(),
    )
    try:
        stdout, stderr = await asyncio.wait_for(
            proc.communicate(), timeout=timeout
        )
    except asyncio.TimeoutError:
        proc.kill()
        await proc.wait()
        raise asyncio.TimeoutError(f"Command timed out after {timeout}s: {' '.join(cmd)}")

    out = stdout.decode()
    err = stderr.decode().strip()

    if proc.returncode != 0:
        # Many security tools return non-zero on findings — log but don't raise
        logger.warning(
            "Command exited %d: %s | stderr: %s",
            proc.returncode, " ".join(cmd[:4]), err[:200],
        )

    return out
