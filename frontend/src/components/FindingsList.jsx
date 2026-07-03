import { useState } from "react";
import { SeverityBadge } from "./SeverityBadge";
import { api } from "../api/client";

const OUTCOME_OPTIONS = [
  { value: "accepted",       label: "Accepted" },
  { value: "duplicate",      label: "Duplicate" },
  { value: "rejected",       label: "Rejected" },
  { value: "informative",    label: "Informative" },
  { value: "not_applicable", label: "Not applicable" },
  { value: "no_response",    label: "No response yet" },
];

const SEVERITY_ORDER = {
  critical: 1, high: 2, medium: 3, low: 4, info: 5, unknown: 6,
};

function sortFindings(findings) {
  return [...findings].sort((a, b) => {
    return (SEVERITY_ORDER[a.severity] || 99) - (SEVERITY_ORDER[b.severity] || 99);
  });
}

function FindingRow({ finding, onTriaged }) {
  const [expanded, setExpanded] = useState(false);
  const [triaging, setTriaging] = useState(false);
  const [triageResult, setTriageResult] = useState(null);
  const [checkingReadiness, setCheckingReadiness] = useState(false);
  const [readiness, setReadiness] = useState(null);
  const [outcome, setOutcome] = useState("");
  const [outcomeSaved, setOutcomeSaved] = useState(false);
  const [error, setError] = useState(null);

  const handleTriage = async () => {
    setTriaging(true);
    setError(null);
    try {
      const result = await api.triageFinding(finding.id);
      setTriageResult(result);
      onTriaged();
    } catch (e) {
      setError(e.message);
    } finally {
      setTriaging(false);
    }
  };

  const handleReadiness = async () => {
    setCheckingReadiness(true);
    setError(null);
    try {
      const result = await api.getReadiness(finding.id);
      setReadiness(result);
    } catch (e) {
      setError(e.message);
    } finally {
      setCheckingReadiness(false);
    }
  };

  const handleLogOutcome = async () => {
    if (!outcome) return;
    try {
      await api.logOutcome({
        finding_id: finding.id,
        signature: `${finding.tool_name}:${finding.vuln_type}:${finding.target_type || "unknown"}`,
        outcome: outcome,
      });
      setOutcomeSaved(true);
    } catch (e) {
      setError(e.message);
    }
  };

  const evidencePreview = (finding.evidence || "").slice(0, 300);
  const hasMore = (finding.evidence || "").length > 300;

  return (
    <div
      style={{
        borderBottom: "1px solid var(--border)",
        cursor: expanded ? "default" : "pointer",
      }}
      onClick={() => !expanded && setExpanded(true)}
    >
      {/* Collapsed row */}
      <div style={{ display: "flex", gap: 16, padding: "12px 16px" }}>
        <div style={{ minWidth: 76 }}>
          <SeverityBadge severity={finding.severity} />
        </div>
        <div style={{ minWidth: 90, fontFamily: "var(--font-mono)", fontSize: 13, color: "var(--text-secondary)" }}>
          {finding.tool_name}
        </div>
        <div
          style={{
            flex: 1,
            fontFamily: "var(--font-mono)",
            fontSize: 12,
            color: "var(--text-secondary)",
            whiteSpace: "pre-wrap",
            wordBreak: "break-word",
            maxHeight: expanded ? "none" : 60,
            overflow: "hidden",
          }}
        >
          {evidencePreview}{hasMore && !expanded ? "..." : ""}
        </div>
      </div>

      {/* Expanded details */}
      {expanded && (
        <div
          style={{ padding: "0 16px 16px" }}
          onClick={(e) => e.stopPropagation()}
        >
          {/* Full evidence */}
          <div
            style={{
              fontFamily: "var(--font-mono)",
              fontSize: 12,
              color: "var(--text-secondary)",
              whiteSpace: "pre-wrap",
              wordBreak: "break-word",
              marginBottom: 16,
              marginLeft: 108,
            }}
          >
            {finding.evidence || "No evidence"}
          </div>

          {/* Action buttons */}
          <div style={{ display: "flex", gap: 8, marginLeft: 108, marginBottom: 16 }}>
            <button onClick={handleTriage} disabled={triaging} style={smallButtonStyle}>
              {triaging ? "Triaging..." : "Run AI triage"}
            </button>
            <button onClick={handleReadiness} disabled={checkingReadiness} style={smallButtonStyle}>
              {checkingReadiness ? "Checking..." : "Check submission readiness"}
            </button>
          </div>

          {/* Triage result */}
          {triageResult && (
            <div style={{ marginLeft: 108, marginBottom: 16, fontSize: 13, color: "var(--text-secondary)" }}>
              <div>Confidence: {Math.round(triageResult.confidence * 100)}% ({triageResult.model_used})</div>
              <div>Reasoning: {triageResult.reasoning}</div>
              {triageResult.vrt_category && <div>VRT category: {triageResult.vrt_category}</div>}
            </div>
          )}

          {/* Readiness summary */}
          {readiness && (
            <div
              style={{
                marginLeft: 108,
                marginBottom: 16,
                padding: 12,
                borderRadius: "var(--radius)",
                background: readiness.ready ? "var(--bg-surface-raised)" : "var(--sev-medium-bg)",
              }}
            >
              {readiness.ready ? (
                <div style={{ color: "var(--status-success)", fontWeight: 500 }}>
                  Ready to submit
                </div>
              ) : (
                <>
                  <div style={{ color: "var(--sev-medium)", fontWeight: 500, marginBottom: 8 }}>
                    Not ready yet
                  </div>
                  <ul style={{ margin: 0, paddingLeft: 18, color: "var(--text-secondary)", fontSize: 13 }}>
                    {readiness.failed_checks.map((c, i) => (
                      <li key={i}>{c}</li>
                    ))}
                  </ul>
                </>
              )}
            </div>
          )}

          {/* Outcome logger */}
          <div style={{ marginLeft: 108 }}>
            <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
              <select
                value={outcome}
                onChange={(e) => { setOutcome(e.target.value); setOutcomeSaved(false); }}
                style={selectStyle}
              >
                <option value="">Log real outcome...</option>
                {OUTCOME_OPTIONS.map((o) => (
                  <option key={o.value} value={o.value}>{o.label}</option>
                ))}
              </select>
              <button
                onClick={handleLogOutcome}
                disabled={!outcome}
                style={{ ...smallButtonStyle, opacity: outcome ? 1 : 0.5 }}
              >
                Save
              </button>
            </div>
            {outcomeSaved && (
              <div style={{ color: "var(--status-success)", fontSize: 12, marginTop: 6 }}>
                Outcome logged - thanks, this feeds future triage
              </div>
            )}
          </div>

          {error && (
            <div style={{ color: "var(--status-fail)", fontSize: 13, marginLeft: 108, marginTop: 8 }}>
              {error}
            </div>
          )}
        </div>
      )}
    </div>
  );
}

export function FindingsList({ findings, onTriaged }) {
  if (!findings || findings.length === 0) {
    return (
      <div style={{ textAlign: "center", color: "var(--text-muted)", padding: "32px 0" }}>
        No findings yet. Run a scan to see results here.
      </div>
    );
  }

  const sorted = sortFindings(findings);

  return (
    <div style={{ border: "1px solid var(--border)", borderRadius: "var(--radius-lg)", overflow: "hidden" }}>
      {sorted.map((f) => (
        <FindingRow key={f.id} finding={f} onTriaged={onTriaged} />
      ))}
    </div>
  );
}

const smallButtonStyle = {
  background: "transparent",
  color: "var(--accent)",
  border: "1px solid var(--border)",
  borderRadius: "var(--radius)",
  padding: "5px 10px",
  fontSize: 12,
  cursor: "pointer",
  fontFamily: "var(--font-ui)",
};

const selectStyle = {
  background: "var(--bg-surface-raised)",
  color: "var(--text-primary)",
  border: "1px solid var(--border)",
  borderRadius: "var(--radius)",
  padding: "4px 8px",
  fontSize: 13,
  fontFamily: "var(--font-ui)",
};
