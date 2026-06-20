"use client";
/**
 * Pipeline B editor timeline — the editable, scrubbable multi-track NLE surface.
 *
 * Reads the EDL from the store and renders one lane per track (v2 inserts, v1, a1
 * dialogue, a2 music) plus a caption lane and ruler markers. Drag a clip body to
 * move it, drag an edge to trim, razor-click to split, and unlink/relink an A/V
 * pair to make L/J-cuts. Every structural edit is a single store.commit (one undo
 * step → one autosave → one debounced proxy re-render).
 *
 * Live drags preview locally and commit once on release, so history/autosave/proxy
 * fire once per gesture, not once per pixel.
 */
import { useEffect, useMemo, useRef, useState } from "react";
import { useEdlStore } from "@/store/edl";
import type { EDL, EDLItem } from "@/types/project";
import {
  moveItem, trimItem, splitItem, liftDelete, rippleDelete, linkToggle,
  setTransition, addMarker, setTrackFlag, snapTime, itemById, linkGroup, addOverlay,
} from "@/lib/edl/ops";
import { ClipFilmstrip, ClipWaveform } from "./ClipMedia";

const LABEL_WIDTH = 96;
const RULER_H = 26;
const SUGG_H = 30;
const VIDEO_H = 46;
const AUDIO_H = 38;
const CAPTION_H = 26;
const OVERLAY_H = 26;
const HANDLE = 7;
const SNAP_PX = 8;

const LABEL_COLORS: Record<string, string> = {
  hook: "var(--accent-violet)",
  teach: "var(--accent-blue)",
  cta: "var(--accent-teal)",
  conflict: "var(--accent-amber)",
  reveal: "var(--accent-blue)",
  recap: "var(--accent-blue)",
  filler: "var(--text-muted)",
  transition: "#444",
  clip: "var(--accent-blue)",
  insert: "var(--accent-violet)",
  source: "var(--accent-blue)",
};

const TRANSITION_TYPES = ["hard", "match", "beat", "whip", "crossfade", "dissolve"];
const XFADE_FOR: Record<string, string> = {
  hard: "fade", match: "fade", beat: "fade", whip: "slideleft", crossfade: "fade", dissolve: "dissolve",
};
const DUR_FOR: Record<string, number> = {
  hard: 0.05, match: 0.05, beat: 0.06, whip: 0.22, crossfade: 0.4, dissolve: 0.55,
};

function fmt(s: number): string {
  const m = Math.floor(s / 60);
  const sec = Math.floor(s % 60);
  return m > 0 ? `${m}:${sec.toString().padStart(2, "0")}` : `${sec}s`;
}

type DragMode = "playhead" | "move" | "trim-start" | "trim-end" | "region";
interface DragState {
  mode: DragMode;
  itemId?: string;
  downX: number; // pointer X at press
  curX: number; // pointer X now (drives the live preview, kept in state not a ref)
  origStart: number;
  origEnd: number;
}

export function Timeline() {
  const {
    edl, videoId, zoom, setZoom, tool, snap, playhead, setPlayhead,
    selectedItemId, selectItem, selectedTransitionId, selectTransition, commit,
    selectedSuggestionId, selectSuggestion, selStart, selEnd, setSelection, generatingSuggestionId,
    selectedOverlayId, selectOverlay,
  } = useEdlStore();

  const containerRef = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(900);
  const dragRef = useRef<DragState | null>(null);
  const [drag, setDrag] = useState<DragState | null>(null);

  useEffect(() => {
    if (!containerRef.current) return;
    const ro = new ResizeObserver((e) => setWidth(e[0].contentRect.width));
    ro.observe(containerRef.current);
    return () => ro.disconnect();
  }, []);

  // ctrl/cmd+scroll to zoom (non-passive)
  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;
    const onWheel = (e: WheelEvent) => {
      if (!e.ctrlKey && !e.metaKey) return;
      e.preventDefault();
      setZoom(zoom + (e.deltaY < 0 ? 0.25 : -0.25));
    };
    el.addEventListener("wheel", onWheel, { passive: false });
    return () => el.removeEventListener("wheel", onWheel);
  }, [zoom, setZoom]);

  const dur = Math.max(edl?.duration ?? 1, 1);
  const trackWidth = Math.max((width - LABEL_WIDTH) * zoom, 1);
  const px = (t: number) => (t / dur) * trackWidth;
  const tol = (SNAP_PX / trackWidth) * dur;

  function clientToTime(clientX: number): number {
    const rect = containerRef.current?.getBoundingClientRect();
    if (!rect) return 0;
    const x = clientX - rect.left - LABEL_WIDTH + (containerRef.current?.scrollLeft ?? 0);
    return Math.max(0, Math.min(dur, (x / trackWidth) * dur));
  }

  // ── Pointer drag lifecycle (move / trim / playhead) ───────────────────────
  // dragRef is the source of truth for the window handlers (which run outside
  // render); `drag` mirrors it into state so the live preview re-renders without
  // ever reading a ref during render.
  function beginDrag(mode: DragMode, e: React.PointerEvent, item?: EDLItem) {
    e.stopPropagation();
    const st: DragState = {
      mode, itemId: item?.id, downX: e.clientX, curX: e.clientX,
      origStart: item?.timeline_start ?? 0, origEnd: item?.timeline_end ?? 0,
    };
    dragRef.current = st;
    setDrag(st);
    window.addEventListener("pointermove", onMove);
    window.addEventListener("pointerup", onUp, { once: true });
  }

  function onMove(e: PointerEvent) {
    const st = dragRef.current;
    if (!st) return;
    if (st.mode === "playhead") {
      setPlayhead(clientToTime(e.clientX));
      return;
    }
    if (st.mode === "region") {
      const a = clientToTime(st.downX), b = clientToTime(e.clientX);
      setSelection(Math.min(a, b), Math.max(a, b));
      return;
    }
    const upd = { ...st, curX: e.clientX };
    dragRef.current = upd;
    setDrag(upd);
  }

  function onUp(e: PointerEvent) {
    const st = dragRef.current;
    window.removeEventListener("pointermove", onMove);
    dragRef.current = null;
    setDrag(null);
    if (!st) return;
    if (st.mode === "region") {
      const a = clientToTime(st.downX), b = clientToTime(e.clientX);
      if (Math.abs(b - a) < 0.2) setSelection(null, null);
      else setSelection(Math.min(a, b), Math.max(a, b));
      return;
    }
    if (!st.itemId || st.mode === "playhead" || !edl) return;

    const dt = ((e.clientX - st.downX) / trackWidth) * dur;
    if (st.mode === "move") {
      let target = st.origStart + dt;
      if (snap) target = snapTime(edl, target, tol, st.itemId);
      if (Math.abs(target - st.origStart) > 1e-3) commit((cur) => moveItem(cur, st.itemId!, target));
    } else if (st.mode === "trim-start") {
      let target = st.origStart + dt;
      if (snap) target = snapTime(edl, target, tol, st.itemId);
      commit((cur) => trimItem(cur, st.itemId!, "start", target));
    } else if (st.mode === "trim-end") {
      let target = st.origEnd + dt;
      if (snap) target = snapTime(edl, target, tol, st.itemId);
      commit((cur) => trimItem(cur, st.itemId!, "end", target));
    }
  }

  // Live preview offset for the item currently being dragged (+ its link group).
  // Reads only `drag` STATE — never a ref — so it is render-safe.
  function previewFor(item: EDLItem): { start: number; end: number } {
    const st = drag;
    if (!st || !st.itemId || !edl) return { start: item.timeline_start, end: item.timeline_end };
    const delta = ((st.curX - st.downX) / trackWidth) * dur;
    const dragged = itemById(edl, st.itemId);
    const group = dragged ? linkGroup(edl.items, dragged) : [];
    if (!group.some((g) => g.id === item.id)) return { start: item.timeline_start, end: item.timeline_end };
    if (st.mode === "move") return { start: item.timeline_start + delta, end: item.timeline_end + delta };
    if (st.mode === "trim-start") return { start: item.timeline_start + delta, end: item.timeline_end };
    if (st.mode === "trim-end") return { start: item.timeline_start, end: item.timeline_end + delta };
    return { start: item.timeline_start, end: item.timeline_end };
  }

  // Razor / seek on lane click
  function onLaneClick(e: React.MouseEvent, item?: EDLItem) {
    const t = clientToTime(e.clientX);
    if (tool === "razor" && item) {
      e.stopPropagation();
      commit((cur) => splitItem(cur, item.id, t));
      return;
    }
    if (item) { selectItem(item.id); return; }
    setPlayhead(t);
  }

  // Keyboard: delete = ripple delete, b/v tool, cmd+z undo
  const { undo, redo } = useEdlStore();
  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      const tag = (e.target as HTMLElement)?.tagName;
      if (tag === "INPUT" || tag === "TEXTAREA") return;
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "z") {
        e.preventDefault();
        if (e.shiftKey) redo(); else undo();
      } else if ((e.key === "Delete" || e.key === "Backspace") && selectedItemId) {
        e.preventDefault();
        commit((cur) => rippleDelete(cur, selectedItemId));
        selectItem(null);
      } else if (e.key.toLowerCase() === "b" || e.key.toLowerCase() === "c") {
        useEdlStore.getState().setTool("razor");
      } else if (e.key.toLowerCase() === "v") {
        useEdlStore.getState().setTool("select");
      }
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [selectedItemId, commit, undo, redo, selectItem]);

  const videoTracks = useMemo(() => (edl?.tracks ?? []).filter((t) => t.type === "video").sort((a, b) => b.index - a.index), [edl]);
  const audioTracks = useMemo(() => (edl?.tracks ?? []).filter((t) => t.type === "audio").sort((a, b) => a.index - b.index), [edl]);

  if (!edl) {
    return <div style={{ padding: 16, fontSize: 12, color: "var(--text-muted)" }}>Loading timeline…</div>;
  }

  const contentWidth = LABEL_WIDTH + trackWidth;

  // ruler ticks
  const step = dur <= 30 ? 5 : dur <= 90 ? 10 : 30;
  const ticks: number[] = [];
  for (let t = 0; t <= dur; t += step) ticks.push(t);

  const suggY = RULER_H;
  let laneTop = RULER_H + SUGG_H;
  const laneY: Record<string, number> = {};
  for (const t of videoTracks) { laneY[t.id] = laneTop; laneTop += VIDEO_H; }
  for (const t of audioTracks) { laneY[t.id] = laneTop; laneTop += AUDIO_H; }
  const captionY = laneTop; laneTop += CAPTION_H;
  const overlayY = laneTop; laneTop += OVERLAY_H;
  const totalH = laneTop + 2;
  const overlays = edl.overlays ?? [];

  const selItem = selectedItemId ? itemById(edl, selectedItemId) : undefined;
  // Markers the user can still act on (approved → shown as v2 layers; rejected → hidden).
  const visibleSuggestions = edl.suggestions.filter((s) => s.status === "proposed" || s.status === "ready");
  const hasSelection = selStart != null && selEnd != null;

  return (
    <div style={{ background: "var(--surface)", borderTop: "1px solid var(--border-subtle)" }}>
      {/* Action bar for the selected item */}
      {selItem && <SelItemBar item={selItem} commit={commit} clearSel={() => selectItem(null)} playhead={playhead} />}

      <div
        ref={containerRef}
        style={{
          position: "relative",
          overflowX: zoom > 1 ? "auto" : "hidden",
          overflowY: "hidden",
          userSelect: "none",
          cursor: tool === "razor" ? "crosshair" : "default",
        }}
        onClick={(e) => onLaneClick(e)}
      >
        <div style={{ position: "relative", width: contentWidth, height: totalH }}>
          {/* Ruler */}
          <div style={{ position: "absolute", top: 0, left: 0, width: contentWidth, height: RULER_H, background: "var(--elevated)", borderBottom: "1px solid var(--border-subtle)" }} />
          {ticks.map((t) => (
            <div key={t} style={{ position: "absolute", top: 0, left: LABEL_WIDTH + px(t), height: RULER_H }}>
              <div style={{ position: "absolute", top: RULER_H - 8, width: 1, height: 8, background: "var(--border-strong)" }} />
              <div style={{ position: "absolute", top: 4, left: 3, fontSize: 9, color: "var(--text-muted)", fontFamily: "var(--font-ibm-mono, monospace)" }}>{fmt(t)}</div>
            </div>
          ))}
          {/* Markers */}
          {edl.markers.map((m) => (
            <div key={m.id} title={m.label || m.kind}
              style={{ position: "absolute", top: 0, left: LABEL_WIDTH + px(m.time), width: 0, height: RULER_H,
                borderLeft: `1px solid ${m.kind === "beat" ? "var(--accent-blue)" : m.kind === "chapter" ? "var(--accent-violet)" : "var(--accent-amber)"}`,
                opacity: m.kind === "beat" ? 0.35 : 0.7 }} />
          ))}
          {/* Region-select strip over the ruler (drag to mark a range for Analyse selection) */}
          <div
            onPointerDown={(e) => beginDrag("region", e)}
            title="Drag to select a range, then Analyse selection"
            style={{ position: "absolute", top: 0, left: LABEL_WIDTH, width: trackWidth, height: RULER_H, cursor: "col-resize", zIndex: 3 }}
          />

          {/* Selection band (for Analyse selection) */}
          {hasSelection && (
            <div style={{ position: "absolute", top: RULER_H, left: LABEL_WIDTH + px(selStart!), width: Math.max(2, px(selEnd! - selStart!)), height: totalH - RULER_H, background: "rgba(77,124,254,0.12)", borderLeft: "1px solid var(--accent-blue)", borderRight: "1px solid var(--accent-blue)", zIndex: 1, pointerEvents: "none" }} />
          )}

          {/* Suggestions lane — opt-in AI markers (click to open the panel) */}
          <div style={{ position: "absolute", top: suggY, left: 0, width: LABEL_WIDTH, height: SUGG_H, background: "var(--elevated)", borderRight: "1px solid var(--border-subtle)", borderBottom: "1px solid var(--border-subtle)", display: "flex", alignItems: "center", padding: "0 6px", zIndex: 2 }}>
            <span style={{ fontSize: 9, fontWeight: 700, color: "var(--accent-violet)" }}>✨ SUGGEST</span>
          </div>
          <div style={{ position: "absolute", top: suggY, left: LABEL_WIDTH, width: trackWidth, height: SUGG_H, background: "var(--bg-base)", borderBottom: "1px solid var(--border-subtle)" }} />
          {visibleSuggestions.map((s) => {
            const left = LABEL_WIDTH + px(s.timeline_start);
            const w = Math.max(16, px(s.timeline_end - s.timeline_start));
            const sel = s.id === selectedSuggestionId;
            const busy = s.id === generatingSuggestionId;
            const color = s.status === "ready" ? "var(--accent-teal)" : "var(--accent-violet)";
            return (
              <div key={s.id}
                onClick={(e) => { e.stopPropagation(); selectSuggestion(s.id); }}
                title={`${s.concept}${s.reason ? " — " + s.reason : ""}`}
                style={{ position: "absolute", top: suggY + 4, left, width: w, height: SUGG_H - 8, borderRadius: 4,
                  background: sel ? color : "transparent", border: `1px ${busy ? "dashed" : "solid"} ${color}`,
                  display: "flex", alignItems: "center", gap: 3, padding: "0 5px", overflow: "hidden",
                  cursor: "pointer", zIndex: 2 }}>
                <span style={{ fontSize: 9, color: sel ? "#fff" : color }}>{busy ? "◌" : "✨"}</span>
                <span style={{ fontSize: 8.5, color: sel ? "#fff" : "var(--text-body)", whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>{s.concept}</span>
              </div>
            );
          })}

          {/* Track lanes */}
          {[...videoTracks, ...audioTracks].map((track) => {
            const y = laneY[track.id];
            const h = track.type === "video" ? VIDEO_H : AUDIO_H;
            const items = edl.items.filter((i) => i.track_id === track.id);
            return (
              <div key={track.id}>
                {/* lane background */}
                <div style={{ position: "absolute", top: y, left: LABEL_WIDTH, width: trackWidth, height: h, background: "var(--bg-base)", borderBottom: "1px solid var(--border-subtle)" }} />
                {/* sticky label */}
                <div style={{ position: "sticky", left: 0, float: "left", zIndex: 3 }} />
                <div style={{ position: "absolute", top: y, left: 0, width: LABEL_WIDTH, height: h, background: "var(--elevated)", borderRight: "1px solid var(--border-subtle)", borderBottom: "1px solid var(--border-subtle)", display: "flex", alignItems: "center", padding: "0 6px", gap: 4, zIndex: 2 }}>
                  <span style={{ fontSize: 9, fontWeight: 700, color: "var(--text-muted)", flex: 1, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{track.label}</span>
                  <TrackBtn active={track.muted} title="Mute" onClick={() => commit((c) => setTrackFlag(c, track.id, "muted"))}>M</TrackBtn>
                  <TrackBtn active={track.locked} title="Lock" onClick={() => commit((c) => setTrackFlag(c, track.id, "locked"))}>L</TrackBtn>
                </div>

                {/* items */}
                {items.map((item) => {
                  const pv = previewFor(item);
                  const left = LABEL_WIDTH + px(pv.start);
                  const w = Math.max(3, px(pv.end - pv.start));
                  const color = LABEL_COLORS[item.label] ?? (track.type === "audio" ? "var(--accent-teal)" : "var(--accent-blue)");
                  const selected = item.id === selectedItemId;
                  const unlinked = item.link_state === "unlinked" && item.link_group_id;
                  const isInsert = item.origin === "insert";
                  return (
                    <div
                      key={item.id}
                      onPointerDown={(e) => { if (tool === "select") beginDrag("move", e, item); }}
                      onClick={(e) => onLaneClick(e, item)}
                      title={`${item.label} · ${fmt(item.timeline_start)}→${fmt(item.timeline_end)}${unlinked ? " · unlinked" : ""}`}
                      style={{
                        position: "absolute", top: y + 3, left, width: w, height: h - 6,
                        background: track.type === "audio" ? "transparent" : color,
                        backgroundImage: track.type === "audio"
                          ? "repeating-linear-gradient(90deg, var(--accent-teal) 0 1px, transparent 1px 3px)"
                          : isInsert ? "repeating-linear-gradient(45deg, rgba(255,255,255,0.12) 0 6px, transparent 6px 12px)" : undefined,
                        borderWidth: 1,
                        borderColor: selected ? "#fff" : color,
                        borderStyle: unlinked ? "dashed" : "solid",
                        borderRadius: 4,
                        opacity: item.enabled ? (selected ? 1 : 0.82) : 0.4,
                        cursor: tool === "razor" ? "crosshair" : "grab",
                        overflow: "hidden",
                        boxShadow: selected ? "0 0 0 1px var(--accent-blue)" : undefined,
                      }}
                    >
                      {/* Visual aid behind the label: filmstrip (video) / waveform (audio) */}
                      {videoId && item.source_id && track.type === "video" && (
                        <ClipFilmstrip videoId={videoId} item={item} height={h - 6} />
                      )}
                      {videoId && item.source_id && track.type === "audio" && (
                        <ClipWaveform videoId={videoId} item={item} width={w} height={h - 6} color="var(--accent-teal)" />
                      )}
                      <span style={{ position: "absolute", top: 2, left: 5, fontSize: 8.5, fontWeight: 700, color: track.type === "audio" ? "var(--accent-teal)" : "#fff", textTransform: "uppercase", pointerEvents: "none", whiteSpace: "nowrap", textShadow: "0 1px 2px rgba(0,0,0,0.7)", zIndex: 1 }}>
                        {isInsert ? "◳ insert" : item.label}
                      </span>
                      {/* trim handles (select tool only) */}
                      {tool === "select" && (
                        <>
                          <div onPointerDown={(e) => beginDrag("trim-start", e, item)}
                            style={{ position: "absolute", left: 0, top: 0, width: HANDLE, height: "100%", cursor: "ew-resize", background: "rgba(0,0,0,0.25)" }} />
                          <div onPointerDown={(e) => beginDrag("trim-end", e, item)}
                            style={{ position: "absolute", right: 0, top: 0, width: HANDLE, height: "100%", cursor: "ew-resize", background: "rgba(0,0,0,0.25)" }} />
                        </>
                      )}
                    </div>
                  );
                })}

                {/* transition chips on this track */}
                {edl.transitions.filter((tr) => tr.track_id === track.id).map((tr) => {
                  const to = itemById(edl, tr.to_item);
                  if (!to) return null;
                  const cx = LABEL_WIDTH + px(to.timeline_start);
                  return (
                    <div key={tr.id}
                      onClick={(e) => { e.stopPropagation(); selectTransition(tr.id); }}
                      title={`transition: ${tr.type}`}
                      style={{ position: "absolute", top: y + 3, left: cx - 7, width: 14, height: h - 6, borderRadius: 3,
                        background: selectedTransitionId === tr.id ? "var(--accent-amber)" : "var(--elevated)",
                        border: "1px solid var(--accent-amber)", display: "flex", alignItems: "center", justifyContent: "center",
                        fontSize: 8, color: "var(--accent-amber)", cursor: "pointer", zIndex: 2 }}>
                      ⇄
                    </div>
                  );
                })}
              </div>
            );
          })}

          {/* Caption lane */}
          <div style={{ position: "absolute", top: captionY, left: 0, width: LABEL_WIDTH, height: CAPTION_H, background: "var(--elevated)", borderRight: "1px solid var(--border-subtle)", display: "flex", alignItems: "center", padding: "0 6px", zIndex: 2 }}>
            <span style={{ fontSize: 9, fontWeight: 700, color: "var(--text-muted)" }}>CAPTIONS</span>
          </div>
          <div style={{ position: "absolute", top: captionY, left: LABEL_WIDTH, width: trackWidth, height: CAPTION_H, background: "var(--bg-base)" }} />
          {edl.captions.map((c) => {
            const left = LABEL_WIDTH + px(c.timeline_start);
            const w = Math.max(8, px(c.timeline_end - c.timeline_start));
            return (
              <div key={c.id} title={c.text}
                style={{ position: "absolute", top: captionY + 3, left, width: w, height: CAPTION_H - 6, borderRadius: 3,
                  background: c.edited ? "rgba(0,212,168,0.18)" : "var(--elevated)", border: "1px solid var(--border-subtle)",
                  fontSize: 8, color: "var(--text-body)", padding: "0 4px", overflow: "hidden", whiteSpace: "nowrap", lineHeight: `${CAPTION_H - 8}px` }}>
                {c.text}
              </div>
            );
          })}

          {/* Overlay (text/title) lane */}
          <div style={{ position: "absolute", top: overlayY, left: 0, width: LABEL_WIDTH, height: OVERLAY_H, background: "var(--elevated)", borderRight: "1px solid var(--border-subtle)", borderTop: "1px solid var(--border-subtle)", display: "flex", alignItems: "center", gap: 4, padding: "0 6px", zIndex: 2 }}>
            <span style={{ fontSize: 9, fontWeight: 700, color: "var(--text-muted)", flex: 1 }}>TEXT</span>
            <button title="Add text at playhead"
              onClick={(e) => { e.stopPropagation(); commit((c) => addOverlay(c, playhead)); }}
              style={{ width: 16, height: 16, fontSize: 11, lineHeight: 1, borderRadius: 3, cursor: "pointer", border: "1px solid var(--border-subtle)", background: "transparent", color: "var(--text-body)" }}>+</button>
          </div>
          <div style={{ position: "absolute", top: overlayY, left: LABEL_WIDTH, width: trackWidth, height: OVERLAY_H, background: "var(--bg-base)", borderTop: "1px solid var(--border-subtle)" }} />
          {overlays.map((o) => {
            const left = LABEL_WIDTH + px(o.timeline_start);
            const w = Math.max(14, px(o.timeline_end - o.timeline_start));
            const sel = o.id === selectedOverlayId;
            return (
              <div key={o.id}
                onClick={(e) => { e.stopPropagation(); selectOverlay(o.id); }}
                title={o.text}
                style={{ position: "absolute", top: overlayY + 3, left, width: w, height: OVERLAY_H - 6, borderRadius: 3,
                  background: sel ? "var(--accent-amber)" : "var(--elevated)", border: "1px solid var(--accent-amber)",
                  display: "flex", alignItems: "center", gap: 3, padding: "0 5px", overflow: "hidden", cursor: "pointer", zIndex: 2 }}>
                <span style={{ fontSize: 9, color: sel ? "#0A0A0F" : "var(--accent-amber)" }}>T</span>
                <span style={{ fontSize: 8.5, color: sel ? "#0A0A0F" : "var(--text-body)", whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>{o.text}</span>
              </div>
            );
          })}

          {/* Playhead */}
          <div style={{ position: "absolute", top: 0, left: LABEL_WIDTH + px(playhead), width: 1.5, height: totalH, background: "var(--accent-blue)", zIndex: 4, pointerEvents: "none" }} />
          <div onPointerDown={(e) => beginDrag("playhead", e)}
            style={{ position: "absolute", top: 0, left: LABEL_WIDTH + px(playhead) - 5, width: 10, height: 12, borderRadius: 2, background: "var(--accent-blue)", cursor: "ew-resize", zIndex: 5 }} />
        </div>
      </div>

      {/* Transition editor popover */}
      {selectedTransitionId && (
        <TransitionEditor
          edl={edl}
          transitionId={selectedTransitionId}
          onChange={(patch) => commit((c) => setTransition(c, selectedTransitionId, patch))}
          onClose={() => selectTransition(null)}
        />
      )}
    </div>
  );
}

function TrackBtn({ children, active, title, onClick }: { children: React.ReactNode; active: boolean; title: string; onClick: () => void }) {
  return (
    <button title={title} onClick={(e) => { e.stopPropagation(); onClick(); }}
      style={{ width: 14, height: 14, fontSize: 8, fontWeight: 700, borderRadius: 3, cursor: "pointer",
        border: "1px solid var(--border-subtle)", background: active ? "var(--accent-amber)" : "transparent",
        color: active ? "#0A0A0F" : "var(--text-muted)" }}>
      {children}
    </button>
  );
}

function SelItemBar({ item, commit, clearSel, playhead }: {
  item: EDLItem; commit: (m: (e: EDL) => EDL) => void; clearSel: () => void; playhead: number;
}) {
  const linked = item.link_state === "linked" && !!item.link_group_id;
  const canLink = !!item.link_group_id;
  return (
    <div style={{ display: "flex", alignItems: "center", gap: 8, padding: "6px 12px", borderBottom: "1px solid var(--border-subtle)", background: "var(--elevated)", fontSize: 11 }}>
      <span style={{ fontWeight: 700, color: "var(--text-primary)", textTransform: "uppercase", fontSize: 10 }}>
        {item.origin === "insert" ? "◳ insert" : item.label}
      </span>
      <span style={{ color: "var(--text-muted)", fontFamily: "var(--font-ibm-mono, monospace)", fontSize: 10 }}>
        {item.timeline_start.toFixed(2)}→{item.timeline_end.toFixed(2)}s
      </span>
      <div style={{ flex: 1 }} />
      {canLink && (
        <BarBtn onClick={() => commit((c) => linkToggle(c, item.id))}>
          {linked ? "Unlink A/V" : "Re-link A/V"}
        </BarBtn>
      )}
      <BarBtn onClick={() => commit((c) => splitItem(c, item.id, playhead))}>Split at playhead</BarBtn>
      <BarBtn onClick={() => { commit((c) => liftDelete(c, item.id)); clearSel(); }}>Lift</BarBtn>
      <BarBtn onClick={() => { commit((c) => rippleDelete(c, item.id)); clearSel(); }} danger>Ripple delete</BarBtn>
      <BarBtn onClick={() => commit((c) => addMarker(c, item.timeline_start, item.label))}>+ Marker</BarBtn>
      <BarBtn onClick={clearSel}>✕</BarBtn>
    </div>
  );
}

function BarBtn({ children, onClick, danger }: { children: React.ReactNode; onClick: () => void; danger?: boolean }) {
  return (
    <button onClick={(e) => { e.stopPropagation(); onClick(); }}
      style={{ padding: "3px 8px", fontSize: 10, borderRadius: 4, cursor: "pointer",
        border: `1px solid ${danger ? "var(--destructive)" : "var(--border-subtle)"}`,
        background: "transparent", color: danger ? "var(--destructive)" : "var(--text-body)" }}>
      {children}
    </button>
  );
}

function TransitionEditor({ edl, transitionId, onChange, onClose }: {
  edl: EDL; transitionId: string; onChange: (patch: Partial<EDL["transitions"][number]>) => void; onClose: () => void;
}) {
  const tr = edl.transitions.find((t) => t.id === transitionId);
  if (!tr) return null;
  return (
    <div style={{ display: "flex", alignItems: "center", gap: 10, padding: "8px 12px", borderTop: "1px solid var(--border-subtle)", background: "var(--elevated)" }}>
      <span style={{ fontSize: 10, fontWeight: 700, color: "var(--accent-amber)", textTransform: "uppercase" }}>Transition</span>
      <select
        value={tr.type}
        onChange={(e) => { const t = e.target.value; onChange({ type: t, xfade: XFADE_FOR[t] ?? "fade", duration: DUR_FOR[t] ?? 0.05 }); }}
        style={{ fontSize: 11, padding: "3px 6px", borderRadius: 4, background: "var(--bg-base)", color: "var(--text-body)", border: "1px solid var(--border-subtle)" }}
      >
        {TRANSITION_TYPES.map((t) => <option key={t} value={t}>{t}</option>)}
      </select>
      <label style={{ fontSize: 10, color: "var(--text-muted)" }}>duration</label>
      <input type="range" min={0.05} max={1} step={0.05} value={tr.duration}
        onChange={(e) => onChange({ duration: parseFloat(e.target.value) })} />
      <span style={{ fontSize: 10, color: "var(--accent-blue)", fontFamily: "var(--font-ibm-mono, monospace)" }}>{tr.duration.toFixed(2)}s</span>
      <div style={{ flex: 1 }} />
      <button onClick={onClose} style={{ fontSize: 10, padding: "3px 8px", borderRadius: 4, border: "1px solid var(--border-subtle)", background: "transparent", color: "var(--text-muted)", cursor: "pointer" }}>Done</button>
    </div>
  );
}
