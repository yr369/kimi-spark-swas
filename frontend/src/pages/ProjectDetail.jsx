import { useState, useEffect, useCallback, useRef } from "react";
import { useParams } from "react-router-dom";
import { api } from "../api/client";
import { PipelineTracker } from "../components/PipelineTracker";
import { FindingsList } from "../components/FindingsList";
import { SeverityBadge } from "../components/SeverityBadge";

function formatDate(iso) {
  if (!iso) return "";
  const d = new Date(iso);
  return (
    d.toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" }) +
    " \u00B7 " +
    d.toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit" })
  );
}

function Section({ title, children }) {
  return (
    <div style={{ marginBottom: 32 }}>
      <h2
        style={{
          fontSize: 14,
          fontWeight: 600,
          color: "var(--text-secondary)",
          margin: "0 0 12px",
          textTransform: "uppercase",
          letterSpacing: "0.04em",
        }}
      >
        {title}
      </h2>
      {children}
    </div>
  );
}

export function ProjectDetail() {
  const { id } = useParams();
  const [project, setProject] = useState(null);
  const [scope, setScope] = useState([]);
  const [phaseRuns, setPhaseRuns] = useState([]);
  const [findings, setFindings] = useState([]);
  const [error, setError] = useState(null);
  const [scanStarting, setScanStarting] = useState(false);
  const [triagingAll, setTriagingAll] = useState(false);

  const pollRef = useRef(null);

  const loadAll = useCallback(async () => {
    try {
      const [proj, scopeList, runs, findingsList] = await Promise.all([
        api.getProject(id),
        api.listScope(id),
        api.listPhaseRuns(id),
        api.listFindings(id),
      ]);
      setProject(proj);
      setScope(scopeList);
      setPhaseRuns(runs);
      setFindings(findingsList);
      setError(null);
    } catch (e) {
      setError(e.message);
    }
  }, [id]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  // Polling: every 5s while any phase is in_progress or pending
  useEffect(() => {
    const isActive = phaseRuns.some(
      (r) => r.status === "in_progress" || r.status === "pending"
    );
    if (isActive) {
      pollRef.current = setInterval(loadAll, 5000);
      return () => clearInterval(pollRef.current);
    }
  }, [phaseRuns, loadAll]);

  const handleStartScan = async () => {
    setScanStarting(true);
    try {
      await api.startScan(id);
      await loadAll();
    } catch (e) {
      setError(e.message);
    } finally {
      setScanStarting(false);
    }
  };

  const handleTriageAll = async () => {
    setTriagingAll(true);
    try {
      await api.triageAll(id);
      await loadAll();
    } catch (e) {
      setError(e.message);
    } finally {
      setTriagingAll(false);
    }
  };

  if (!project) {
    return <div style={{ color: "var(--text-muted)" }}>Loading...</div>;
  }

  const inScopeCount = scope.filter((s) => s.in_scope).length;
  const untriagedCount = findings.filter((f) => f.severity === "unknown").length;

  return (
    <div>
      {/* Header */}
      <div style={{ marginBottom: 24 }}>
        <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 4 }}>
          <h1 style={{ fontSize: 20, fontWeight: 600, margin: 0 }}>{project.name}</h1>
          <span style={{ fontSize: 12, fontFamily: "var(--font-mono)", color: "var(--text-muted)" }}>
            #{project.id}
          </span>
        </div>
        <div style={{ fontSize: 13, color: "var(--text-muted)" }}>
          {project.platform.charAt(0).toUpperCase() + project.platform.slice(1)}
          {" \u00B7 "}
          {inScopeCount} in-scope target{inScopeCount !== 1 ? "s" : ""}
          {" \u00B7 "}
          Created {formatDate(project.created_at)}
        </div>
      </div>

      {/* Section 1 — Pipeline */}
      <Section title="Pipeline">
        <PipelineTracker phaseRuns={phaseRuns} />
        <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
          <button
            onClick={handleStartScan}
            disabled={scanStarting || inScopeCount === 0}
            style={{
              ...primaryButtonStyle,
              opacity: scanStarting || inScopeCount === 0 ? 0.5 : 1,
            }}
          >
            {scanStarting ? "Starting..." : "Start scan"}
          </button>
          {inScopeCount === 0 && (
            <span style={{ fontSize: 13, color: "var(--text-muted)" }}>
              Add an in-scope target before scanning.
            </span>
          )}
        </div>
      </Section>

      {/* Section 2 — Scope */}
      <Section title="Scope">
        <div
          style={{
            border: "1px solid var(--border)",
            borderRadius: "var(--radius-lg)",
            overflow: "hidden",
          }}
        >
          {scope.length === 0 ? (
            <div style={{ padding: 16, color: "var(--text-muted)", fontSize: 13 }}>
              No targets added yet.
            </div>
          ) : (
            scope.map((s, i) => (
              <div
                key={s.id}
                style={{
                  display: "flex",
                  gap: 12,
                  alignItems: "center",
                  padding: "10px 14px",
                  borderBottom: i < scope.length - 1 ? "1px solid var(--border)" : "none",
                  opacity: s.in_scope ? 1 : 0.5,
                }}
              >
                <span
                  style={{
                    flex: 1,
                    fontFamily: "var(--font-mono)",
                    fontSize: 13,
                  }}
                >
                  {s.target}
                </span>
                <span style={{ fontSize: 12, color: "var(--text-muted)" }}>
                  {s.target_type}
                </span>
                <span
                  style={{
                    fontSize: 12,
                    color: s.in_scope ? "var(--status-success)" : "var(--text-muted)",
                  }}
                >
                  {s.in_scope ? "In scope" : "Out of scope"}
                </span>
              </div>
            ))
          )}
        </div>
      </Section>

      {/* Section 3 — Findings */}
      <Section title="Findings">
        {findings.length > 0 && untriagedCount > 0 && (
          <button
            onClick={handleTriageAll}
            disabled={triagingAll}
            style={{ ...secondaryButtonStyle, marginBottom: 12 }}
          >
            {triagingAll ? "Triaging..." : `Triage all untriaged findings (${untriagedCount})`}
          </button>
        )}
        <FindingsList findings={findings} onTriaged={loadAll} />
      </Section>

      {error && (
        <div style={{ color: "var(--status-fail)", fontSize: 13, marginTop: 16 }}>
          {error}
        </div>
      )}
    </div>
  );
}

const primaryButtonStyle = {
  background: "var(--accent)",
  color: "var(--on-accent)",
  border: "none",
  borderRadius: "var(--radius)",
  padding: "8px 16px",
  fontSize: 14,
  fontWeight: 500,
  cursor: "pointer",
  fontFamily: "var(--font-ui)",
};

const secondaryButtonStyle = {
  background: "transparent",
  color: "var(--text-secondary)",
  border: "1px solid var(--border)",
  borderRadius: "var(--radius)",
  padding: "8px 16px",
  fontSize: 14,
  cursor: "pointer",
  fontFamily: "var(--font-ui)",
};
