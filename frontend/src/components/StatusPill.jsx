const STATUS_TEXT = {
  created:   "Created",
  scanning:  "Scanning",
  completed: "Completed",
  archived:  "Archived",
};

export function StatusPill({ status }) {
  return (
    <span
      style={{
        fontFamily: "var(--font-mono)",
        fontSize: 12,
        color: "var(--text-secondary)",
      }}
    >
      {STATUS_TEXT[status] || status}
    </span>
  );
}
