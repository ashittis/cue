"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { ProjectVideo } from "@/types/project";
import { api, getBrief, updateBrief, createSchedule } from "@/lib/api";
import { ScheduleModal } from "@/components/calendar/ScheduleModal";
import { InstagramIcon } from "@/components/layout/icons";

const BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8001";

const PLATFORMS = [
  { id: "instagram_reels", label: "Instagram Reels", icon: <InstagramIcon size={16} />, dims: "1080×1920 · 30fps · 90s max" },
  { id: "tiktok", label: "TikTok", icon: "🎵", dims: "1080×1920 · 30fps · 3min max" },
  { id: "youtube_shorts", label: "YouTube Shorts", icon: "▶", dims: "1080×1920 · 60fps · 60s max" },
  { id: "twitter", label: "Twitter / X", icon: "𝕏", dims: "1280×720 · 30fps · 140s max" },
];

const CAPTION_STYLES = [
  { id: "karaoke", label: "Karaoke", desc: "Word-by-word highlight" },
  { id: "block", label: "Block", desc: "Full sentence at once" },
  { id: "none", label: "None", desc: "No captions" },
];

interface Props {
  video: ProjectVideo;
  onRefresh: () => void;
}

export function ExportPanel({ video, onRefresh }: Props) {
  const [platform, setPlatform] = useState("instagram_reels");
  const [captionStyle, setCaptionStyle] = useState("karaoke");
  const [multiFormat, setMultiFormat] = useState(false);
  const [quality, setQuality] = useState<"final" | "draft">("final");
  const [rendering, setRendering] = useState(false);
  const [error, setError] = useState("");
  const [intensity, setIntensity] = useState<number | null>(null);
  const [scheduleOpen, setScheduleOpen] = useState(false);
  const [scheduled, setScheduled] = useState(false);

  // Load the brief's intensity (the SFX / transition aggressiveness dial)
  useEffect(() => {
    getBrief(video.project_id)
      .then((b) => setIntensity(b.resolved_intensity ?? b.intensity ?? 0.5))
      .catch(() => setIntensity(0.5));
  }, [video.project_id]);

  async function commitIntensity(v: number) {
    setIntensity(v);
    try {
      await updateBrief(video.project_id, { intensity: v });
    } catch {
      /* non-fatal */
    }
  }

  async function startRender() {
    setRendering(true);
    setError("");
    try {
      await api.post(`/api/render/${video.id}/start`, {
        spec: {
          platform,
          caption_style: captionStyle,
          include_music: false,
          music_url: null,
          voice_url: null,
          broll_urls: [],
          multi_format: multiFormat,
          proxy: quality === "draft",
        },
      });
      // Poll for completion
      await pollRender(video.id);
      onRefresh();
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Render failed");
    } finally {
      setRendering(false);
    }
  }

  const rs = video.render_spec;
  const isAssemble = !!rs?.sequence;
  const hasContent = !!video.source_file_path || isAssemble || (rs?.storyboard_images?.length ?? 0) > 0;
  const isReady = video.status === "ready" && video.preview_url;
  const canRender = hasContent && !rendering;

  return (
    <div style={{ height: "100%", overflowY: "auto", padding: "32px", maxWidth: 720, display: "flex", flexDirection: "column", gap: 28 }}>

      {/* Platform */}
      <Section title="Platform">
        <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 10 }}>
          {PLATFORMS.map((p) => (
            <button
              key={p.id}
              onClick={() => setPlatform(p.id)}
              style={{
                textAlign: "left",
                padding: "12px 14px",
                borderRadius: 8,
                background: platform === p.id ? "rgba(77,124,254,0.1)" : "var(--elevated)",
                border: `1px solid ${platform === p.id ? "var(--accent-blue)" : "var(--border-subtle)"}`,
                cursor: "pointer",
              }}
            >
              <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 4 }}>
                <span style={{ fontSize: 16 }}>{p.icon}</span>
                <span style={{ fontSize: 13, fontWeight: 600, color: "var(--text-primary)" }}>{p.label}</span>
              </div>
              <div style={{ fontSize: 11, color: "var(--text-muted)" }}>{p.dims}</div>
            </button>
          ))}
        </div>
      </Section>

      {/* Captions */}
      <Section title="Caption style">
        <div style={{ display: "flex", gap: 10 }}>
          {CAPTION_STYLES.map((c) => (
            <button
              key={c.id}
              onClick={() => setCaptionStyle(c.id)}
              style={{
                flex: 1,
                padding: "10px",
                borderRadius: 8,
                background: captionStyle === c.id ? "rgba(77,124,254,0.1)" : "var(--elevated)",
                border: `1px solid ${captionStyle === c.id ? "var(--accent-blue)" : "var(--border-subtle)"}`,
                cursor: "pointer",
                textAlign: "center",
              }}
            >
              <div style={{ fontSize: 13, fontWeight: 600, color: "var(--text-primary)", marginBottom: 3 }}>{c.label}</div>
              <div style={{ fontSize: 11, color: "var(--text-muted)" }}>{c.desc}</div>
            </button>
          ))}
        </div>
      </Section>

      {/* Multi-format */}
      <Section title="Export formats">
        <button
          onClick={() => setMultiFormat((v) => !v)}
          style={{
            padding: "10px 14px",
            borderRadius: 8,
            background: multiFormat ? "rgba(77,124,254,0.1)" : "var(--elevated)",
            border: `1px solid ${multiFormat ? "var(--accent-blue)" : "var(--border-subtle)"}`,
            cursor: "pointer",
            textAlign: "left",
            width: "100%",
          }}
        >
          <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
            <div>
              <div style={{ fontSize: 13, fontWeight: 600, color: "var(--text-primary)", marginBottom: 3 }}>
                Multi-format bundle
              </div>
              <div style={{ fontSize: 11, color: "var(--text-muted)" }}>
                Generates 9:16, 1:1, and 16:9 simultaneously
              </div>
            </div>
            <div style={{
              width: 20, height: 20, borderRadius: 5,
              background: multiFormat ? "var(--accent-blue)" : "var(--border-subtle)",
              display: "flex", alignItems: "center", justifyContent: "center",
              fontSize: 12, color: "#fff", flexShrink: 0,
            }}>
              {multiFormat ? "✓" : ""}
            </div>
          </div>
        </button>
      </Section>

      {/* Intensity dial — SFX & transition aggressiveness (tied to the archetype) */}
      <Section title="Intensity">
        <div style={{ fontSize: 11, color: "var(--text-muted)", marginBottom: 8, lineHeight: 1.5 }}>
          Drives transition and sound-design density. Lower = restrained (educational);
          higher = hot (ad / hype). Defaults to the archetype.
        </div>
        <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
          <span style={{ fontSize: 11, color: "var(--text-muted)" }}>Calm</span>
          <input
            type="range" min={0} max={1} step={0.05}
            value={intensity ?? 0.5}
            onChange={(e) => commitIntensity(parseFloat(e.target.value))}
            style={{ flex: 1 }}
          />
          <span style={{ fontSize: 11, color: "var(--text-muted)" }}>Hot</span>
          <span style={{ fontSize: 12, color: "var(--accent-blue)", fontWeight: 600, minWidth: 32, textAlign: "right" }}>
            {(intensity ?? 0.5).toFixed(2)}
          </span>
        </div>
      </Section>

      {/* Export quality — draft (fast, low-res) vs final */}
      <Section title="Export quality">
        <div style={{ display: "flex", gap: 10 }}>
          {[
            { id: "final" as const, label: "Final", desc: "Full resolution, captions" },
            { id: "draft" as const, label: "Draft", desc: "Fast 540p proxy for review" },
          ].map((q) => (
            <button
              key={q.id}
              onClick={() => setQuality(q.id)}
              style={{
                flex: 1,
                padding: "10px",
                borderRadius: 8,
                background: quality === q.id ? "rgba(77,124,254,0.1)" : "var(--elevated)",
                border: `1px solid ${quality === q.id ? "var(--accent-blue)" : "var(--border-subtle)"}`,
                cursor: "pointer",
                textAlign: "center",
              }}
            >
              <div style={{ fontSize: 13, fontWeight: 600, color: "var(--text-primary)", marginBottom: 3 }}>{q.label}</div>
              <div style={{ fontSize: 11, color: "var(--text-muted)" }}>{q.desc}</div>
            </button>
          ))}
        </div>
      </Section>

      {/* Render */}
      <Section title="Render">
        {!hasContent ? (
          <div style={{ fontSize: 13, color: "var(--text-muted)" }}>
            Add footage in the Studio tab first (upload, assemble clips, or generate a script).
          </div>
        ) : isReady ? (
          <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
            <div style={{
              padding: "12px 14px",
              borderRadius: 8,
              background: "rgba(0,212,168,0.08)",
              border: "1px solid rgba(0,212,168,0.25)",
              fontSize: 13,
              color: "var(--accent-teal)",
              display: "flex",
              alignItems: "center",
              gap: 8,
            }}>
              ✓ Render ready
            </div>
            <a
              href={`${BASE}${video.preview_url}`}
              download
              style={{
                display: "inline-block",
                background: "var(--accent-teal)",
                border: "none",
                borderRadius: 7,
                padding: "10px 22px",
                fontSize: 13,
                fontWeight: 600,
                color: "#0A0A0F",
                textDecoration: "none",
                textAlign: "center",
              }}
            >
              ↓ Download {PLATFORMS.find((p) => p.id === platform)?.label}
            </a>
            <button
              onClick={startRender}
              disabled={rendering}
              style={{
                background: "none",
                border: "1px solid var(--border-subtle)",
                borderRadius: 7,
                padding: "8px 18px",
                fontSize: 12,
                color: "var(--text-muted)",
                cursor: "pointer",
              }}
            >
              Re-render
            </button>
          </div>
        ) : (
          <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
            {rendering && (
              <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
                <div style={{ width: "100%", height: 3, background: "var(--border-subtle)", borderRadius: 2 }}>
                  <div style={{
                    height: "100%",
                    width: "60%",
                    background: "var(--accent-blue)",
                    borderRadius: 2,
                    animation: "pulse 1.5s ease-in-out infinite",
                  }} />
                </div>
              </div>
            )}
            <button
              onClick={startRender}
              disabled={!canRender}
              style={{
                background: canRender ? "var(--accent-blue)" : "var(--elevated)",
                border: "none",
                borderRadius: 7,
                padding: "11px 24px",
                fontSize: 14,
                fontWeight: 600,
                color: canRender ? "#fff" : "var(--text-muted)",
                cursor: canRender ? "pointer" : "not-allowed",
              }}
            >
              {rendering ? "Rendering with FFmpeg…" : "Start render"}
            </button>
            {error && <div style={{ fontSize: 12, color: "var(--destructive)" }}>{error}</div>}
            <div style={{ fontSize: 12, color: "var(--text-muted)", lineHeight: 1.5 }}>
              Renders are processed locally via FFmpeg.{" "}
              {video.status === "draft" || !video.segments ? "Run transcription + analysis in Studio first for captions." : ""}
            </div>
          </div>
        )}
      </Section>

      {/* Schedule & publish — first-class for every pipeline. Available once a
          render is ready; scheduled posts surface on the Calendar. */}
      <Section title="Schedule & publish">
        {scheduled ? (
          <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
            <div style={{
              padding: "12px 14px",
              borderRadius: 8,
              background: "rgba(77,124,254,0.08)",
              border: "1px solid rgba(77,124,254,0.25)",
              fontSize: 13,
              color: "var(--accent-blue)",
              display: "flex",
              alignItems: "center",
              gap: 8,
            }}>
              ✓ Scheduled — it&apos;s on your Calendar and will auto-publish at the chosen time.
            </div>
            <div style={{ display: "flex", gap: 10 }}>
              <Link
                href="/calendar"
                style={{
                  background: "var(--accent-blue)", border: "none", borderRadius: 7,
                  padding: "9px 18px", fontSize: 13, fontWeight: 600, color: "#fff",
                  textDecoration: "none",
                }}
              >
                View on Calendar →
              </Link>
              <button
                onClick={() => { setScheduled(false); setScheduleOpen(true); }}
                style={{
                  background: "none", border: "1px solid var(--border-subtle)", borderRadius: 7,
                  padding: "9px 18px", fontSize: 13, color: "var(--text-body)", cursor: "pointer",
                }}
              >
                Schedule another
              </button>
            </div>
          </div>
        ) : (
          <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
            <div style={{ fontSize: 12, color: "var(--text-muted)", lineHeight: 1.5 }}>
              Pick a platform and time — Cue queues the post and auto-publishes it. Scheduled
              items appear on the <Link href="/calendar" style={{ color: "var(--accent-blue)", textDecoration: "none" }}>Calendar</Link>.
            </div>
            <button
              onClick={() => setScheduleOpen(true)}
              disabled={!isReady}
              title={isReady ? "" : "Render this video first"}
              style={{
                alignSelf: "flex-start",
                background: isReady ? "rgba(77,124,254,0.1)" : "var(--elevated)",
                border: `1px solid ${isReady ? "var(--accent-blue)" : "var(--border-subtle)"}`,
                borderRadius: 7,
                padding: "9px 18px",
                fontSize: 13,
                fontWeight: 600,
                color: isReady ? "var(--accent-blue)" : "var(--text-muted)",
                cursor: isReady ? "pointer" : "not-allowed",
              }}
            >
              📅 Schedule publish
            </button>
            {!isReady && (
              <div style={{ fontSize: 11, color: "var(--text-muted)" }}>
                Render this video above before scheduling.
              </div>
            )}
          </div>
        )}
      </Section>

      <ScheduleModal
        open={scheduleOpen}
        video={{
          id: video.id,
          project_id: video.project_id,
          title: video.title,
          status: video.status,
          preview_url: video.preview_url,
        }}
        onClose={() => setScheduleOpen(false)}
        onSubmit={async (input) => { await createSchedule(input); setScheduled(true); }}
      />
    </div>
  );
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div>
      <div style={{
        fontSize: 11,
        fontWeight: 700,
        textTransform: "uppercase",
        letterSpacing: "0.06em",
        color: "var(--text-muted)",
        marginBottom: 12,
      }}>
        {title}
      </div>
      {children}
    </div>
  );
}

async function pollRender(videoId: string, maxAttempts = 60) {
  for (let i = 0; i < maxAttempts; i++) {
    await new Promise((r) => setTimeout(r, 2000));
    const data = await api.get<{ status: string }>(`/api/render/${videoId}/status`);
    if (data.status === "ready") return;
    if (data.status === "error") throw new Error("Render failed");
  }
  throw new Error("Render timed out");
}
