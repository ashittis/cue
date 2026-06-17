"use client";
import { useTimelineStore } from "@/store/timeline";

export function ControlToggles() {
  const { showSilence, showFillers, showBroll, toggleSilence, toggleFillers, toggleBroll } =
    useTimelineStore();

  const toggles = [
    { label: "Silence", active: showSilence, onClick: toggleSilence, color: "#6B6B8A" },
    { label: "Fillers", active: showFillers, onClick: toggleFillers, color: "#F5A524" },
    { label: "B-Roll", active: showBroll, onClick: toggleBroll, color: "#00D4A8" },
  ];

  return (
    <div style={{ display: "flex", gap: 6 }}>
      {toggles.map((t) => (
        <button
          key={t.label}
          onClick={t.onClick}
          style={{
            padding: "3px 9px",
            fontSize: 11,
            fontWeight: 500,
            borderRadius: 5,
            border: `1px solid ${t.active ? t.color + "60" : "var(--border-subtle)"}`,
            background: t.active ? t.color + "18" : "transparent",
            color: t.active ? t.color : "var(--text-muted)",
            cursor: "pointer",
            transition: "all 0.15s",
          }}
        >
          {t.label}
        </button>
      ))}
    </div>
  );
}
