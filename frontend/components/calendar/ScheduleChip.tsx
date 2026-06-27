"use client";

import { useState } from "react";
import type { PublishSchedule } from "@/types/project";
import { mediaUrl } from "@/lib/api";
import { PLATFORM_LABEL, STATUS_COLOR, STATUS_LABEL } from "./platforms";

interface ScheduleChipProps {
  schedule: PublishSchedule;
  onCancel: (id: string) => void;
  onPublishNow: (id: string) => void;
  // Begin a drag to reschedule (HTML5 DnD). The day cell handles the drop.
  onDragStart: (id: string) => void;
}

function timeLabel(iso: string): string {
  return new Date(iso).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
}

export function ScheduleChip({ schedule, onCancel, onPublishNow, onDragStart }: ScheduleChipProps) {
  const [open, setOpen] = useState(false);
  const color = STATUS_COLOR[schedule.status];
  const draggable = schedule.status === "scheduled";

  return (
    <div style={{ position: "relative" }}>
      <button
        draggable={draggable}
        onDragStart={() => draggable && onDragStart(schedule.id)}
        onClick={() => setOpen((v) => !v)}
        title={`${PLATFORM_LABEL[schedule.platform] ?? schedule.platform} — ${STATUS_LABEL[schedule.status]}`}
        style={{
          display: "flex",
          alignItems: "center",
          gap: 5,
          width: "100%",
          textAlign: "left",
          padding: "3px 6px",
          marginBottom: 3,
          borderRadius: 4,
          fontSize: 11,
          cursor: draggable ? "grab" : "pointer",
          background: "var(--elevated)",
          border: "1px solid var(--border-subtle)",
          borderLeft: `3px solid ${color}`,
          color: "var(--text-primary)",
          overflow: "hidden",
          whiteSpace: "nowrap",
        }}
      >
        <span style={{ width: 6, height: 6, borderRadius: "50%", background: color, flexShrink: 0 }} />
        <span style={{ color: "var(--text-muted)", fontFamily: "var(--font-ibm-mono, monospace)", flexShrink: 0 }}>
          {timeLabel(schedule.scheduled_at)}
        </span>
        <span style={{ overflow: "hidden", textOverflow: "ellipsis" }}>
          {PLATFORM_LABEL[schedule.platform] ?? schedule.platform}
        </span>
      </button>

      {open && (
        <div
          style={{
            position: "absolute",
            top: "100%",
            left: 0,
            zIndex: 50,
            minWidth: 180,
            marginTop: 2,
            background: "var(--surface)",
            border: "1px solid var(--border-strong)",
            borderRadius: 8,
            boxShadow: "0 12px 32px rgba(0,0,0,0.5)",
            padding: 8,
          }}
        >
          <div style={{ fontSize: 11, color: "var(--text-muted)", padding: "2px 6px 8px" }}>
            {STATUS_LABEL[schedule.status]}
            {schedule.error_message && (
              <div style={{ color: "var(--destructive)", marginTop: 4 }}>{schedule.error_message}</div>
            )}
          </div>
          {schedule.published_url && (
            <a
              href={schedule.published_url.startsWith("http") ? schedule.published_url : mediaUrl(schedule.published_url)}
              target="_blank"
              rel="noreferrer"
              style={menuItemStyle}
            >
              Open published link
            </a>
          )}
          {schedule.status === "scheduled" && (
            <>
              <button style={menuItemStyle} onClick={() => { setOpen(false); onPublishNow(schedule.id); }}>
                Publish now
              </button>
              <button
                style={{ ...menuItemStyle, color: "var(--destructive)" }}
                onClick={() => { setOpen(false); onCancel(schedule.id); }}
              >
                Cancel schedule
              </button>
            </>
          )}
        </div>
      )}
    </div>
  );
}

const menuItemStyle: React.CSSProperties = {
  display: "block",
  width: "100%",
  textAlign: "left",
  padding: "6px",
  fontSize: 12,
  borderRadius: 4,
  background: "transparent",
  border: "none",
  cursor: "pointer",
  color: "var(--text-primary)",
  textDecoration: "none",
};
