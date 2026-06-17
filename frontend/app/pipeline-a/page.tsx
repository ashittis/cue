"use client";
import { useState } from "react";
import { AppShell } from "@/components/layout/AppShell";
import { CreateProjectModal } from "@/components/projects/CreateProjectModal";
import { SparkleIcon } from "@/components/layout/icons";

export default function PipelineAPage() {
  const [showCreate, setShowCreate] = useState(false);

  return (
    <AppShell>
      <div>
        <div style={{ marginBottom: 40 }}>
          <div style={{ display: "flex", alignItems: "center", gap: 10, marginBottom: 8 }}>
            <div style={{
              width: 32, height: 32, borderRadius: 8,
              background: "rgba(123,92,240,0.12)",
              display: "flex", alignItems: "center", justifyContent: "center",
            }}>
              <SparkleIcon size={16} style={{ color: "var(--accent-violet)" }} />
            </div>
            <h1 style={{ fontSize: 22, fontWeight: 700, color: "var(--text-primary)", margin: 0 }}>
              Pipeline A
            </h1>
            <span style={{
              fontSize: 11, fontWeight: 600, color: "var(--accent-violet)",
              background: "rgba(123,92,240,0.12)", border: "1px solid rgba(123,92,240,0.25)",
              borderRadius: 4, padding: "2px 7px",
            }}>
              SCRIPT → VIDEO
            </span>
          </div>
          <p style={{ color: "var(--text-body)", fontSize: 14, margin: 0, maxWidth: 520 }}>
            Type an idea or brief. Cue writes the script, generates visuals, adds voiceover,
            and produces a complete short-form video — no footage required.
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
                background: "rgba(123,92,240,0.12)", border: "1px solid rgba(123,92,240,0.2)",
                display: "flex", alignItems: "center", justifyContent: "center",
                fontSize: 12, fontWeight: 700, color: "var(--accent-violet)", marginBottom: 12,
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
          background: "var(--accent-violet)", border: "none", borderRadius: 8,
          padding: "12px 24px", fontSize: 14, fontWeight: 600, color: "#fff", cursor: "pointer",
        }}>
          <SparkleIcon size={16} style={{ color: "#fff" }} />
          New Script Project
        </button>
      </div>
      <CreateProjectModal open={showCreate} onClose={() => setShowCreate(false)} />
    </AppShell>
  );
}

const STEPS = [
  { title: "Enter your idea", desc: "Describe your video concept, target audience, and key message." },
  { title: "Script generation", desc: "GPT-4o writes a hook, main content, and CTA with 3 hook variants." },
  { title: "Visual storyboard", desc: "Each script beat maps to a generated image or b-roll clip." },
  { title: "Project Bible", desc: "Define characters, locations, and style for visual consistency." },
  { title: "Voice & music", desc: "ElevenLabs voiceover with your chosen voice. Music with beat sync." },
  { title: "Studio & export", desc: "Fine-tune in the editor, then render for any platform." },
];
