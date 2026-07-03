-- SWAS mk-4 — Initial Database Schema
-- Run on fresh Postgres 16 instance only

-- ---------------------------------------------------------------------------
-- Projects
-- ---------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS projects (
    id          SERIAL PRIMARY KEY,
    name        TEXT NOT NULL,
    platform    TEXT NOT NULL CHECK (platform IN ('bugcrowd', 'hackerone')),
    status      TEXT NOT NULL DEFAULT 'created'
                CHECK (status IN ('created', 'scanning', 'completed', 'archived')),
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ---------------------------------------------------------------------------
-- Scope Targets
-- ---------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS scope_targets (
    id           SERIAL PRIMARY KEY,
    project_id   INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    target       TEXT NOT NULL,
    target_type  TEXT NOT NULL DEFAULT 'unknown'
                 CHECK (target_type IN ('website','api','mobile','hardware','unknown')),
    in_scope     BOOLEAN NOT NULL DEFAULT true,
    reward_range TEXT,
    notes        TEXT,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ---------------------------------------------------------------------------
-- Phase Runs (checkpoints — crash recovery)
-- ---------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS phase_runs (
    id            SERIAL PRIMARY KEY,
    project_id    INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    target_id     INTEGER NOT NULL REFERENCES scope_targets(id) ON DELETE CASCADE,
    phase_name    TEXT NOT NULL
                  CHECK (phase_name IN ('recon','probe','fuzz','scan','notify')),
    status        TEXT NOT NULL DEFAULT 'pending'
                  CHECK (status IN ('pending','in_progress','completed','failed','needs_attention')),
    started_at    TIMESTAMPTZ,
    completed_at  TIMESTAMPTZ,
    error_message TEXT,
    retry_count   INTEGER NOT NULL DEFAULT 0,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ---------------------------------------------------------------------------
-- Findings
-- ---------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS findings (
    id              SERIAL PRIMARY KEY,
    project_id      INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    target_id       INTEGER NOT NULL REFERENCES scope_targets(id) ON DELETE CASCADE,
    tool_name       TEXT NOT NULL,
    vuln_type       TEXT NOT NULL,
    severity        TEXT NOT NULL DEFAULT 'unknown'
                    CHECK (severity IN ('critical','high','medium','low','info','unknown')),
    evidence        TEXT,
    raw_output_path TEXT,
    status          TEXT NOT NULL DEFAULT 'new'
                    CHECK (status IN ('new','reviewed','submitted','dismissed')),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ---------------------------------------------------------------------------
-- Indexes
-- ---------------------------------------------------------------------------

CREATE INDEX IF NOT EXISTS idx_scope_targets_project ON scope_targets(project_id);
CREATE INDEX IF NOT EXISTS idx_phase_runs_project ON phase_runs(project_id);
CREATE INDEX IF NOT EXISTS idx_phase_runs_status ON phase_runs(status);
CREATE INDEX IF NOT EXISTS idx_findings_project ON findings(project_id);
CREATE INDEX IF NOT EXISTS idx_findings_status ON findings(status);
