# SWAS mk-4 — Security Web Automation System

Autonomous bug bounty scanning tool. Multi-tool security pipeline, AI triage with model rotation, and a dark-mode web UI.

## Deploy Target

- **OCI Free Tier**: ARM64 (Ampere A1), 4 OCPU, ~22GB RAM, Oracle Linux 9.6
- **Architecture**: `linux/arm64`

## Quick Start

```bash
# 1. Clone and configure
git clone https://github.com/yr369/gen-spark-swas.git
cd gen-spark-swas
cp .env.example .env
# Edit .env with your GEMINI_API_KEY and other settings

# 2. Launch
docker compose up -d --build

# 3. Apply migrations (first time only)
docker compose exec -T postgres psql -U swas_user -d swas_db \
  -f /dev/stdin < backend/db/migrations/001_finding_outcomes.sql

# 4. Open http://localhost
```

## Model Rotation

When a Gemini API key hits token/rate limits, the system automatically rotates to fallback models:

| Priority | Model | Purpose |
|----------|-------|---------|
| 1 | `gemini-2.5-flash` | Default for all triage calls (cheap tier) |
| 2 | `gemini-2.5-pro` | Escalation when confidence < 0.6 |
| 3 | `gemini-2.0-flash` | Fallback using GEMINI_API_KEY_2 |
| 4 | `gemini-1.5-flash` | Fallback using GEMINI_API_KEY_3 |

Configure multiple API keys in `.env` for seamless rotation.

## Pipeline (5 Phases)

1. **RECON** — subfinder (subdomain enumeration)
2. **PROBE** — httpx-pd + gau + waybackurls (live host discovery)
3. **FUZZ** — arjun (parameter discovery, conditional)
4. **SCAN** — nuclei + dalfox + sqlmap (conditional on params)
5. **NOTIFY** — notify (optional webhook notification)

## API Endpoints (21)

See `project_context.txt` for full endpoint documentation.

## Safety Rules

- Never auto-submits to Bugcrowd/HackerOne (human review required)
- Never writes exploit code
- Only targets in-scope domains
- sqlmap/dalfox only run where arjun found parameters
- All exceptions are logged (no silent swallowing)
- Parameterized queries only (no SQL injection)
