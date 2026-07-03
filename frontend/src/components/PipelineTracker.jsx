import React from "react";

const PHASES = ["recon", "probe", "fuzz", "scan", "notify"];

const PHASE_COLORS = {
  completed:       "var(--phase-completed)",
  in_progress:     "var(--phase-in-progress)",
  failed:          "var(--phase-failed)",
  needs_attention: "var(--phase-attention)",
  pending:         "var(--phase-pending)",
  not_started:     "transparent",
};

function resolvePhaseStatus(phaseRuns, phaseName) {
  const runs = (phaseRuns || []).filter((r) => r.phase_name === phaseName);
  if (!runs.length) return "not_started";
  // Sort by created_at DESC, take most recent
  runs.sort((a, b) => new Date(b.created_at) - new Date(a.created_at));
  return runs[0].status;
}

export function PipelineTracker({ phaseRuns }) {
  return (
    <div style={{ display: "flex", alignItems: "center", gap: 0, marginBottom: 16 }} aria-label="Pipeline tracker">
      {PHASES.map((phase, i) => {
        const status = resolvePhaseStatus(phaseRuns, phase);
        const color = PHASE_COLORS[status] || PHASE_COLORS.not_started;
        const isLast = i === PHASES.length - 1;
        const isNotStarted = status === "not_started" || !status;

        return (
          <React.Fragment key={phase}>
            {/* Node */}
            <div style={{ display: "flex", flexDirection: "column", alignItems: "center" }}>
              <div
                aria-hidden="true"
                style={{
                  width: 14,
                  height: 14,
                  borderRadius: "50%",
                  border: `2px solid ${isNotStarted ? "var(--border)" : color}`,
                  background: isNotStarted ? "transparent" : color,
                  boxShadow: status === "in_progress" ? `0 0 0 4px ${color}33` : "none",
                  transition: "all 0.2s",
                }}
              />
              <span
                style={{
                  fontFamily: "var(--font-mono)",
                  fontSize: 12,
                  textTransform: "uppercase",
                  color: isNotStarted ? "var(--text-muted)" : "var(--text-secondary)",
                  marginTop: 6,
                }}
              >
                {phase}
              </span>
            </div>

            {/* Connector line */}
            {!isLast && (
              <div
                aria-hidden="true"
                style={{
                  flex: 1,
                  height: 2,
                  background:
                    status === "completed"
                      ? "var(--phase-completed)"
                      : "var(--border)",
                  margin: "0 8px",
                  marginBottom: 20,
                  transition: "background 0.2s",
                }}
              />
            )}
          </React.Fragment>
        );
      })}
    </div>
  );
}
