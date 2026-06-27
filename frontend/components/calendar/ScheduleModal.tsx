"use client";

import { useState } from "react";
import { Modal } from "@/components/shared/Modal";
import type { PublishableVideo, SocialPlatform } from "@/types/project";
import { PLATFORMS } from "./platforms";

interface ScheduleModalProps {
  open: boolean;
  video: PublishableVideo | null;
  // When no specific `video` is locked in, the user picks one from this list.
  videos?: PublishableVideo[];
  // Day the schedule is being created for (local). Time defaults to 09:00.
  defaultDate?: Date | null;
  onClose: () => void;
  onSubmit: (input: {
    video_id: string;
    platform: SocialPlatform;
    scheduled_at: string;
    caption?: string | null;
    hashtags?: string | null;
  }) => Promise<void>;
}

// "2026-06-21T09:00" in LOCAL time for a datetime-local input default.
function toLocalInput(date: Date): string {
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

const inputStyle: React.CSSProperties = {
  width: "100%",
  background: "var(--elevated)",
  border: "1px solid var(--border-subtle)",
  borderRadius: 6,
  padding: "8px 10px",
  fontSize: 13,
  color: "var(--text-primary)",
};

const labelStyle: React.CSSProperties = {
  display: "block",
  fontSize: 11,
  fontWeight: 600,
  color: "var(--text-muted)",
  textTransform: "uppercase",
  letterSpacing: "0.04em",
  marginBottom: 6,
};

export function ScheduleModal({ open, video, videos, defaultDate, onClose, onSubmit }: ScheduleModalProps) {
  const [platform, setPlatform] = useState<SocialPlatform>("instagram_reels");
  const [when, setWhen] = useState("");
  const [caption, setCaption] = useState("");
  const [hashtags, setHashtags] = useState("");
  const [pickedId, setPickedId] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  // The effective video: a locked one (drag/click flow), else the picked one,
  // else the first in the list (header "+ Schedule" flow).
  const list = videos ?? [];
  const target = video ?? list.find((v) => v.id === pickedId) ?? list[0] ?? null;

  // Seed the datetime default each time the modal opens for a new day/video.
  const seed = () => {
    const base = defaultDate ? new Date(defaultDate) : new Date();
    if (defaultDate) base.setHours(9, 0, 0, 0);
    setWhen(toLocalInput(base));
  };
  // Cheap once-per-open seeding: when `when` is empty and the modal is open.
  if (open && when === "") seed();

  async function submit() {
    if (!target || !when) return;
    setSaving(true);
    setError("");
    try {
      // datetime-local has no timezone — interpret as local, send ISO (UTC).
      const iso = new Date(when).toISOString();
      await onSubmit({
        video_id: target.id,
        platform,
        scheduled_at: iso,
        caption: caption.trim() || null,
        hashtags: hashtags.trim() || null,
      });
      setCaption("");
      setHashtags("");
      setWhen("");
      onClose();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to schedule");
    } finally {
      setSaving(false);
    }
  }

  return (
    <Modal open={open} onClose={onClose} title="Schedule publish">
      {video ? (
        <div style={{ fontSize: 13, color: "var(--text-primary)", marginBottom: 16 }}>
          {video.title || "Untitled video"}
        </div>
      ) : list.length > 0 ? (
        <div style={{ marginBottom: 16 }}>
          <span style={labelStyle}>Video</span>
          <select
            value={target?.id ?? ""}
            onChange={(e) => setPickedId(e.target.value)}
            style={{ ...inputStyle, cursor: "pointer" }}
          >
            {list.map((v) => (
              <option key={v.id} value={v.id}>{v.title || "Untitled video"}</option>
            ))}
          </select>
        </div>
      ) : (
        <div style={{ fontSize: 13, color: "var(--text-muted)", marginBottom: 16 }}>
          No rendered videos to schedule yet. Finish a render first.
        </div>
      )}

      <div style={{ marginBottom: 16 }}>
        <span style={labelStyle}>Platform</span>
        <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8 }}>
          {PLATFORMS.map((p) => {
            const active = platform === p.key;
            return (
              <button
                key={p.key}
                onClick={() => setPlatform(p.key)}
                style={{
                  padding: "8px 10px",
                  fontSize: 12,
                  borderRadius: 6,
                  cursor: "pointer",
                  textAlign: "left",
                  background: active ? "var(--elevated)" : "transparent",
                  border: `1px solid ${active ? "var(--accent-blue)" : "var(--border-subtle)"}`,
                  color: active ? "var(--text-primary)" : "var(--text-muted)",
                }}
              >
                {p.label}
              </button>
            );
          })}
        </div>
      </div>

      <div style={{ marginBottom: 16 }}>
        <span style={labelStyle}>Publish at</span>
        <input type="datetime-local" value={when} onChange={(e) => setWhen(e.target.value)} style={inputStyle} />
      </div>

      <div style={{ marginBottom: 16 }}>
        <span style={labelStyle}>Caption</span>
        <textarea
          value={caption}
          onChange={(e) => setCaption(e.target.value)}
          rows={3}
          placeholder="Optional caption…"
          style={{ ...inputStyle, resize: "vertical" }}
        />
      </div>

      <div style={{ marginBottom: 20 }}>
        <span style={labelStyle}>Hashtags</span>
        <input
          value={hashtags}
          onChange={(e) => setHashtags(e.target.value)}
          placeholder="#reels #howto"
          style={inputStyle}
        />
      </div>

      {error && <div style={{ fontSize: 12, color: "var(--destructive)", marginBottom: 12 }}>{error}</div>}

      <div style={{ display: "flex", justifyContent: "flex-end", gap: 8 }}>
        <button
          onClick={onClose}
          style={{
            padding: "8px 14px", fontSize: 13, borderRadius: 6, cursor: "pointer",
            background: "transparent", border: "1px solid var(--border-subtle)", color: "var(--text-muted)",
          }}
        >
          Cancel
        </button>
        <button
          onClick={submit}
          disabled={saving || !target || !when}
          style={{
            padding: "8px 14px", fontSize: 13, fontWeight: 600, borderRadius: 6,
            cursor: saving ? "default" : "pointer",
            background: "var(--accent-blue)", border: "1px solid var(--accent-blue)", color: "#fff",
            opacity: saving || !target || !when ? 0.5 : 1,
          }}
        >
          {saving ? "Scheduling…" : "Schedule"}
        </button>
      </div>
    </Modal>
  );
}
