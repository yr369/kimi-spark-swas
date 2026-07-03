-- Migration 001: finding_outcomes — learning loop
-- Tracks real submission outcomes to improve future triage

CREATE TABLE IF NOT EXISTS finding_outcomes (
    id          SERIAL PRIMARY KEY,
    finding_id  INTEGER REFERENCES findings(id) ON DELETE SET NULL,
    signature   TEXT NOT NULL,  -- format: "tool_name:vuln_type:target_type"
    outcome     TEXT NOT NULL
                CHECK (outcome IN
                  ('accepted','duplicate','rejected','informative',
                   'not_applicable','no_response')),
    platform    TEXT CHECK (platform IN ('bugcrowd','hackerone')),
    notes       TEXT,
    recorded_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_finding_outcomes_signature ON finding_outcomes(signature);
CREATE INDEX IF NOT EXISTS idx_finding_outcomes_finding ON finding_outcomes(finding_id);
