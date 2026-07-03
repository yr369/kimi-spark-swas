const SEVERITY_STYLES = {
  critical:  { color: "var(--sev-critical)",  background: "var(--sev-critical-bg)" },
  high:      { color: "var(--sev-high)",      background: "var(--sev-high-bg)" },
  medium:    { color: "var(--sev-medium)",    background: "var(--sev-medium-bg)" },
  low:       { color: "var(--sev-low)",       background: "var(--sev-low-bg)" },
  info:      { color: "var(--sev-info)",      background: "var(--sev-info-bg)" },
  unknown:   { color: "var(--sev-unknown)",   background: "var(--sev-unknown-bg)" },
};

export function SeverityBadge({ severity }) {
  const sev = (severity || "unknown").toLowerCase();
  const style = SEVERITY_STYLES[sev] || SEVERITY_STYLES.unknown;

  return (
    <span
      style={{
        ...style,
        fontSize: 12,
        fontWeight: 500,
        padding: "2px 8px",
        borderRadius: "var(--radius)",
        fontFamily: "var(--font-ui)",
        display: "inline-block",
        textTransform: "capitalize",
      }}
    >
      {sev}
    </span>
  );
}
