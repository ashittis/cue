"use client";

interface Props {
  score: number;
  size?: number;
  showLabel?: boolean;
}

export function EngagementRing({ score, size = 48, showLabel = true }: Props) {
  const clampedScore = Math.max(0, Math.min(1, score));
  const pct = clampedScore * 100;
  const r = (size - 6) / 2;
  const circ = 2 * Math.PI * r;
  const dash = (clampedScore * circ).toFixed(2);

  const color =
    clampedScore >= 0.75
      ? "#00D4A8"
      : clampedScore >= 0.5
      ? "#F5A524"
      : "#E5484D";

  return (
    <div style={{ display: "flex", flexDirection: "column", alignItems: "center", gap: 2 }}>
      <svg width={size} height={size} style={{ transform: "rotate(-90deg)" }}>
        <circle
          cx={size / 2}
          cy={size / 2}
          r={r}
          fill="none"
          stroke="var(--border-subtle)"
          strokeWidth={5}
        />
        <circle
          cx={size / 2}
          cy={size / 2}
          r={r}
          fill="none"
          stroke={color}
          strokeWidth={5}
          strokeDasharray={`${dash} ${circ}`}
          strokeLinecap="round"
          style={{ transition: "stroke-dasharray 0.4s ease" }}
        />
      </svg>
      {showLabel && (
        <span style={{ fontSize: 10, color, fontFamily: "var(--font-ibm-mono, monospace)", fontWeight: 600 }}>
          {pct.toFixed(0)}%
        </span>
      )}
    </div>
  );
}
