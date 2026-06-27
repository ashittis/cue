"""
EDL builder (Pipeline B v2 editor) — turn the auto-analysis outputs (segments +
render_spec) into an editable EDL: the multi-track timeline the user sees, scrubs,
and adjusts before export.

The EDL is SEEDED here from the auto-edit and then OWNED by the user. Once it
exists, render (assembly_edl) reads it; this builder only runs to create the
initial 'auto' EDL or on an explicit revert-to-auto.

Key idea — independent audio + video:
  Each spine clip becomes a LINKED pair (a video item on v1 + an audio item on a1,
  sharing a link_group_id). AI cutaways (insertion.py) land VIDEO-ONLY on v2,
  overlapping v1 but leaving a1 untouched → an L-cut, so filling a mid-dialogue
  gap never chops the audio.

Two source shapes converge (mirrors candidate_pool):
  - mine     one long file → a single continuous spine pair (v1+a1), so the
             dialogue on a1 is unbroken and b-roll cutaways ride over it on v2;
             segment structure is surfaced as ruler markers.
  - assemble many clips → one linked spine pair per ordered clip, back-to-back,
             with the render_spec transitions mapped onto the v1 cuts.

Pure Python + ffprobe (probe_duration / probe_has_audio); safe to run in an
executor off the event loop.
"""

from __future__ import annotations

import hashlib
import json
import os
from typing import Optional

from services.clip_analysis import probe_duration, probe_has_audio
from services.insertion import match_asset

EDL_SCHEMA_VERSION = 1
_DEFAULT_INSERT_LEN = 2.5  # cutaway length when the b-roll opportunity gives none


def _disk(url_or_path: Optional[str], settings) -> Optional[str]:
    """Resolve a stored /uploads URL or raw path to a real disk path (or None)."""
    if not url_or_path:
        return None
    if os.path.exists(url_or_path):
        return url_or_path
    p = os.path.join(settings.UPLOAD_DIR, url_or_path.replace("/uploads/", "").lstrip("/"))
    return p if os.path.exists(p) else None


def auto_signature(segments, render_spec: dict) -> str:
    """Hash of the analysis the auto-EDL was built from — lets the UI detect a
    stale auto-EDL after re-analysis without comparing the whole document."""
    rs = render_spec or {}
    h = hashlib.sha1()
    for part in (segments, rs.get("sequence"), rs.get("selection"),
                 rs.get("transitions"), rs.get("inserts")):
        h.update(json.dumps(part, sort_keys=True, default=str).encode())
    return "sha1:" + h.hexdigest()[:16]


def _caption(idx: int, chunk: list[dict]) -> dict:
    return {
        "id": f"cap-{idx}",
        "track_index": 0,
        "text": " ".join(c["text"] for c in chunk),
        "timeline_start": round(chunk[0]["start"], 3),
        "timeline_end": round(chunk[-1]["end"], 3),
        "words": chunk,
        "style": "karaoke",
        "edited": False,
    }


def _captions_from_transcript(transcript: dict, words_per_line: int = 5) -> list[dict]:
    """Word-level transcript → caption lines (seconds). Transcript word times are
    in ms (AssemblyAI), matching ass_captions.words_from_transcript."""
    words = (transcript or {}).get("words") or []
    captions: list[dict] = []
    chunk: list[dict] = []
    ci = 0
    for w in words:
        txt = (w.get("text") or "").strip()
        if not txt:
            continue
        chunk.append({"text": txt,
                      "start": round((w.get("start") or 0) / 1000.0, 3),
                      "end": round((w.get("end") or 0) / 1000.0, 3)})
        if len(chunk) >= words_per_line:
            captions.append(_caption(ci, chunk)); ci += 1; chunk = []
    if chunk:
        captions.append(_caption(ci, chunk))
    return captions


def _build_suggestions(segments, assets: Optional[list[dict]]) -> list[dict]:
    """Turn each segment's b-roll opportunities into opt-in SUGGESTION markers
    (not timeline items — the footage stays untouched until the user approves).

    A library keyword match (`match_asset`) → status 'ready', source 'retrieve'
    (pre-previewed by the asset). No match → status 'proposed', source 'generate'
    (the user generates a preview in the panel). The id is deterministic per
    (segment, opportunity) so re-analysis can dedupe/refresh without churn."""
    suggestions: list[dict] = []
    for seg in segments or []:
        if not isinstance(seg, dict):
            continue
        seg_id = seg.get("id")
        for oi, opp in enumerate(seg.get("broll_opportunities") or []):
            concept = (opp.get("concept") or opp.get("suggested_prompt") or seg.get("text", ""))[:200]
            ts = float(opp.get("timestamp_start", seg.get("start", 0)) or 0)
            te = opp.get("timestamp_end")
            length = (float(te) - ts) if te is not None else _DEFAULT_INSERT_LEN
            if length <= 0:
                length = _DEFAULT_INSERT_LEN
            asset = match_asset(concept, assets or [])
            suggestions.append({
                "id": f"sug-{seg_id}-{oi}",
                "status": "ready" if asset else "proposed",
                "timeline_start": round(ts, 3),
                "timeline_end": round(ts + length, 3),
                "concept": concept,
                "reason": opp.get("reason") or "",
                "suggested_prompt": opp.get("suggested_prompt") or "",
                "segment_id": seg_id,
                "opportunity_index": oi,
                "source": "retrieve" if asset else "generate",
                "asset_url": asset.get("storage_path") if asset else None,
                "approved_item_id": None,
            })
    return suggestions


def merge_suggestions(edl: dict, segments, assets: Optional[list[dict]],
                      time_range: Optional[tuple[float, float]] = None) -> dict:
    """Refresh proposed/ready suggestions from segments while PRESERVING the user's
    decisions: approved/rejected suggestions are kept untouched, and (when a
    `time_range` is given for an 'analyse selection') existing markers outside the
    window are left as-is. Never touches `items`. Mutates + returns `edl`."""
    existing = edl.get("suggestions") or []
    fresh = _build_suggestions(segments, assets)

    def in_range(s: dict) -> bool:
        if not time_range:
            return True
        a, b = time_range
        return float(s["timeline_start"]) < b and float(s["timeline_end"]) > a

    out: list[dict] = []
    seen: set[str] = set()
    # Keep user-decided suggestions and any proposed/ready ones outside the window.
    for s in existing:
        if s.get("status") in ("approved", "rejected") or not in_range(s):
            out.append(s)
            seen.add(s["id"])
    # Add/refresh fresh markers inside the window that aren't already kept.
    for f in fresh:
        if not in_range(f) or f["id"] in seen:
            continue
        out.append(f)
        seen.add(f["id"])
    edl["suggestions"] = out
    return edl


def _captions_for_window(transcript: dict, start: float, end: float,
                         words_per_line: int, style: str) -> list[dict]:
    """Word-level captions for a [start, end) window, SHIFTED to clip-local time
    (so the clip timeline begins at 0). Transcript word times are ms (AssemblyAI)."""
    words = (transcript or {}).get("words") or []
    captions: list[dict] = []
    chunk: list[dict] = []
    ci = 0

    def emit(c: list[dict]) -> None:
        nonlocal ci
        if not c:
            return
        captions.append({
            "id": f"cap-{ci}",
            "track_index": 0,
            "text": " ".join(w["text"] for w in c),
            "timeline_start": round(c[0]["start"], 3),
            "timeline_end": round(c[-1]["end"], 3),
            "words": c,
            "style": style,
            "edited": False,
        })
        ci += 1

    for w in words:
        txt = (w.get("text") or "").strip()
        if not txt:
            continue
        ws = (w.get("start") or 0) / 1000.0
        we = (w.get("end") or 0) / 1000.0
        if we <= start or ws >= end:
            continue
        chunk.append({"text": txt,
                      "start": round(max(0.0, ws - start), 3),
                      "end": round(max(0.0, we - start), 3)})
        if len(chunk) >= words_per_line:
            emit(chunk); chunk = []
    emit(chunk)
    return captions


def build_clip_edl(source_video, start: float, end: float, brief, settings) -> dict:
    """Build a vertical, ready-to-render EDL for ONE discovered moment (Pipeline C).

    The clip shares its parent's source file; the EDL trims it to [start, end] with a
    single linked v1+a1 pair anchored at timeline 0, a centre reframe (landscape →
    vertical), an optional punch-in, and clip-local captions sliced from the parent
    transcript. The existing assembly_edl.render_edl() consumes this unchanged.
    """
    from services import archetypes

    archetype = brief.archetype if brief else None
    a = archetypes.get_archetype(archetype)
    length = max(0.5, float(end) - float(start))

    path = _disk(source_video.source_file_path, settings)
    dur = probe_duration(path) if path else None
    has_audio = probe_has_audio(path) if path else True
    sources = [{
        "id": "src-0", "kind": "source_file",
        "url": source_video.source_file_path, "path": path,
        "duration": round(dur, 3) if dur else None, "has_audio": has_audio,
    }]

    tracks = [
        {"id": "trk-v2", "type": "video", "index": 1, "label": "V2 · Inserts",
         "muted": False, "solo": False, "locked": False},
        {"id": "trk-v1", "type": "video", "index": 0, "label": "V1",
         "muted": False, "solo": False, "locked": False},
        {"id": "trk-a1", "type": "audio", "index": 0, "label": "A1 · Dialogue",
         "muted": False, "solo": False, "locked": False},
        {"id": "trk-a2", "type": "audio", "index": 1, "label": "A2 · Music",
         "muted": False, "solo": False, "locked": False},
    ]

    # Centre reframe to fill vertical; punch-in for archetypes that cut that way.
    reframe = {"focus_x": 0.5, "focus_y": 0.5}
    ken_burns = None
    if a.get("cut_rhythm") == "punch_in":
        ken_burns = {"from_scale": 1.0, "to_scale": 1.08, "focus_x": 0.5, "focus_y": 0.5}

    common = {
        "in_point": round(float(start), 3), "out_point": round(float(end), 3),
        "timeline_start": 0.0, "timeline_end": round(length, 3),
        "speed": 1.0, "link_group_id": "lg-0", "link_state": "linked", "enabled": True,
        "label": "clip", "reframe": reframe, "origin": "auto", "insert_meta": None,
    }
    items = [{"id": "itm-v0", "track_id": "trk-v1", "source_id": "src-0",
              "kind": "video", "ken_burns": ken_burns, **common}]
    if has_audio:
        items.append({"id": "itm-a0", "track_id": "trk-a1", "source_id": "src-0",
                      "kind": "audio", **common})

    style, wpl = archetypes.resolve_caption(archetype)
    captions = _captions_for_window(source_video.transcript or {}, float(start), float(end), wpl, style)

    intensity = archetypes.resolve_intensity(archetype, brief.intensity if brief else None)
    platform = archetypes.resolve_platform(((brief.output or {}).get("platforms") or [None])[0] if brief else None)

    return {
        "version": EDL_SCHEMA_VERSION,
        "revision": 0,
        "origin": "auto",
        "auto_signature": f"clip:{round(float(start), 3)}-{round(float(end), 3)}",
        "duration": round(length, 3),
        "fps": 30,
        "frame": 1080,
        "sources": sources,
        "tracks": tracks,
        "items": items,
        "transitions": [],
        "captions": captions,
        "markers": [],
        "suggestions": [],
        "overlays": [],
        "meta": {
            "platform": platform,
            "intensity": round(float(intensity), 3),
            "archetype": archetype,
            "source_mode": "sequence",
            "beats": [],
            "music": {},
        },
    }


def build_edl(video, render_spec: dict, brief, settings,
              assets: Optional[list[dict]] = None) -> dict:
    """Build the auto EDL (revision 0, origin 'auto'). Pure/sync — call in an
    executor from the async endpoint since it shells out to ffprobe."""
    rs = render_spec or {}
    segments = list(video.segments or [])
    source_mode = rs.get("source_mode") or ("mine" if video.source_file_path else "assemble")
    archetype = brief.archetype if brief else None

    sources: list[dict] = []
    _src_by_key: dict[str, str] = {}

    def add_source(url: Optional[str], path: Optional[str], kind: str) -> Optional[str]:
        key = path or url
        if not key:
            return None
        if key in _src_by_key:
            return _src_by_key[key]
        sid = f"src-{len(sources)}"
        dur = probe_duration(path) if path else None
        sources.append({
            "id": sid, "kind": kind, "url": url, "path": path,
            "duration": round(dur, 3) if dur else None,
            "has_audio": probe_has_audio(path) if path else True,
        })
        _src_by_key[key] = sid
        return sid

    tracks = [
        {"id": "trk-v2", "type": "video", "index": 1, "label": "V2 · Inserts",
         "muted": False, "solo": False, "locked": False},
        {"id": "trk-v1", "type": "video", "index": 0, "label": "V1",
         "muted": False, "solo": False, "locked": False},
        {"id": "trk-a1", "type": "audio", "index": 0, "label": "A1 · Dialogue",
         "muted": False, "solo": False, "locked": False},
        {"id": "trk-a2", "type": "audio", "index": 1, "label": "A2 · Music",
         "muted": False, "solo": False, "locked": False},
    ]

    items: list[dict] = []
    transitions: list[dict] = []

    def add_pair(idx: int, src_id: str, in_pt: float, out_pt: float, tl_start: float,
                 label: str, has_audio: bool) -> float:
        """Emit a linked video(v1)+audio(a1) pair; return the next timeline cursor."""
        length = max(0.05, out_pt - in_pt)
        lg = f"lg-{idx}"
        common = {
            "in_point": round(in_pt, 3), "out_point": round(out_pt, 3),
            "timeline_start": round(tl_start, 3), "timeline_end": round(tl_start + length, 3),
            "speed": 1.0, "link_group_id": lg, "link_state": "linked", "enabled": True,
            "label": label, "reframe": None, "origin": "auto", "insert_meta": None,
        }
        items.append({"id": f"itm-v{idx}", "track_id": "trk-v1", "source_id": src_id,
                      "kind": "video", **common})
        if has_audio:
            items.append({"id": f"itm-a{idx}", "track_id": "trk-a1", "source_id": src_id,
                          "kind": "audio", **common})
        return tl_start + length

    markers: list[dict] = []

    if source_mode == "mine" and video.source_file_path:
        # One continuous spine pair across the whole source → unbroken dialogue.
        path = _disk(video.source_file_path, settings)
        src_id = add_source(video.source_file_path, path, "source_file")
        src = next((s for s in sources if s["id"] == src_id), None)
        seg_max = max((float(s.get("end", 0) or 0) for s in segments), default=0.0)
        full_dur = (src["duration"] if src and src["duration"] else 0.0) or seg_max or 0.0
        has_audio = src["has_audio"] if src else True
        total = add_pair(0, src_id, 0.0, full_dur, 0.0, "source", has_audio) if src_id else 0.0
        # Surface the analysed segment structure as ruler markers (chapters).
        for si, seg in enumerate(segments):
            st = seg.get("segment_type")
            if st:
                markers.append({"id": f"mk-s{si}", "time": round(float(seg.get("start", 0) or 0), 3),
                                "label": str(st), "color": "violet", "kind": "chapter"})
    else:
        # assemble — one linked pair per ordered clip, back-to-back.
        cursor = 0.0
        for i, seg in enumerate(segments):
            url = seg.get("clip_url") or seg.get("clip_path")
            path = _disk(seg.get("clip_path") or seg.get("clip_url"), settings)
            src_id = add_source(url, path, "clip")
            src = next((s for s in sources if s["id"] == src_id), None)
            in_pt = float(seg.get("start", 0) or 0)
            dur = float(seg.get("duration", 0) or 0) or ((src["duration"] if src and src["duration"] else 2.0))
            out_pt = float(seg.get("end", in_pt + dur) or (in_pt + dur))
            if out_pt <= in_pt:
                out_pt = in_pt + max(0.4, dur)
            tl_start = float(seg.get("seq_start", cursor) or cursor)
            has_audio = src["has_audio"] if src else True
            if src_id:
                cursor = add_pair(i, src_id, in_pt, out_pt, tl_start, seg.get("segment_type") or "clip", has_audio)
        total = cursor

        # Map render_spec transitions onto consecutive v1 items.
        v1_items = [it for it in items if it["track_id"] == "trk-v1"]
        for j, td in enumerate(rs.get("transitions") or []):
            if j + 1 < len(v1_items):
                transitions.append({
                    "id": f"tr-{j}", "track_id": "trk-v1",
                    "from_item": v1_items[j]["id"], "to_item": v1_items[j + 1]["id"],
                    "type": td.get("type", "hard"), "xfade": td.get("xfade", "fade"),
                    "duration": float(td.get("duration", 0.05)), "on_beat": bool(td.get("on_beat")),
                    "editable": True,
                })

    # ── B-roll opportunities → SUGGESTION MARKERS (opt-in) ─────────────────────
    # The timeline stays untouched: nothing is auto-placed on v2. Each opportunity
    # becomes a marker the user clicks → previews → approves into a v2 layer.
    suggestions = _build_suggestions(segments, assets or [])

    captions = _captions_from_transcript(video.transcript or {})

    # Beat markers (capped) in addition to any chapter markers added above.
    for bi, b in enumerate((rs.get("beats") or [])[:300]):
        markers.append({"id": f"mk-b{bi}", "time": round(float(b), 3),
                        "label": "", "color": "blue", "kind": "beat"})

    intensity = rs.get("intensity_used")
    if intensity is None:
        intensity = brief.intensity if (brief and brief.intensity is not None) else 0.5

    duration = max([it["timeline_end"] for it in items] + [total, 0.0])
    return {
        "version": EDL_SCHEMA_VERSION,
        "revision": 0,
        "origin": "auto",
        "auto_signature": auto_signature(segments, rs),
        "duration": round(duration, 3),
        "fps": 30,
        "frame": 1080,
        "sources": sources,
        "tracks": tracks,
        "items": items,
        "transitions": transitions,
        "captions": captions,
        "markers": markers,
        "suggestions": suggestions,
        "overlays": [],
        "meta": {
            "platform": rs.get("platform", "instagram_reels"),
            "intensity": round(float(intensity), 3),
            "archetype": archetype,
            "source_mode": source_mode,
            "beats": rs.get("beats") or [],
            "music": rs.get("music") or {},
        },
    }
