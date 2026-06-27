"use client";
/**
 * EDL editor toolbar — tool selection (select/razor), snapping, undo/redo, save,
 * and revert-to-auto. Reads/writes the EDL store. Shown only for Pipeline B once
 * the editable timeline is active.
 */
import { useState } from "react";
import { useEdlStore } from "@/store/edl";
import { analyseVideo, analyseSelection } from "@/lib/api";

export function EditorToolbar() {
  const {
    tool, setTool, snap, toggleSnap, undo, redo, past, future, dirty, origin, proxyRendering,
    save, revertToAuto, videoId, selStart, selEnd, setSelection, brollProgress,
  } = useEdlStore();
  const [busy, setBusy] = useState(false);
  const [analysing, setAnalysing] = useState(false);
  const hasSelection = selStart != null && selEnd != null;

  async function onAnalyse() {
    if (!videoId) return;
    setAnalysing(true);
    try { await analyseVideo(videoId); } finally { setTimeout(() => setAnalysing(false), 800); }
    // New markers arrive over WS (suggestions_updated → refreshSuggestions).
  }
  async function onAnalyseSelection() {
    if (!videoId || !hasSelection) return;
    setAnalysing(true);
    try { await analyseSelection(videoId, selStart!, selEnd!); setSelection(null, null); }
    finally { setTimeout(() => setAnalysing(false), 800); }
  }

  async function onRevert() {
    if (!confirm("Revert to the auto-generated edit? Your manual changes will be lost.")) return;
    setBusy(true);
    try { await revertToAuto(); } finally { setBusy(false); }
  }
  async function onSave() {
    setBusy(true);
    try { await save(); } finally { setBusy(false); }
  }

  return (
    <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
      <button onClick={onAnalyse} disabled={analysing}
        style={{ padding: "3px 10px", fontSize: 11, fontWeight: 600, borderRadius: 5, cursor: "pointer",
          border: "1px solid var(--accent-violet)", background: "rgba(139,107,255,0.12)", color: "var(--accent-violet)" }}>
        {analysing ? "Analysing…" : "✨ Analyse"}
      </button>
      {hasSelection && (
        <button onClick={onAnalyseSelection} disabled={analysing}
          style={{ padding: "3px 9px", fontSize: 11, borderRadius: 5, cursor: "pointer",
            border: "1px solid var(--accent-violet)", background: "transparent", color: "var(--accent-violet)" }}>
          Analyse selection
        </button>
      )}
      <Divider />
      <Btn active={tool === "select"} onClick={() => setTool("select")} title="Select / move / trim (V)">▭</Btn>
      <Btn active={tool === "razor"} onClick={() => setTool("razor")} title="Razor — click a clip to split (C)">▮▮</Btn>
      <Divider />
      <Btn active={snap} onClick={toggleSnap} title="Snap to edges / markers">⌁</Btn>
      <Divider />
      <Btn onClick={undo} disabled={!past.length} title="Undo (⌘Z)">↶</Btn>
      <Btn onClick={redo} disabled={!future.length} title="Redo (⇧⌘Z)">↷</Btn>
      <Divider />
      {origin === "edited" && (
        <button onClick={onSave} disabled={busy}
          style={{ padding: "3px 9px", fontSize: 11, borderRadius: 5, cursor: "pointer",
            border: "1px solid var(--border-subtle)", background: dirty ? "var(--accent-blue)18" : "transparent",
            color: dirty ? "var(--accent-blue)" : "var(--text-muted)" }}>
          {dirty ? "Save*" : "Saved"}
        </button>
      )}
      <button onClick={onRevert} disabled={busy}
        style={{ padding: "3px 9px", fontSize: 11, borderRadius: 5, cursor: "pointer",
          border: "1px solid var(--border-subtle)", background: "transparent", color: "var(--text-muted)" }}>
        Revert to auto
      </button>
      {brollProgress && (
        <span style={{ fontSize: 10, color: "var(--accent-violet)" }}>
          ✨ Generating b-roll {brollProgress.done}/{brollProgress.total}…
        </span>
      )}
      {proxyRendering && <span style={{ fontSize: 10, color: "var(--accent-amber)" }}>preview…</span>}
    </div>
  );
}

function Btn({ children, onClick, active, disabled, title }: {
  children: React.ReactNode; onClick: () => void; active?: boolean; disabled?: boolean; title: string;
}) {
  return (
    <button onClick={onClick} disabled={disabled} title={title}
      style={{ minWidth: 26, height: 24, padding: "0 6px", fontSize: 12, lineHeight: 1, borderRadius: 4, cursor: disabled ? "default" : "pointer",
        border: `1px solid ${active ? "var(--accent-blue)" : "var(--border-subtle)"}`,
        background: active ? "var(--accent-blue)18" : "transparent",
        color: disabled ? "var(--text-disabled, #555)" : active ? "var(--accent-blue)" : "var(--text-muted)" }}>
      {children}
    </button>
  );
}

function Divider() {
  return <div style={{ width: 1, height: 16, background: "var(--border-subtle)", margin: "0 2px" }} />;
}
