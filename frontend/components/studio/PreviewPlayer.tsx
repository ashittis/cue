"use client";
/**
 * Pipeline B editor preview — a phone-framed player wired to the EDL store.
 *
 * Source is the debounced low-res proxy (re-rendered server-side on each edit);
 * falls back to the finished render / raw upload until the first proxy lands. The
 * playhead is synced both ways: the player drives store.playhead as it plays, and
 * a timeline scrub drives the player's currentTime. The proxy URL is cache-busted
 * by version so a re-render actually reloads, and currentTime is preserved across
 * the swap so the user doesn't lose their place.
 *
 * Selecting a clip shows a draggable focus dot over the frame — that writes the
 * manual reframe point (item.reframe), overriding the center-crop fallback.
 */
import { useEffect, useRef } from "react";
import { ProjectVideo } from "@/types/project";
import { useEdlStore } from "@/store/edl";
import { setItemReframe, itemById, updateOverlay } from "@/lib/edl/ops";

const BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8001";

function absolute(url: string | null): string | null {
  if (!url) return null;
  return url.startsWith("/") ? `${BASE}${url}` : url;
}

export function PreviewPlayer({ video }: { video: ProjectVideo }) {
  const {
    edl, proxyUrl, proxyVersion, proxyRendering, playhead, playing,
    setPlayhead, setPlaying, selectedItemId, commit, selectedOverlayId,
  } = useEdlStore();

  const videoRef = useRef<HTMLVideoElement>(null);
  const lastTimeRef = useRef(0);
  const seekingExternally = useRef(false);

  // Source: proxy (cache-busted by version) → finished render → raw upload.
  const src = proxyUrl
    ? `${absolute(proxyUrl)}?v=${proxyVersion}`
    : absolute(video.preview_url) ?? absolute(video.source_file_path);

  // Restore playback position across a proxy swap.
  function onLoadedMetadata() {
    const v = videoRef.current;
    if (v && lastTimeRef.current > 0 && lastTimeRef.current < v.duration) {
      v.currentTime = lastTimeRef.current;
    }
  }

  // Timeline scrub → player. Guard against echo from the player's own timeupdate.
  useEffect(() => {
    const v = videoRef.current;
    if (!v) return;
    if (Math.abs(v.currentTime - playhead) > 0.15) {
      seekingExternally.current = true;
      v.currentTime = playhead;
    }
  }, [playhead]);

  // store.playing → player
  useEffect(() => {
    const v = videoRef.current;
    if (!v) return;
    if (playing && v.paused) v.play().catch(() => setPlaying(false));
    if (!playing && !v.paused) v.pause();
  }, [playing, setPlaying]);

  function onTimeUpdate() {
    const v = videoRef.current;
    if (!v) return;
    lastTimeRef.current = v.currentTime;
    if (seekingExternally.current) { seekingExternally.current = false; return; }
    setPlayhead(v.currentTime);
  }

  // ── Manual reframe focus dot for the selected clip ────────────────────────
  const selItem = edl && selectedItemId ? itemById(edl, selectedItemId) : undefined;
  const showFocus = !!selItem && selItem.kind === "video";
  const focus = selItem?.reframe ?? { focus_x: 0.5, focus_y: 0.5 };

  // ── Draggable text overlay box for the selected overlay ───────────────────
  const selOverlay = edl?.overlays?.find((o) => o.id === selectedOverlayId);
  function onOverlayDrag(e: React.PointerEvent<HTMLDivElement>) {
    if (!selOverlay) return;
    e.stopPropagation();
    const frame = e.currentTarget.parentElement?.getBoundingClientRect();
    if (!frame) return;
    const move = (ev: PointerEvent) => {
      const x = Math.max(0, Math.min(1, (ev.clientX - frame.left) / frame.width));
      const y = Math.max(0, Math.min(1, (ev.clientY - frame.top) / frame.height));
      commit((c) => updateOverlay(c, selOverlay.id, { x, y }));
    };
    const up = () => window.removeEventListener("pointermove", move);
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", up, { once: true });
  }

  function onFocusDrag(e: React.PointerEvent<HTMLDivElement>) {
    if (!selItem) return;
    e.stopPropagation();
    const frame = e.currentTarget.getBoundingClientRect();
    const move = (ev: PointerEvent) => {
      const fx = Math.max(0, Math.min(1, (ev.clientX - frame.left) / frame.width));
      const fy = Math.max(0, Math.min(1, (ev.clientY - frame.top) / frame.height));
      commit((c) => setItemReframe(c, selItem.id, { focus_x: fx, focus_y: fy }));
    };
    const up = () => window.removeEventListener("pointermove", move);
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", up, { once: true });
  }

  return (
    <div style={{ display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center", height: "100%", padding: 16, gap: 10 }}>
      <div style={{ position: "relative", width: 220, height: 391, background: "#1a1a1a", borderRadius: 24, border: "3px solid var(--border-strong)", overflow: "hidden", boxShadow: "0 16px 48px rgba(0,0,0,0.5)" }}>
        <div style={{ position: "absolute", top: 0, left: "50%", transform: "translateX(-50%)", width: 64, height: 16, background: "#1a1a1a", borderBottomLeftRadius: 8, borderBottomRightRadius: 8, zIndex: 3 }} />

        {src ? (
          <>
            <video
              ref={videoRef}
              src={src}
              style={{ width: "100%", height: "100%", objectFit: "cover" }}
              onTimeUpdate={onTimeUpdate}
              onLoadedMetadata={onLoadedMetadata}
              onPlay={() => setPlaying(true)}
              onPause={() => setPlaying(false)}
              playsInline
            />
            {showFocus && (
              <div onPointerDown={onFocusDrag} style={{ position: "absolute", inset: 0, cursor: "crosshair", zIndex: 2 }}>
                <div style={{ position: "absolute", left: `${focus.focus_x * 100}%`, top: `${focus.focus_y * 100}%`, transform: "translate(-50%,-50%)", width: 18, height: 18, borderRadius: "50%", border: "2px solid var(--accent-blue)", background: "rgba(77,124,254,0.25)", boxShadow: "0 0 0 1px rgba(0,0,0,0.4)" }} />
              </div>
            )}
            {selOverlay && (
              <div
                onPointerDown={onOverlayDrag}
                style={{ position: "absolute", left: `${selOverlay.x * 100}%`, top: `${selOverlay.y * 100}%`,
                  transform: "translate(-50%,-50%)", zIndex: 3, cursor: "move", maxWidth: "94%",
                  padding: selOverlay.bg ? "2px 6px" : 0, borderRadius: 3,
                  background: selOverlay.bg ? "rgba(0,0,0,0.5)" : "transparent",
                  outline: "1px dashed rgba(255,255,255,0.7)", outlineOffset: 2,
                  color: selOverlay.color, fontWeight: 800, lineHeight: 1.1, textAlign: "center",
                  // Scale the 1080-referenced size down to the 220px-wide preview frame.
                  fontSize: Math.max(8, selOverlay.size * (220 / 1080)),
                  whiteSpace: "pre-wrap", textShadow: selOverlay.bg ? "none" : "0 1px 3px rgba(0,0,0,0.8)" }}>
                {selOverlay.text || "Text"}
              </div>
            )}
          </>
        ) : (
          <div style={{ width: "100%", height: "100%", background: "var(--bg-base)", display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center", gap: 8 }}>
            <div style={{ fontSize: 28 }}>📹</div>
            <span style={{ fontSize: 11, color: "var(--text-muted)", textAlign: "center", padding: "0 16px" }}>Preview renders after analysis</span>
          </div>
        )}

        {proxyRendering && (
          <div style={{ position: "absolute", top: 20, right: 8, fontSize: 8, color: "#fff", background: "rgba(0,0,0,0.6)", padding: "2px 6px", borderRadius: 4, zIndex: 4 }}>
            updating preview…
          </div>
        )}
      </div>

      {src && (
        <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
          <button
            onClick={() => setPlaying(!playing)}
            style={{ background: "var(--elevated)", border: "1px solid var(--border-subtle)", borderRadius: 6, padding: "6px 16px", fontSize: 12, color: "var(--text-body)", cursor: "pointer" }}
          >
            {playing ? "⏸" : "▶"}
          </button>
          <span style={{ fontSize: 10, color: "var(--text-muted)", fontFamily: "var(--font-ibm-mono, monospace)" }}>
            {playhead.toFixed(1)}s
          </span>
        </div>
      )}
      {showFocus && (
        <div style={{ fontSize: 9, color: "var(--text-muted)", textAlign: "center", maxWidth: 200 }}>
          Drag the dot to set the reframe focus for this clip
        </div>
      )}
    </div>
  );
}
