"""
Cinematic EDL builder (Phase 5) — converge the generated shot plan onto the same
editable multi-track timeline the assemble/mine paths use.

The legacy generate flow (assembly_a) renders straight to an MP4 with reverse audio
scaling and xfade-only transitions. Cinematic instead emits a real EDL from the
audio-LOCKED shot plan, so render goes through assembly_edl.render_edl (independent
audio/video tracks, semantic transitions, the existing Timeline NLE). render.py
builds this once and falls through to the standard `video.edl` render branch.

One shot → one v1 video item (its Veo clip, or its keyframe still with a Ken Burns
push-in when no clip exists). Audio is either the clip's native lip-synced track
(dialogue shots) or a per-shot narration mp3 (a1). Word timings become karaoke
captions. Output matches edl_builder.build_edl's document shape exactly.

Pure/sync (shells out to ffprobe) — call in an executor from the async caller.
"""

from __future__ import annotations

import os
from typing import Optional

from services import archetypes
from services.clip_analysis import probe_duration
from services.edl_builder import EDL_SCHEMA_VERSION, _captions_from_transcript  # noqa: F401
from services.scene_planner import flatten_shots

# Transition_in (semantic) → EDL xfade entry. Hard cuts get NO entry (render_edl
# defaults to a ~0.05s fade, i.e. effectively a cut). Dissolves/fades get a real one.
_XFADE_DURATION = {
    "xfade": ("fade", 0.4),
    "fade": ("fade", 0.3),
    "dissolve": ("fade", 0.4),
}
# Everything else (cut, match_cut, motion_continuation, audio_bridge) → hard cut.


def _tracks() -> list[dict]:
    """Same v2/v1/a1/a2 scaffold as edl_builder so the Timeline UI labels match."""
    return [
        {"id": "trk-v2", "type": "video", "index": 1, "label": "V2 · Inserts",
         "muted": False, "solo": False, "locked": False},
        {"id": "trk-v1", "type": "video", "index": 0, "label": "V1",
         "muted": False, "solo": False, "locked": False},
        {"id": "trk-a1", "type": "audio", "index": 0, "label": "A1 · Dialogue",
         "muted": False, "solo": False, "locked": False},
        {"id": "trk-a2", "type": "audio", "index": 1, "label": "A2 · Music",
         "muted": False, "solo": False, "locked": False},
    ]


def _disk(url: Optional[str], settings) -> Optional[str]:
    if not url:
        return None
    if os.path.exists(url):
        return url
    p = os.path.join(settings.UPLOAD_DIR, url.replace("/uploads/", "").lstrip("/"))
    return p if os.path.exists(p) else None


def _caption_lines(words: list[dict], offset: float, words_per_line: int,
                   style: str, base_idx: int) -> list[dict]:
    """Word timings (shot-local seconds) → caption lines shifted to absolute time."""
    out: list[dict] = []
    chunk: list[dict] = []
    ci = base_idx

    def emit(c: list[dict]) -> None:
        nonlocal ci
        if not c:
            return
        out.append({
            "id": f"cap-{ci}", "track_index": 0,
            "text": " ".join(w["text"] for w in c),
            "timeline_start": round(c[0]["start"], 3),
            "timeline_end": round(c[-1]["end"], 3),
            "words": c, "style": style, "edited": False,
        })
        ci += 1

    for w in words or []:
        txt = (w.get("text") or "").strip()
        if not txt:
            continue
        chunk.append({"text": txt,
                      "start": round(float(w.get("start", 0) or 0) + offset, 3),
                      "end": round(float(w.get("end", 0) or 0) + offset, 3)})
        if len(chunk) >= words_per_line:
            emit(chunk); chunk = []
    emit(chunk)
    return out


def _shot_plan_from_scenes(cinematic: dict) -> list[dict]:
    """Fallback when lock-timing was skipped — synthesize a plan from est_duration so
    a render still works (estimate-only, no audio). Keeps timing_status honest."""
    plan: list[dict] = []
    cursor = 0.0
    for shot in flatten_shots(cinematic):
        length = float(shot.get("locked_duration") or shot.get("est_duration") or 2.0)
        plan.append({
            "shot_id": shot.get("id"), "scene_id": shot.get("scene_id"),
            "timeline_start": round(cursor, 3), "timeline_end": round(cursor + length, 3),
            "clip_url": shot.get("clip_url"), "keyframe_a": shot.get("keyframe_a"),
            "voice_url": shot.get("voice_url"), "has_dialogue": shot.get("has_dialogue", False),
            "transition_in": shot.get("transition_in", "cut"),
            "word_timings": shot.get("word_timings") or [],
        })
        cursor += length
    return plan


def build_cinematic_edl(video, render_spec: dict, brief, settings) -> dict:
    """Build a render-ready EDL from render_spec['cinematic']. Reuses the v1/v2/a1/a2
    scaffold and feeds assembly_edl.render_edl unchanged."""
    rs = render_spec or {}
    cinematic = rs.get("cinematic") or {}
    shot_plan = cinematic.get("shot_plan") or _shot_plan_from_scenes(cinematic)
    archetype = brief.archetype if brief else None

    sources: list[dict] = []
    _src_by_key: dict[str, str] = {}

    def add_source(url: Optional[str], kind: str, has_audio: bool) -> Optional[str]:
        if not url:
            return None
        if url in _src_by_key:
            return _src_by_key[url]
        sid = f"src-{len(sources)}"
        path = _disk(url, settings)
        dur = probe_duration(path) if path else None
        sources.append({"id": sid, "kind": kind, "url": url, "path": path,
                        "duration": round(dur, 3) if dur else None, "has_audio": has_audio})
        _src_by_key[url] = sid
        return sid

    items: list[dict] = []
    transitions: list[dict] = []
    captions: list[dict] = []
    style, wpl = archetypes.resolve_caption(archetype)

    prev_v_id: Optional[str] = None
    cap_idx = 0

    for i, sp in enumerate(shot_plan):
        tl_start = float(sp.get("timeline_start", 0) or 0)
        tl_end = float(sp.get("timeline_end", tl_start) or tl_start)
        length = max(0.1, tl_end - tl_start)

        clip = sp.get("clip_url")
        has_dialogue = bool(sp.get("has_dialogue") and clip)
        # Video source: the Veo clip, else the keyframe still (Ken Burns push-in).
        v_url = clip or sp.get("keyframe_a")
        if not v_url:
            continue  # nothing renderable for this shot
        is_clip = bool(clip)
        v_src = add_source(v_url, "clip" if is_clip else "image", has_audio=has_dialogue)

        common = {
            "in_point": 0.0, "out_point": round(length, 3),
            "timeline_start": round(tl_start, 3), "timeline_end": round(tl_end, 3),
            "speed": 1.0, "link_group_id": f"lg-{i}", "link_state": "linked",
            "enabled": True, "label": sp.get("scene_id") or "shot",
            "reframe": {"focus_x": 0.5, "focus_y": 0.5}, "origin": "auto", "insert_meta": None,
        }
        v_item = {"id": f"itm-v{i}", "track_id": "trk-v1", "source_id": v_src,
                  "kind": "video", **common}
        # Stills need motion or they read as a slideshow — gentle push-in.
        if not is_clip:
            v_item["ken_burns"] = {"from_scale": 1.0, "to_scale": 1.06,
                                   "focus_x": 0.5, "focus_y": 0.5}
        items.append(v_item)

        # ── Audio: clip-native dialogue OR a per-shot narration mp3 on a1 ──
        if has_dialogue:
            items.append({"id": f"itm-a{i}", "track_id": "trk-a1", "source_id": v_src,
                          "kind": "audio", **common})
        elif sp.get("voice_url"):
            a_src = add_source(sp["voice_url"], "voice", has_audio=True)
            adur = next((s["duration"] for s in sources if s["id"] == a_src), None) or length
            a_common = {**common, "out_point": round(float(adur), 3),
                        "timeline_end": round(tl_start + float(adur), 3)}
            items.append({"id": f"itm-a{i}", "track_id": "trk-a1", "source_id": a_src,
                          "kind": "audio", **a_common})

        # ── Transition from the previous shot (semantic → xfade) ──
        if prev_v_id is not None:
            mapping = _XFADE_DURATION.get((sp.get("transition_in") or "cut").lower())
            if mapping:
                xfade, dur = mapping
                transitions.append({
                    "id": f"tr-{i}", "track_id": "trk-v1",
                    "from_item": prev_v_id, "to_item": v_item["id"],
                    "type": "dissolve", "xfade": xfade, "duration": dur,
                    "on_beat": False, "editable": True,
                })
        prev_v_id = v_item["id"]

        # ── Captions from word timings (already cumulative? no — shot-local) ──
        lines = _caption_lines(sp.get("word_timings") or [], tl_start, wpl, style, cap_idx)
        captions.extend(lines)
        cap_idx += len(lines)

    intensity = archetypes.resolve_intensity(archetype, brief.intensity if brief else None)
    platform = archetypes.resolve_platform(
        ((brief.output or {}).get("platforms") or [None])[0] if brief else None)
    duration = max([float(it["timeline_end"]) for it in items] + [0.0])

    return {
        "version": EDL_SCHEMA_VERSION,
        "revision": 0,
        "origin": "auto",
        "auto_signature": f"cinematic:{len(shot_plan)}:{cinematic.get('timing_status', 'estimated')}",
        "duration": round(duration, 3),
        "fps": 30,
        "frame": 1080,
        "sources": sources,
        "tracks": _tracks(),
        "items": items,
        "transitions": transitions,
        "captions": captions,
        "markers": [],
        "suggestions": [],
        "overlays": [],
        "meta": {
            "platform": platform,
            "intensity": round(float(intensity), 3),
            "archetype": archetype,
            "source_mode": "cinematic",
            "timing_status": cinematic.get("timing_status", "estimated"),
            "beats": [],
            "music": {},
        },
    }
