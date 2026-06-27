"use client";
import { useState } from "react";
import { AppShell } from "@/components/layout/AppShell";
import { CreateProjectModal } from "@/components/projects/CreateProjectModal";
import { FilmIcon } from "@/components/layout/icons";

const ACCENT = "#F59E0B";
const ACCENT_RGB = "245,158,11";

export default function PipelineCPage() {
  const [showCreate, setShowCreate] = useState(false);

  return (
    <AppShell>
      <div>
        <div style={{ marginBottom: 40 }}>
          <div style={{ display: "flex", alignItems: "center", gap: 10, marginBottom: 8 }}>
            <div style={{
              width: 32, height: 32, borderRadius: 8,
              background: `rgba(${ACCENT_RGB},0.12)`,
              display: "flex", alignItems: "center", justifyContent: "center",
            }}>
              <FilmIcon size={16} style={{ color: ACCENT }} />
            </div>
            <h1 style={{ fontSize: 22, fontWeight: 700, color: "var(--text-primary)", margin: 0 }}>
              Pipeline C
            </h1>
            <span style={{
              fontSize: 11, fontWeight: 600, color: ACCENT,
              background: `rgba(${ACCENT_RGB},0.12)`, border: `1px solid rgba(${ACCENT_RGB},0.25)`,
              borderRadius: 4, padding: "2px 7px",
            }}>
              LONG-FORM → SHORTS
            </span>
          </div>
          <p style={{ color: "var(--text-body)", fontSize: 14, margin: 0, maxWidth: 560 }}>
            Drop a podcast, interview, webinar, or livestream. Cue watches the whole thing like a
            human editor — finds the moments worth publishing, and auto-edits each one into a
            captioned, vertical short. You review the gallery and keep the winners.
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
                background: `rgba(${ACCENT_RGB},0.12)`, border: `1px solid rgba(${ACCENT_RGB},0.2)`,
                display: "flex", alignItems: "center", justifyContent: "center",
                fontSize: 12, fontWeight: 700, color: ACCENT, marginBottom: 12,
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
          background: ACCENT, border: "none", borderRadius: 8,
          padding: "12px 24px", fontSize: 14, fontWeight: 600, color: "#0A0A0F", cursor: "pointer",
        }}>
          <FilmIcon size={16} style={{ color: "#0A0A0F" }} />
          New Sequence Project
        </button>
      </div>
      <CreateProjectModal open={showCreate} onClose={() => setShowCreate(false)} initialPipeline="C" />
    </AppShell>
  );
}

const STEPS = [
  { title: "Upload long-form", desc: "One file — a 45-min podcast, a 2-hour stream, a webinar, a vlog." },
  { title: "Pick the use case", desc: "Podcast, interview, webinar, vlog, talking-head, or demo — tunes what counts as a moment." },
  { title: "AI finds the moments", desc: "Transcribes, analyses engagement, and discovers the self-contained clips worth posting." },
  { title: "Auto-edits each", desc: "Vertical framing, word-level captions, and a hook — every candidate becomes a finished short." },
  { title: "Review the gallery", desc: "Watch the candidates, keep the winners, discard the rest." },
  { title: "Tweak & export", desc: "Open any clip in the full studio editor to fine-tune, then export per platform." },
];
