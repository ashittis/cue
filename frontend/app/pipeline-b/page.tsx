"use client";
import { useState } from "react";
import { AppShell } from "@/components/layout/AppShell";
import { CreateProjectModal } from "@/components/projects/CreateProjectModal";
import { UploadIcon } from "@/components/layout/icons";

export default function PipelineBPage() {
  const [showCreate, setShowCreate] = useState(false);

  return (
    <AppShell>
      <div>
        <div style={{ marginBottom: 40 }}>
          <div style={{ display: "flex", alignItems: "center", gap: 10, marginBottom: 8 }}>
            <div style={{
              width: 32, height: 32, borderRadius: 8,
              background: "rgba(0,212,168,0.12)",
              display: "flex", alignItems: "center", justifyContent: "center",
            }}>
              <UploadIcon size={16} style={{ color: "var(--accent-teal)" }} />
            </div>
            <h1 style={{ fontSize: 22, fontWeight: 700, color: "var(--text-primary)", margin: 0 }}>
              Pipeline B
            </h1>
            <span style={{
              fontSize: 11, fontWeight: 600, color: "var(--accent-teal)",
              background: "rgba(0,212,168,0.12)", border: "1px solid rgba(0,212,168,0.25)",
              borderRadius: 4, padding: "2px 7px",
            }}>
              FOOTAGE → REEL
            </span>
          </div>
          <p style={{ color: "var(--text-body)", fontSize: 14, margin: 0, maxWidth: 520 }}>
            Upload raw footage. Cue transcribes, analyses engagement, detects beats, generates b-roll,
            and assembles a polished short-form reel — ready to export in under 2 minutes.
          </p>
        </div>

        <div style={{ display: "grid", gridTemplateColumns: "repeat(3, 1fr)", gap: 16, marginBottom: 40 }}>
          {STEPS.map((step, i) => (
            <div key={i} style={{
              background: "var(--surface)", border: "1px solid var(--border-subtle)",
              borderRadius: 10, padding: "18px 20px",
            }}>
              <div style={{
                width: 28, height: 28, borderRadius: "50%",
                background: "rgba(0,212,168,0.12)", border: "1px solid rgba(0,212,168,0.2)",
                display: "flex", alignItems: "center", justifyContent: "center",
                fontSize: 12, fontWeight: 700, color: "var(--accent-teal)", marginBottom: 12,
              }}>
                {i + 1}
              </div>
              <div style={{ fontSize: 13, fontWeight: 600, color: "var(--text-primary)", marginBottom: 4 }}>
                {step.title}
              </div>
              <div style={{ fontSize: 12, color: "var(--text-muted)", lineHeight: 1.5 }}>{step.desc}</div>
            </div>
          ))}
        </div>

        <button onClick={() => setShowCreate(true)} style={{
          display: "flex", alignItems: "center", gap: 8,
          background: "var(--accent-teal)", border: "none", borderRadius: 8,
          padding: "12px 24px", fontSize: 14, fontWeight: 600, color: "#0A0A0F", cursor: "pointer",
        }}>
          <UploadIcon size={16} style={{ color: "#0A0A0F" }} />
          New Footage Project
        </button>
      </div>
      <CreateProjectModal open={showCreate} onClose={() => setShowCreate(false)} />
    </AppShell>
  );
}

const STEPS = [
  { title: "Upload footage", desc: "Drag in raw video files — interviews, walkthroughs, UGC, product demos." },
  { title: "AI transcription + analysis", desc: "Word-level timestamps, engagement scoring, hook detection, beat sync." },
  { title: "Studio editor", desc: "Review timeline, approve b-roll cuts, adjust captions, then export." },
  { title: "B-roll generation", desc: "AI generates matching visuals for weak moments using your Project Bible." },
  { title: "Voice & music", desc: "Optional TTS voiceover via ElevenLabs, background music with sidechain ducking." },
  { title: "Multi-format export", desc: "Render for Instagram Reels, TikTok, YouTube Shorts in one click." },
];
