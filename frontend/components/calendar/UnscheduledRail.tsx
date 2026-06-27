"use client";

import type { PublishableVideo } from "@/types/project";

interface UnscheduledRailProps {
  videos: PublishableVideo[];
  // Begin dragging a video onto a day to schedule it.
  onDragStart: (videoId: string) => void;
  onPick: (video: PublishableVideo) => void;
}

export function UnscheduledRail({ videos, onDragStart, onPick }: UnscheduledRailProps) {
  return (
    <div
      style={{
        width: 240,
        flexShrink: 0,
        background: "var(--surface)",
        border: "1px solid var(--border-subtle)",
        borderRadius: 10,
        padding: 12,
        alignSelf: "flex-start",
        position: "sticky",
        top: 68,
      }}
    >
      <div style={{ fontSize: 12, fontWeight: 600, color: "var(--text-primary)", marginBottom: 4 }}>
        Ready to publish
      </div>
      <div style={{ fontSize: 11, color: "var(--text-muted)", marginBottom: 12 }}>
        Drag a video onto a day, or click to schedule.
      </div>

      {videos.length === 0 && (
        <div style={{ fontSize: 11, color: "var(--text-muted)", padding: "16px 4px", lineHeight: 1.5 }}>
          No rendered videos yet. Finish a render to schedule it here.
        </div>
      )}

      <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
        {videos.map((v) => (
          <button
            key={v.id}
            draggable
            onDragStart={() => onDragStart(v.id)}
            onClick={() => onPick(v)}
            style={{
              display: "flex",
              alignItems: "center",
              gap: 8,
              padding: "8px",
              borderRadius: 6,
              cursor: "grab",
              textAlign: "left",
              background: "var(--elevated)",
              border: "1px solid var(--border-subtle)",
              color: "var(--text-primary)",
            }}
          >
            <span
              style={{
                width: 28, height: 28, borderRadius: 4, flexShrink: 0,
                background: "var(--bg-base)", border: "1px solid var(--border-subtle)",
                display: "flex", alignItems: "center", justifyContent: "center",
                fontSize: 13,
              }}
            >
              🎬
            </span>
            <span style={{ fontSize: 12, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
              {v.title || "Untitled video"}
            </span>
          </button>
        ))}
      </div>
    </div>
  );
}
