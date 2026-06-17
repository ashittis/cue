"use client";
import { useState } from "react";

interface Props {
  videoId: string;
  segmentIndex: number;
  opportunityIndex: number;
  onGenerated: () => void;
}

export function RefinePrompt({ videoId, segmentIndex, opportunityIndex, onGenerated }: Props) {
  const [open, setOpen] = useState(false);
  const [prompt, setPrompt] = useState("");
  const [loading, setLoading] = useState(false);

  const API_BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

  async function handleGenerate() {
    if (!prompt.trim()) return;
    setLoading(true);
    try {
      await fetch(`${API_BASE}/api/broll/${videoId}/generate`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          segment_index: segmentIndex,
          opportunity_index: opportunityIndex,
          override_prompt: prompt,
        }),
      });
      onGenerated();
      setOpen(false);
      setPrompt("");
    } catch {}
    setLoading(false);
  }

  if (!open) {
    return (
      <button
        onClick={() => setOpen(true)}
        style={{
          background: "none",
          border: "1px solid var(--border-subtle)",
          borderRadius: 5,
          padding: "3px 9px",
          fontSize: 11,
          color: "var(--text-muted)",
          cursor: "pointer",
        }}
      >
        Custom prompt
      </button>
    );
  }

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
      <textarea
        value={prompt}
        onChange={(e) => setPrompt(e.target.value)}
        placeholder="Override the generated prompt…"
        autoFocus
        rows={3}
        style={{
          width: "100%",
          background: "var(--elevated)",
          border: "1px solid var(--border-subtle)",
          borderRadius: 6,
          padding: "8px 10px",
          fontSize: 12,
          color: "var(--text-body)",
          resize: "vertical",
          boxSizing: "border-box",
        }}
      />
      <div style={{ display: "flex", gap: 6 }}>
        <button
          onClick={handleGenerate}
          disabled={loading || !prompt.trim()}
          style={{
            flex: 1,
            padding: "5px 0",
            background: "var(--accent-teal)",
            border: "none",
            borderRadius: 5,
            fontSize: 11,
            fontWeight: 600,
            color: "#000",
            cursor: loading ? "default" : "pointer",
            opacity: loading ? 0.6 : 1,
          }}
        >
          {loading ? "Generating…" : "Generate"}
        </button>
        <button
          onClick={() => setOpen(false)}
          style={{
            padding: "5px 10px",
            background: "none",
            border: "1px solid var(--border-subtle)",
            borderRadius: 5,
            fontSize: 11,
            color: "var(--text-muted)",
            cursor: "pointer",
          }}
        >
          Cancel
        </button>
      </div>
    </div>
  );
}
