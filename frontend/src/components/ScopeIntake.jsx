import { useState } from "react";
import { api } from "../api/client";

const TARGET_TYPES = ["website", "api", "mobile", "hardware", "unknown"];

export function ScopeIntake({ onProjectCreated }) {
  const [step, setStep] = useState(1);
  const [platform, setPlatform] = useState("bugcrowd");
  const [rawText, setRawText] = useState("");
  const [parsing, setParsing] = useState(false);
  const [parsedTargets, setParsedTargets] = useState([]);
  const [projectName, setProjectName] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState(null);

  const handleParse = async () => {
    if (!rawText.trim()) return;
    setParsing(true);
    setError(null);
    try {
      const result = await api.parseScopeText(platform, rawText.trim());
      setParsedTargets(result.targets || []);
      setStep(2);
    } catch (e) {
      setError(e.message);
    } finally {
      setParsing(false);
    }
  };

  const handleConfirm = async () => {
    if (!projectName.trim()) {
      setError("Project name is required");
      return;
    }
    if (parsedTargets.length === 0) {
      setError("No targets to save");
      return;
    }
    setSaving(true);
    setError(null);
    try {
      const result = await api.confirmScope({
        project_name: projectName.trim(),
        platform: platform,
        targets: parsedTargets.map((t) => ({
          target: t.target,
          target_type: t.target_type,
          in_scope: t.in_scope,
        })),
      });
      onProjectCreated(result.project_id);
    } catch (e) {
      setError(e.message);
    } finally {
      setSaving(false);
    }
  };

  const updateTarget = (index, field, value) => {
    setParsedTargets((prev) => {
      const next = [...prev];
      next[index] = { ...next[index], [field]: value };
      return next;
    });
  };

  // ------------------------------------------------------------------
  // STEP 1 — Input
  // ------------------------------------------------------------------
  if (step === 1) {
    return (
      <div style={{ maxWidth: 640 }}>
        <h1 style={{ fontSize: 16, fontWeight: 600, margin: "0 0 4px" }}>
          New project
        </h1>
        <p style={{ fontSize: 13, color: "var(--text-muted)", margin: "0 0 16px" }}>
          Paste the program's scope text below. AI will parse it into structured targets.
        </p>

        {/* Platform toggle */}
        <div style={{ display: "flex", gap: 8, marginBottom: 16 }}>
          <button
            onClick={() => setPlatform("bugcrowd")}
            style={platform === "bugcrowd" ? toggleActiveStyle : toggleInactiveStyle}
          >
            Bugcrowd
          </button>
          <button
            onClick={() => setPlatform("hackerone")}
            style={platform === "hackerone" ? toggleActiveStyle : toggleInactiveStyle}
          >
            HackerOne
          </button>
        </div>

        {/* Textarea */}
        <textarea
          value={rawText}
          onChange={(e) => setRawText(e.target.value)}
          placeholder={SCOPE_PLACEHOLDER}
          rows={8}
          style={textareaStyle}
        />

        {/* Parse button */}
        <button
          onClick={handleParse}
          disabled={!rawText.trim() || parsing}
          style={{
            ...primaryButtonStyle,
            opacity: !rawText.trim() || parsing ? 0.5 : 1,
            marginTop: 12,
          }}
        >
          {parsing ? "Parsing..." : "Parse scope"}
        </button>

        {error && (
          <div style={{ color: "var(--status-fail)", fontSize: 13, marginTop: 12 }}>
            {error}
          </div>
        )}
      </div>
    );
  }

  // ------------------------------------------------------------------
  // STEP 2 — Preview
  // ------------------------------------------------------------------
  return (
    <div>
      <h1 style={{ fontSize: 16, fontWeight: 600, margin: "0 0 4px" }}>
        Review scope
      </h1>
      <p style={{ fontSize: 13, color: "var(--text-muted)", margin: "0 0 16px" }}>
        Check every target before saving. Mobile app IDs flagged, not dropped.
      </p>

      {/* Project name */}
      <input
        type="text"
        value={projectName}
        onChange={(e) => setProjectName(e.target.value)}
        placeholder="Project name (required)"
        style={{ ...inputStyle, marginBottom: 16 }}
      />

      {/* Targets table */}
      <div style={{ border: "1px solid var(--border)", borderRadius: "var(--radius-lg)", overflow: "hidden", marginBottom: 16 }}>
        {parsedTargets.map((t, i) => (
          <div
            key={i}
            style={{
              display: "flex",
              gap: 12,
              alignItems: "center",
              padding: "10px 14px",
              borderBottom: i < parsedTargets.length - 1 ? "1px solid var(--border)" : "none",
            }}
          >
            <span style={{ flex: 1, fontFamily: "var(--font-mono)", fontSize: 13 }}>
              {t.target}
            </span>
            <select
              value={t.target_type}
              onChange={(e) => updateTarget(i, "target_type", e.target.value)}
              style={selectStyle}
            >
              {TARGET_TYPES.map((tt) => (
                <option key={tt} value={tt}>{tt}</option>
              ))}
            </select>
            <label style={{ display: "flex", alignItems: "center", gap: 4, fontSize: 12, color: "var(--text-secondary)", cursor: "pointer" }}>
              <input
                type="checkbox"
                checked={t.in_scope}
                onChange={(e) => updateTarget(i, "in_scope", e.target.checked)}
              />
              In scope
            </label>
          </div>
        ))}
      </div>

      {/* Actions */}
      <div style={{ display: "flex", gap: 8 }}>
        <button onClick={() => setStep(1)} style={secondaryButtonStyle}>
          Back
        </button>
        <button
          onClick={handleConfirm}
          disabled={saving}
          style={{ ...primaryButtonStyle, opacity: saving ? 0.5 : 1 }}
        >
          {saving ? "Saving..." : "Save and create project"}
        </button>
      </div>

      {error && (
        <div style={{ color: "var(--status-fail)", fontSize: 13, marginTop: 12 }}>
          {error}
        </div>
      )}
    </div>
  );
}

const SCOPE_PLACEHOLDER = `Example scope text:

In-Scope:
- *.example.com
- api.example.com
- Mobile apps: com.example.app (Android), com.example.app.ios (iOS)

Out of Scope:
- blog.example.com
- shop.example.com`;

const textareaStyle = {
  width: "100%",
  background: "var(--bg-surface-raised)",
  border: "1px solid var(--border)",
  borderRadius: "var(--radius)",
  color: "var(--text-primary)",
  padding: "8px 12px",
  fontSize: 13,
  fontFamily: "var(--font-mono)",
  resize: "vertical",
};

const inputStyle = {
  width: "100%",
  background: "var(--bg-surface-raised)",
  border: "1px solid var(--border)",
  borderRadius: "var(--radius)",
  color: "var(--text-primary)",
  padding: "8px 12px",
  fontSize: 14,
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

const toggleBase = {
  borderRadius: "var(--radius)",
  padding: "6px 14px",
  fontSize: 14,
  cursor: "pointer",
  fontFamily: "var(--font-ui)",
  border: "1px solid",
};

const toggleActiveStyle = {
  ...toggleBase,
  borderColor: "var(--accent)",
  color: "var(--accent)",
  background: "var(--accent-dim)",
};

const toggleInactiveStyle = {
  ...toggleBase,
  borderColor: "var(--border)",
  color: "var(--text-secondary)",
  background: "transparent",
};
