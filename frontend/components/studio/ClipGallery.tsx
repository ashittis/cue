"use client";
import { useEffect, useRef, useState } from "react";
import type { ProjectVideo, SequenceClip } from "@/types/project";
import {
  getSequenceClips,
  startDiscovery,
  setClipKept,
  deleteSequenceClip,
  mediaUrl,
} from "@/lib/api";

const API_BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8001";
const WS_BASE = API_BASE.replace(/^http/, "ws");
const ACCENT = "#F59E0B";

type Phase = "idle" | "discovering" | "ready";

interface Props {
  source: ProjectVideo;            // the uploaded long-form source video
  onOpenClip: (clip: SequenceClip) => void;
  autoStart?: boolean;             // kick discovery immediately (just-uploaded)
}

/**
 * The Sequence (Pipeline C) review surface: discovers + auto-edits the source into
 * candidate shorts, then shows them as a gallery to keep / discard / open in the
 * studio. Live results stream over /ws/{source.id}.
 */
export function ClipGallery({ source, onOpenClip, autoStart = false }: Props) {
  const [clips, setClips] = useState<SequenceClip[]>([]);
  const [phase, setPhase] = useState<Phase>("idle");
  const [detail, setDetail] = useState("");
  const [error, setError] = useState("");
  const [showSource, setShowSource] = useState(false);
  const startedRef = useRef(false);
  const wsRef = useRef<WebSocket | null>(null);

  function upsert(clip: SequenceClip) {
    setClips((prev) => {
      const i = prev.findIndex((c) => c.id === clip.id);
      const next = i >= 0 ? prev.map((c) => (c.id === clip.id ? clip : c)) : [...prev, clip];
      return next.sort((a, b) => b.score - a.score);
    });
  }

  async function refetch() {
    try {
      const r = await getSequenceClips(source.id);
      setClips(r.clips);
      if (r.clips.length && r.status !== "analysing") setPhase("ready");
      return r;
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load clips");
      return null;
    }
  }

  async function runDiscovery() {
    if (startedRef.current) return;
    startedRef.current = true;
    setError("");
    setPhase("discovering");
    setDetail("Starting…");
    try {
      await startDiscovery(source.id);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to start discovery");
      setPhase(clips.length ? "ready" : "idle");
      startedRef.current = false;
    }
  }

  // Initial load + optional auto-start, and a live socket for streamed results.
  useEffect(() => {
    let cancelled = false;
    (async () => {
      const r = await refetch();
      if (cancelled) return;
      if (r && r.status === "analysing") {
        setPhase("discovering");
        startedRef.current = true;
      } else if (autoStart && r && r.clips.length === 0) {
        runDiscovery();
      }
    })();

    const ws = new WebSocket(`${WS_BASE}/ws/${source.id}`);
    wsRef.current = ws;
    const heartbeat = setInterval(() => {
      if (ws.readyState === WebSocket.OPEN) ws.send("ping");
    }, 20000);
    ws.onmessage = (ev) => {
      let msg: Record<string, unknown>;
      try { msg = JSON.parse(ev.data); } catch { return; }
      if (msg.type === "ping" || msg.type === "pong") return;
      if (msg.type === "progress") {
        const step = String(msg.step ?? "");
        const d = String(msg.detail ?? "");
        if (msg.status === "error") { setError(d); return; }
        setPhase("discovering");
        setDetail(d || step);
      } else if (msg.type === "clip_ready" && msg.clip) {
        upsert(msg.clip as SequenceClip);
      } else if (msg.type === "discovery_done") {
        setPhase("ready");
        setDetail("");
        refetch();
      }
    };
    ws.onerror = () => {};

    return () => {
      cancelled = true;
      clearInterval(heartbeat);
      ws.close();
      wsRef.current = null;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [source.id]);

  async function toggleKept(clip: SequenceClip) {
    const next = !clip.kept;
    upsert({ ...clip, kept: next });
    try { await setClipKept(clip.id, next); } catch { upsert(clip); }
  }

  async function discard(clip: SequenceClip) {
    setClips((prev) => prev.filter((c) => c.id !== clip.id));
    try { await deleteSequenceClip(clip.id); } catch { refetch(); }
  }

  const kept = clips.filter((c) => c.kept).length;

  return (
    <div style={{ height: "100%", overflowY: "auto", padding: "20px 24px" }}>
      {/* Header / status */}
      <div style={{ display: "flex", alignItems: "center", gap: 12, marginBottom: 16 }}>
        <div>
          <div style={{ fontSize: 15, fontWeight: 700, color: "var(--text-primary)" }}>
            Discovered clips
          </div>
          <div style={{ fontSize: 12, color: "var(--text-muted)" }}>
            {clips.length} candidates · {kept} kept
          </div>
        </div>
        <div style={{ flex: 1 }} />
        {phase === "discovering" && (
          <div style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 12, color: ACCENT }}>
            <Spinner />
            <span>{detail || "Finding moments…"}</span>
          </div>
        )}
        {source.source_file_path && (
          <button
            onClick={() => setShowSource((s) => !s)}
            style={{ ...smallBtn, padding: "8px 14px", color: showSource ? ACCENT : "var(--text-muted)",
              borderColor: showSource ? ACCENT : "var(--border-subtle)" }}
          >
            {showSource ? "Hide source" : "View source"}
          </button>
        )}
        {phase !== "discovering" && (
          <button
            onClick={() => { startedRef.current = false; runDiscovery(); }}
            style={ctaBtn}
          >
            {clips.length ? "Re-run discovery" : "Find moments"}
          </button>
        )}
      </div>

      {/* Source video viewer — the long-form upload Pipeline C is cutting from. */}
      {showSource && source.source_file_path && (
        <div style={{ marginBottom: 16, background: "var(--surface)", border: "1px solid var(--border-subtle)",
          borderRadius: 10, padding: 12 }}>
          <div style={{ fontSize: 11, color: "var(--text-muted)", marginBottom: 8 }}>
            Source · {source.title || "long-form video"}
          </div>
          <video
            src={mediaUrl(source.source_file_path)}
            controls
            preload="metadata"
            style={{ width: "100%", maxHeight: 360, borderRadius: 6, background: "#000" }}
          />
        </div>
      )}

      {error && <div style={{ fontSize: 12, color: "var(--destructive)", marginBottom: 12 }}>{error}</div>}

      {/* Empty / loading state */}
      {clips.length === 0 && phase !== "discovering" && (
        <div style={{ color: "var(--text-muted)", fontSize: 13, padding: "40px 0", textAlign: "center" }}>
          No clips yet. Run discovery to find the moments worth publishing.
        </div>
      )}
      {clips.length === 0 && phase === "discovering" && (
        <div style={{ color: "var(--text-muted)", fontSize: 13, padding: "40px 0", textAlign: "center" }}>
          Watching the footage and finding clip-worthy moments…
        </div>
      )}

      {/* Gallery grid */}
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(200px, 1fr))", gap: 16 }}>
        {clips.map((clip) => (
          <ClipCard
            key={clip.id}
            clip={clip}
            onOpen={() => onOpenClip(clip)}
            onToggleKept={() => toggleKept(clip)}
            onDiscard={() => discard(clip)}
          />
        ))}
      </div>
    </div>
  );
}

function ClipCard({
  clip, onOpen, onToggleKept, onDiscard,
}: {
  clip: SequenceClip;
  onOpen: () => void;
  onToggleKept: () => void;
  onDiscard: () => void;
}) {
  const proxy = clip.proxy_url ? mediaUrl(clip.proxy_url) : null;
  const scorePct = Math.round((clip.score || 0) * 100);
  return (
    <div style={{
      background: "var(--surface)",
      border: `1px solid ${clip.kept ? "var(--border-subtle)" : "var(--border-subtle)"}`,
      borderRadius: 10,
      overflow: "hidden",
      opacity: clip.kept ? 1 : 0.55,
      transition: "opacity 0.15s",
    }}>
      {/* Vertical preview */}
      <div style={{ position: "relative", aspectRatio: "9/16", background: "var(--elevated)" }}>
        {proxy ? (
          <video
            src={proxy}
            controls
            preload="metadata"
            style={{ width: "100%", height: "100%", objectFit: "cover" }}
          />
        ) : (
          <div style={{ width: "100%", height: "100%", display: "flex", alignItems: "center", justifyContent: "center", fontSize: 11, color: "var(--text-muted)" }}>
            {clip.status === "ready" ? "no preview" : "editing…"}
          </div>
        )}
        {/* Score badge */}
        <span style={{
          position: "absolute", top: 6, left: 6, fontSize: 10, fontWeight: 700,
          color: "#0A0A0F", background: ACCENT, borderRadius: 4, padding: "2px 6px",
        }}>
          {scorePct}
        </span>
        <span style={{
          position: "absolute", top: 6, right: 6, fontSize: 10, fontWeight: 600,
          color: "#fff", background: "rgba(0,0,0,0.6)", borderRadius: 4, padding: "2px 6px",
          fontFamily: "var(--font-ibm-mono, monospace)",
        }}>
          {clip.duration.toFixed(0)}s
        </span>
      </div>

      {/* Meta */}
      <div style={{ padding: "9px 11px" }}>
        <div style={{ fontSize: 12.5, fontWeight: 600, color: "var(--text-primary)", marginBottom: 3,
          display: "-webkit-box", WebkitLineClamp: 2, WebkitBoxOrient: "vertical", overflow: "hidden" }}>
          {clip.title}
        </div>
        {clip.hook && (
          <div style={{ fontSize: 11, color: "var(--text-muted)", lineHeight: 1.4, marginBottom: 8,
            display: "-webkit-box", WebkitLineClamp: 2, WebkitBoxOrient: "vertical", overflow: "hidden" }}>
            “{clip.hook}”
          </div>
        )}
        <div style={{ display: "flex", gap: 6 }}>
          <button onClick={onOpen} style={{ ...smallBtn, flex: 1, color: "var(--accent-blue)", borderColor: "var(--accent-blue)60" }}>
            Edit
          </button>
          <button onClick={onToggleKept} style={{ ...smallBtn, color: clip.kept ? "var(--accent-teal)" : "var(--text-muted)" }}>
            {clip.kept ? "✓ Kept" : "Keep"}
          </button>
          <button onClick={onDiscard} style={{ ...smallBtn, color: "var(--text-muted)" }} title="Discard">
            ✕
          </button>
        </div>
      </div>
    </div>
  );
}

function Spinner() {
  return (
    <span style={{
      width: 12, height: 12, borderRadius: "50%",
      border: `2px solid ${ACCENT}40`, borderTopColor: ACCENT,
      display: "inline-block", animation: "spin 0.7s linear infinite",
    }}>
      <style>{`@keyframes spin { to { transform: rotate(360deg); } }`}</style>
    </span>
  );
}

const ctaBtn: React.CSSProperties = {
  background: ACCENT, border: "none", borderRadius: 6,
  padding: "8px 16px", fontSize: 12, fontWeight: 600, color: "#0A0A0F", cursor: "pointer",
};

const smallBtn: React.CSSProperties = {
  background: "none", border: "1px solid var(--border-subtle)", borderRadius: 5,
  padding: "5px 8px", fontSize: 11, cursor: "pointer", color: "var(--text-muted)",
};
