"use client";
import { useTimelineStore } from "@/store/timeline";

const PRESETS = [15, 30, 60, 90] as const;

export function DurationSlider() {
  const { targetDuration, setTargetDuration } = useTimelineStore();

  return (
    <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
      <span style={{ fontSize: 10, color: "var(--text-muted)", whiteSpace: "nowrap" }}>
        Target
      </span>
      <div style={{ display: "flex", gap: 3 }}>
        {PRESETS.map((d) => (
          <button
            key={d}
            onClick={() => setTargetDuration(targetDuration === d ? null : d)}
            style={{
              padding: "3px 8px",
              fontSize: 11,
              fontWeight: 500,
              borderRadius: 5,
              border: `1px solid ${targetDuration === d ? "var(--accent-blue)60" : "var(--border-subtle)"}`,
              background: targetDuration === d ? "var(--accent-blue)18" : "transparent",
              color: targetDuration === d ? "var(--accent-blue)" : "var(--text-muted)",
              cursor: "pointer",
              transition: "all 0.15s",
            }}
          >
            {d}s
          </button>
        ))}
      </div>
    </div>
  );
}
