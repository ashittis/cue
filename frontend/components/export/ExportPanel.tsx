"use client";

import { useState } from "react";
import { ProjectVideo } from "@/types/project";
import { api } from "@/lib/api";

const BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

const PLATFORMS = [
  { id: "instagram_reels", label: "Instagram Reels", icon: "📸", dims: "1080×1920 · 30fps · 90s max" },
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
  const [rendering, setRendering] = useState(false);
  const [error, setError] = useState("");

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

  const isReady = video.status === "ready" && video.preview_url;
  const canRender = !!video.source_file_path && !rendering;

  return (
    <div style={{ padding: "32px", maxWidth: 720, display: "flex", flexDirection: "column", gap: 28 }}>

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

      {/* Render */}
      <Section title="Render">
        {!video.source_file_path ? (
          <div style={{ fontSize: 13, color: "var(--text-muted)" }}>
            Upload a video in the Studio tab first.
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
