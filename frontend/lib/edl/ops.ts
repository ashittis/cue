/**
 * Pure EDL transforms for the Pipeline B editor.
 *
 * Every structural edit the timeline makes goes through one of these. They are
 * pure: take an EDL, return a NEW EDL, never mutate. Two rules are enforced here
 * (and ONLY here, so components can't desync the model):
 *
 *   - Link-group integrity: moving/trimming a `linked` item applies to every item
 *     sharing its link_group_id (the video + its audio sibling move together),
 *     unless the pair has been unlinked (the J/L-cut case).
 *   - Snapping: `snapTime` returns the nearest clip edge / marker / origin within a
 *     time tolerance, so the component snaps in time-space (zoom-independent).
 *
 * Render note: assembly_edl concatenates enabled v1 items in timeline_start order,
 * so reordering by position reorders the render; a gap left by a lift-delete is an
 * editing affordance (the render closes it). Slip/roll/slide are intentionally not
 * here yet (v2).
 */
import type { EDL, EDLItem, EDLMarker, EDLReframe, EDLTextOverlay, EDLTransition, SuggestionStatus } from "@/types/project";

export const MIN_LEN = 0.1;

let _uidCounter = 0;
function uid(prefix: string): string {
  _uidCounter += 1;
  return `${prefix}-${Date.now().toString(36)}${_uidCounter.toString(36)}`;
}

function clone(edl: EDL): EDL {
  // structuredClone is available in all target browsers; JSON fallback for safety.
  return typeof structuredClone === "function"
    ? structuredClone(edl)
    : (JSON.parse(JSON.stringify(edl)) as EDL);
}

export function itemById(edl: EDL, id: string): EDLItem | undefined {
  return edl.items.find((i) => i.id === id);
}

/** Items that move/trim together with `item` (itself + linked siblings). */
export function linkGroup(items: EDLItem[], item: EDLItem): EDLItem[] {
  if (item.link_state !== "linked" || !item.link_group_id) return [item];
  return items.filter(
    (i) => i.id === item.id || (i.link_state === "linked" && i.link_group_id === item.link_group_id),
  );
}

function len(it: EDLItem): number {
  return (it.out_point - it.in_point) / (it.speed || 1);
}

function sourceDuration(edl: EDL, item: EDLItem): number | null {
  const s = edl.sources.find((x) => x.id === item.source_id);
  return s?.duration ?? null;
}

/** Nearest snap target (clip edges, markers, 0) to `t` within `tol` seconds. */
export function snapTime(edl: EDL, t: number, tol: number, excludeId?: string): number {
  const targets: number[] = [0];
  for (const it of edl.items) {
    if (it.id === excludeId) continue;
    targets.push(it.timeline_start, it.timeline_end);
  }
  for (const m of edl.markers) targets.push(m.time);
  let best = t;
  let bestD = tol;
  for (const target of targets) {
    const d = Math.abs(target - t);
    if (d < bestD) {
      bestD = d;
      best = target;
    }
  }
  return best;
}

/** Move an item (and linked siblings) so the item's start lands on `newStart`. */
export function moveItem(edl: EDL, itemId: string, newStart: number): EDL {
  const next = clone(edl);
  const item = itemById(next, itemId);
  if (!item) return edl;
  const group = linkGroup(next.items, item);
  let delta = newStart - item.timeline_start;
  // Clamp so no item in the group crosses 0.
  const minStart = Math.min(...group.map((g) => g.timeline_start));
  if (minStart + delta < 0) delta = -minStart;
  for (const g of group) {
    g.timeline_start = round(g.timeline_start + delta);
    g.timeline_end = round(g.timeline_end + delta);
  }
  return recomputeDuration(next);
}

/**
 * Trim an item edge. `edge`="start" keeps the source content in place (moves the
 * in-point with the timeline edge); "end" extends/contracts the out-point. Linked
 * siblings trim together. If `ripple`, later same-track items shift by the delta.
 */
export function trimItem(
  edl: EDL,
  itemId: string,
  edge: "start" | "end",
  newEdgeT: number,
  ripple = false,
): EDL {
  const next = clone(edl);
  const item = itemById(next, itemId);
  if (!item) return edl;
  const group = linkGroup(next.items, item);

  let delta = 0;
  if (edge === "start") {
    const maxStart = item.timeline_end - MIN_LEN;
    let ns = Math.min(newEdgeT, maxStart);
    // in_point can't go below 0
    const inDelta = ns - item.timeline_start; // +ve = trimming in
    if (item.in_point + inDelta < 0) ns = item.timeline_start - item.in_point;
    delta = ns - item.timeline_start;
    for (const g of group) {
      g.timeline_start = round(g.timeline_start + delta);
      g.in_point = round(g.in_point + delta * (g.speed || 1));
    }
  } else {
    const minEnd = item.timeline_start + MIN_LEN;
    let ne = Math.max(newEdgeT, minEnd);
    const srcDur = sourceDuration(next, item);
    if (srcDur != null) {
      const maxEnd = item.timeline_start + (srcDur - item.in_point) / (item.speed || 1);
      ne = Math.min(ne, maxEnd);
    }
    delta = ne - item.timeline_end;
    for (const g of group) {
      g.timeline_end = round(g.timeline_end + delta);
      g.out_point = round(g.out_point + delta * (g.speed || 1));
    }
  }

  if (ripple && delta !== 0) {
    const shiftFrom = edge === "end" ? item.timeline_end : item.timeline_start;
    rippleAfter(next, group, shiftFrom, edge === "start" ? -delta : delta);
  }
  return recomputeDuration(next);
}

/** Shift items that start at/after `fromT` on the same tracks as `group` by `by`. */
function rippleAfter(edl: EDL, group: EDLItem[], fromT: number, by: number): void {
  const groupIds = new Set(group.map((g) => g.id));
  const tracks = new Set(group.map((g) => g.track_id));
  for (const it of edl.items) {
    if (groupIds.has(it.id)) continue;
    if (!tracks.has(it.track_id)) continue;
    if (it.timeline_start >= fromT - 1e-6) {
      it.timeline_start = round(it.timeline_start + by);
      it.timeline_end = round(it.timeline_end + by);
    }
  }
}

/** Razor at timeline time `t`: split the item (and linked sibling) into two. */
export function splitItem(edl: EDL, itemId: string, t: number): EDL {
  const next = clone(edl);
  const item = itemById(next, itemId);
  if (!item) return edl;
  if (t <= item.timeline_start + MIN_LEN || t >= item.timeline_end - MIN_LEN) return edl;

  const group = linkGroup(next.items, item);
  // Fresh link groups so each half's video+audio stay linked to each other only.
  const leftLg = item.link_group_id ? uid("lg") : null;
  const rightLg = item.link_group_id ? uid("lg") : null;

  for (const g of group) {
    const cutOffset = (t - g.timeline_start) * (g.speed || 1); // into the source
    const right: EDLItem = {
      ...g,
      id: uid("itm"),
      in_point: round(g.in_point + cutOffset),
      timeline_start: round(t),
      link_group_id: rightLg,
      origin: g.origin === "auto" ? "user" : g.origin,
    };
    // left half = mutate g in place
    g.out_point = round(g.in_point + cutOffset);
    g.timeline_end = round(t);
    g.link_group_id = leftLg;
    if (g.origin === "auto") g.origin = "user";
    next.items.push(right);
  }
  return next;
}

/** Lift: remove the item (and linked siblings), leaving a gap. */
export function liftDelete(edl: EDL, itemId: string): EDL {
  const next = clone(edl);
  const item = itemById(next, itemId);
  if (!item) return edl;
  const ids = new Set(linkGroup(next.items, item).map((g) => g.id));
  next.items = next.items.filter((i) => !ids.has(i.id));
  next.transitions = next.transitions.filter((tr) => !ids.has(tr.from_item) && !ids.has(tr.to_item));
  return recomputeDuration(next);
}

/** Ripple delete: remove the item (and siblings) and close the gap on its tracks. */
export function rippleDelete(edl: EDL, itemId: string): EDL {
  const next = clone(edl);
  const item = itemById(next, itemId);
  if (!item) return edl;
  const group = linkGroup(next.items, item);
  const gap = len(item);
  const from = item.timeline_end;
  rippleAfter(next, group, from, -gap);
  const ids = new Set(group.map((g) => g.id));
  next.items = next.items.filter((i) => !ids.has(i.id));
  next.transitions = next.transitions.filter((tr) => !ids.has(tr.from_item) && !ids.has(tr.to_item));
  return recomputeDuration(next);
}

/** Toggle link state for an item's whole group (linked ⇄ unlinked). */
export function linkToggle(edl: EDL, itemId: string): EDL {
  const next = clone(edl);
  const item = itemById(next, itemId);
  if (!item || !item.link_group_id) return edl;
  const target = item.link_state === "linked" ? "unlinked" : "linked";
  for (const i of next.items) {
    if (i.link_group_id === item.link_group_id) i.link_state = target;
  }
  return next;
}

export function setTransition(edl: EDL, transitionId: string, patch: Partial<EDLTransition>): EDL {
  const next = clone(edl);
  const tr = next.transitions.find((t) => t.id === transitionId);
  if (!tr) return edl;
  Object.assign(tr, patch, { editable: true });
  return next;
}

export function setItemReframe(edl: EDL, itemId: string, focus: EDLReframe): EDL {
  const next = clone(edl);
  const item = itemById(next, itemId);
  if (!item) return edl;
  item.reframe = { focus_x: clamp01(focus.focus_x), focus_y: clamp01(focus.focus_y) };
  return next;
}

/**
 * Set playback speed for an item (and linked siblings). Recomputes timeline_end
 * from the new playback length so the clip occupies the right span. Render applies
 * setpts (video) + atempo (audio). Clamped to a sane 0.25–4×.
 */
export function setItemSpeed(edl: EDL, itemId: string, speed: number): EDL {
  const next = clone(edl);
  const item = itemById(next, itemId);
  if (!item) return edl;
  const s = Math.max(0.25, Math.min(4, speed));
  const group = linkGroup(next.items, item);
  for (const g of group) {
    g.speed = s;
    const playLen = (g.out_point - g.in_point) / s;
    g.timeline_end = round(g.timeline_start + playLen);
  }
  return recomputeDuration(next);
}

/** Set audio gain multiplier (1 = unity). Applies to the item's link group. */
export function setItemVolume(edl: EDL, itemId: string, volume: number): EDL {
  const next = clone(edl);
  const item = itemById(next, itemId);
  if (!item) return edl;
  const v = Math.max(0, Math.min(4, volume));
  for (const g of linkGroup(next.items, item)) g.volume = round(v);
  return next;
}

/** Set audio fade in/out (seconds). Pass null to leave a side unchanged. */
export function setItemFade(edl: EDL, itemId: string, fadeIn: number | null, fadeOut: number | null): EDL {
  const next = clone(edl);
  const item = itemById(next, itemId);
  if (!item) return edl;
  for (const g of linkGroup(next.items, item)) {
    if (fadeIn != null) g.fade_in = Math.max(0, round(fadeIn));
    if (fadeOut != null) g.fade_out = Math.max(0, round(fadeOut));
  }
  return next;
}

/** Merge a colour-grade patch onto an item (video items only in practice). */
export function setItemColor(edl: EDL, itemId: string, patch: Partial<NonNullable<EDLItem["color"]>>): EDL {
  const next = clone(edl);
  const item = itemById(next, itemId);
  if (!item) return edl;
  item.color = { ...(item.color ?? {}), ...patch };
  return next;
}

/** Set or clear a Ken Burns punch-in on an item. Pass null to remove it. */
export function setItemKenBurns(edl: EDL, itemId: string, kb: EDLItem["ken_burns"]): EDL {
  const next = clone(edl);
  const item = itemById(next, itemId);
  if (!item) return edl;
  item.ken_burns = kb;
  return next;
}

export function editCaption(edl: EDL, captionId: string, text: string): EDL {
  const next = clone(edl);
  const cap = next.captions.find((c) => c.id === captionId);
  if (!cap) return edl;
  cap.text = text;
  cap.edited = true;
  return next;
}

export function addMarker(edl: EDL, t: number, label = ""): EDL {
  const next = clone(edl);
  const m: EDLMarker = { id: uid("mk"), time: round(t), label, color: "amber", kind: "user" };
  next.markers.push(m);
  next.markers.sort((a, b) => a.time - b.time);
  return next;
}

// ── Text overlays (Phase 4) ───────────────────────────────────────────────────

/** Add a text overlay centred on screen, spanning ~2.5s from time `t`. */
export function addOverlay(edl: EDL, t: number, text = "Text"): EDL {
  const next = clone(edl);
  if (!next.overlays) next.overlays = [];
  const ov: EDLTextOverlay = {
    id: uid("ov"), text,
    timeline_start: round(t), timeline_end: round(t + 2.5),
    x: 0.5, y: 0.5, size: 64, color: "#ffffff", bg: false,
  };
  next.overlays.push(ov);
  return next;
}

export function updateOverlay(edl: EDL, id: string, patch: Partial<EDLTextOverlay>): EDL {
  const next = clone(edl);
  const ov = (next.overlays ?? []).find((o) => o.id === id);
  if (!ov) return edl;
  Object.assign(ov, patch);
  return next;
}

export function removeOverlay(edl: EDL, id: string): EDL {
  const next = clone(edl);
  next.overlays = (next.overlays ?? []).filter((o) => o.id !== id);
  return next;
}

export function setTrackFlag(edl: EDL, trackId: string, flag: "muted" | "solo" | "locked"): EDL {
  const next = clone(edl);
  const tr = next.tracks.find((t) => t.id === trackId);
  if (!tr) return edl;
  tr[flag] = !tr[flag];
  return next;
}

// ── Suggestions (opt-in AI enhancements) ──────────────────────────────────────

/** Approve a suggestion: materialize a non-destructive v2 video layer from the
 *  generated/retrieved `url` at the suggestion's window (the L-cut overlay model).
 *  Nothing is auto-placed until this runs. */
export function approveSuggestion(edl: EDL, sugId: string, url: string): EDL {
  const next = clone(edl);
  const sug = next.suggestions.find((s) => s.id === sugId);
  if (!sug || !url) return edl;
  let src = next.sources.find((s) => s.url === url || s.path === url);
  if (!src) {
    src = {
      id: uid("src"), kind: sug.source === "retrieve" ? "asset" : "generated",
      url, path: null, duration: null, has_audio: false,
    };
    next.sources.push(src);
  }
  const itemId = uid("itm");
  const start = sug.timeline_start;
  const length = Math.max(MIN_LEN, sug.timeline_end - sug.timeline_start);
  next.items.push({
    id: itemId, track_id: "trk-v2", source_id: src.id, kind: "video",
    in_point: 0, out_point: round(length), timeline_start: round(start), timeline_end: round(start + length),
    speed: 1, link_group_id: null, link_state: "unlinked", enabled: true,
    label: "insert", reframe: null, origin: "insert",
    insert_meta: { concept: sug.concept, ken_burns: true, safe_zone: "9:16", source: sug.source },
  });
  sug.status = "approved";
  sug.approved_item_id = itemId;
  return recomputeDuration(next);
}

/** Reject a suggestion: hide the marker and remove its layer if it was approved. */
export function rejectSuggestion(edl: EDL, sugId: string): EDL {
  const next = clone(edl);
  const sug = next.suggestions.find((s) => s.id === sugId);
  if (!sug) return edl;
  if (sug.approved_item_id) {
    next.items = next.items.filter((i) => i.id !== sug.approved_item_id);
    sug.approved_item_id = null;
  }
  sug.status = "rejected";
  return recomputeDuration(next);
}

export function setSuggestionStatus(edl: EDL, sugId: string, status: SuggestionStatus): EDL {
  const next = clone(edl);
  const sug = next.suggestions.find((s) => s.id === sugId);
  if (!sug) return edl;
  sug.status = status;
  return next;
}

// ── Bulk ripple-cut of timeline ranges (Phases 5 & 6: silence / filler removal) ─

/** Merge overlapping/adjacent ranges and sort them. */
function mergeRanges(ranges: [number, number][]): [number, number][] {
  const sorted = ranges
    .map(([a, b]) => [Math.min(a, b), Math.max(a, b)] as [number, number])
    .filter(([a, b]) => b - a > 1e-3)
    .sort((p, q) => p[0] - q[0]);
  const out: [number, number][] = [];
  for (const r of sorted) {
    const last = out[out.length - 1];
    if (last && r[0] <= last[1] + 1e-3) last[1] = Math.max(last[1], r[1]);
    else out.push([...r]);
  }
  return out;
}

/** Map a timeline time to its position after the ranges are removed (collapsed). */
function remapTime(t: number, ranges: [number, number][]): number {
  let removed = 0;
  for (const [s, e] of ranges) {
    if (t <= s) break;
    if (t >= e) removed += e - s;
    else { removed += t - s; break; }
  }
  return round(t - removed);
}

/** Sub-intervals of [ts,te] that survive after removing `ranges`. */
function keptPieces(ts: number, te: number, ranges: [number, number][]): [number, number][] {
  const pieces: [number, number][] = [];
  let cur = ts;
  for (const [s, e] of ranges) {
    if (e <= ts || s >= te) continue;
    const rs = Math.max(s, ts);
    if (rs > cur) pieces.push([cur, rs]);
    cur = Math.max(cur, Math.min(e, te));
  }
  if (cur < te - 1e-6) pieces.push([cur, te]);
  return pieces;
}

/**
 * Remove a set of timeline ranges and close the gaps — the engine behind
 * "Remove silences" / "Remove fillers". Every item overlapping a range is clipped
 * (and split if a range bisects it), its source in/out points are adjusted, and all
 * surviving content (items, captions, overlays, markers) is shifted left so there's
 * no gap. Linked A/V pairs split at the same boundaries and keep matching link
 * groups, so dialogue and picture stay in sync.
 */
export function deleteTimeRanges(edl: EDL, rangesIn: [number, number][]): EDL {
  const ranges = mergeRanges(rangesIn);
  if (!ranges.length) return edl;
  const next = clone(edl);

  const newItems: EDLItem[] = [];
  for (const it of next.items) {
    const pieces = keptPieces(it.timeline_start, it.timeline_end, ranges);
    const speed = it.speed || 1;
    if (pieces.length === 1 && pieces[0][0] <= it.timeline_start + 1e-6 && pieces[0][1] >= it.timeline_end - 1e-6) {
      it.timeline_start = remapTime(it.timeline_start, ranges);
      it.timeline_end = remapTime(it.timeline_end, ranges);
      newItems.push(it);
      continue;
    }
    pieces.forEach(([a, b], i) => {
      newItems.push({
        ...it,
        id: i === 0 ? it.id : uid("itm"),
        in_point: round(it.in_point + (a - it.timeline_start) * speed),
        out_point: round(it.in_point + (b - it.timeline_start) * speed),
        timeline_start: remapTime(a, ranges),
        timeline_end: remapTime(b, ranges),
        // Keep linked pieces in sync: same originating group + piece index → same lg.
        link_group_id: it.link_group_id ? `${it.link_group_id}__${i}` : null,
        origin: it.origin === "auto" ? "user" : it.origin,
      });
    });
  }
  next.items = newItems;

  // Remap captions (drop those fully inside a removed range), shifting word times.
  const fullyInside = (s: number, e: number) =>
    ranges.some(([rs, re]) => s >= rs - 1e-3 && e <= re + 1e-3);
  next.captions = (next.captions ?? [])
    .filter((c) => !fullyInside(c.timeline_start, c.timeline_end))
    .map((c) => ({
      ...c,
      timeline_start: remapTime(c.timeline_start, ranges),
      timeline_end: remapTime(c.timeline_end, ranges),
      words: c.words.map((w) => ({ ...w, start: remapTime(w.start, ranges), end: remapTime(w.end, ranges) })),
    }));

  if (next.overlays) {
    next.overlays = next.overlays.map((o) => ({
      ...o,
      timeline_start: remapTime(o.timeline_start, ranges),
      timeline_end: remapTime(o.timeline_end, ranges),
    }));
  }
  next.markers = next.markers.map((m) => ({ ...m, time: remapTime(m.time, ranges) }));

  // Drop transitions whose endpoints no longer both exist.
  const ids = new Set(newItems.map((i) => i.id));
  next.transitions = next.transitions.filter((tr) => ids.has(tr.from_item) && ids.has(tr.to_item));

  return recomputeDuration(next);
}

function recomputeDuration(edl: EDL): EDL {
  edl.duration = round(Math.max(0, ...edl.items.map((i) => i.timeline_end)));
  return edl;
}

function round(n: number): number {
  return Math.round(n * 1000) / 1000;
}

function clamp01(n: number): number {
  return Math.max(0, Math.min(1, n));
}
