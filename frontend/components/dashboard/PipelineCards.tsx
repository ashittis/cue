"use client";

import { SparkleIcon, UploadIcon, FilmIcon } from "../layout/icons";

export function PipelineCards({ onNew }: { onNew?: (pipeline?: "A" | "B" | "C") => void }) {
  return (
    <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr", gap: 12 }}>
      <PipelineCard
        label="Pipeline A"
        title="Generate from idea"
        description="Type a prompt or paste a script — Cue builds the entire video from scratch."
        accent="var(--accent-violet)"
        accentRgb="123,92,240"
        Icon={SparkleIcon}
        onClick={() => onNew?.("A")}
      />
      <PipelineCard
        label="Pipeline B"
        title="Upload footage"
        description="Upload a raw video or podcast — Cue transcribes, scores, and edits it for you."
        accent="var(--accent-teal)"
        accentRgb="16,185,129"
        Icon={UploadIcon}
        onClick={() => onNew?.("B")}
      />
      <PipelineCard
        label="Pipeline C"
        title="Sequence to shorts"
        description="Drop a long podcast or stream — Cue finds the best moments and auto-edits each into a short."
        accent="#F59E0B"
        accentRgb="245,158,11"
        Icon={FilmIcon}
        onClick={() => onNew?.("C")}
      />
    </div>
  );
}

function PipelineCard({
  label,
  title,
  description,
  accent,
  accentRgb,
  Icon,
  onClick,
}: {
  label: string;
  title: string;
  description: string;
  accent: string;
  accentRgb: string;
  Icon: React.ComponentType<{ size?: number; style?: React.CSSProperties }>;
  onClick: () => void;
}) {
  return (
    <button
      onClick={onClick}
      className="transition-colors"
      style={{
        textAlign: "left",
        padding: "16px",
        borderRadius: 8,
        background: "var(--surface)",
        border: "1px solid var(--border-subtle)",
        boxShadow: "var(--card-shadow)",
        cursor: "pointer",
      }}
      onMouseEnter={(e) => {
        e.currentTarget.style.backgroundColor = "var(--elevated)";
        e.currentTarget.style.borderColor = "var(--border-strong)";
      }}
      onMouseLeave={(e) => {
        e.currentTarget.style.backgroundColor = "var(--surface)";
        e.currentTarget.style.borderColor = "var(--border-subtle)";
      }}
    >
      <div style={{
        width: 28, height: 28, borderRadius: 6, marginBottom: 12,
        background: `rgba(${accentRgb},0.12)`, border: `1px solid rgba(${accentRgb},0.2)`,
        display: "flex", alignItems: "center", justifyContent: "center",
      }}>
        <Icon size={13} style={{ color: accent }} />
      </div>

      <div style={{
        fontSize: 10, fontWeight: 600, color: accent,
        letterSpacing: "0.06em", textTransform: "uppercase", marginBottom: 3,
      }}>
        {label}
      </div>
      <div style={{ fontSize: 13, fontWeight: 600, color: "var(--text-primary)", marginBottom: 5, letterSpacing: "-0.01em" }}>
        {title}
      </div>
      <div style={{ fontSize: 12, color: "var(--text-muted)", lineHeight: 1.5 }}>
        {description}
      </div>
    </button>
  );
}
