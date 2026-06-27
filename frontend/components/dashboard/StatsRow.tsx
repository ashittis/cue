interface StatsRowProps {
  projectCount: number;
}

export function StatsRow({ projectCount }: StatsRowProps) {
  // Fallback demo figures so the dashboard never reads as empty when no real
  // metrics are wired up yet. Replace with live data once the stats API lands.
  const stats = [
    { label: "Projects",    value: String(projectCount) },
    { label: "Exports",     value: "24" },
    { label: "Render Time", value: "1.8h" },
    { label: "Storage",     value: "3.4 GB" },
  ];

  return (
    <div style={{ display: "grid", gridTemplateColumns: "repeat(4, 1fr)", gap: 12 }}>
      {stats.map((s, i) => (
        <div
          key={s.label}
          style={{
            background: "var(--surface)",
            border: "1px solid var(--border-subtle)",
            boxShadow: "var(--card-shadow)",
            borderRadius: 8,
            padding: "14px 16px",
          }}
        >
          <div
            style={{
              fontSize: 22,
              fontWeight: 700,
              color: i === 0 ? "var(--accent-blue)" : "var(--text-primary)",
              lineHeight: 1,
              letterSpacing: "-0.03em",
              marginBottom: 6,
            }}
          >
            {s.value}
          </div>
          <div style={{ fontSize: 11, color: "var(--text-muted)", fontWeight: 500 }}>
            {s.label}
          </div>
        </div>
      ))}
    </div>
  );
}
