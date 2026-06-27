"""
Scene → Shot decomposition (cinematic pipeline, Phase 2).

The legacy storyboard "beat" conflates a scene and a shot: one line of narration,
one image, one duration. Cinematic generation needs the film unit hierarchy —
SCENES (a place + cast + a mood) each covered by one or more SHOTS (wide / medium /
close / reaction, each with a camera intent and its own keyframes + clip).

This module turns the flat storyboard into that tree:

  1. Group consecutive beats that share a location + a character into one SCENE
     (the same continuity heuristic api/script.py uses to decide Veo interpolation).
  2. Ask an LLM for a shot list per beat (shot_type + camera_intent), falling back
     to a deterministic beat-type → shot mapping. The spoken line stays on the first
     shot of a beat; any extra shots are silent coverage.

Output is stored at render_spec['cinematic'] and consumed by the keyframe / clip /
timing / EDL stages. est_duration is a first estimate (word count); Phase 3
(lock-timing) replaces it with the real audio-locked duration.

LLM ladder mirrors cast_extractor / script: Gemini 2.5-Flash → GPT-4o → stub.
"""

from __future__ import annotations

import json
import logging

from services import archetypes
from utils.config import settings

logger = logging.getLogger(__name__)

CINEMATIC_VERSION = 1

# Words spoken per second — used to estimate a shot's length before audio exists.
_WORDS_PER_SEC = 2.5
_MIN_SHOT = 2.0
_MAX_SHOT = 8.0  # Veo per-clip cap

# Beat type → a sensible default shot type when no LLM is available.
_BEAT_SHOT_TYPE = {
    "hook": "close",
    "cta": "medium",
    "problem": "medium",
    "solution": "medium",
    "proof": "insert",
    "value": "wide",
    "brand": "wide",
    "story": "wide",
    "escalation": "medium",
    "payoff": "close",
    "claim": "close",
    "teach": "medium",
    "recap": "medium",
    "moment": "medium",
}

# Shot type → a camera-intent template for the deterministic stub.
_SHOT_CAMERA = {
    "wide": "slow establishing push-in, revealing the environment",
    "medium": "steady medium framing, subtle handheld energy",
    "close": "tight close-up, slow push toward the subject",
    "reaction": "hold on the reaction, shallow depth of field",
    "insert": "macro insert, slow rack focus onto the detail",
}


def _est_duration(text: str, fallback: float) -> float:
    words = len((text or "").split())
    if words <= 0:
        return max(_MIN_SHOT, min(_MAX_SHOT, float(fallback or _MIN_SHOT)))
    return max(_MIN_SHOT, min(_MAX_SHOT, words / _WORDS_PER_SEC))


def _cast_by_index(storyboard_cast: list[dict]) -> dict[int, dict]:
    return {b["index"]: b for b in (storyboard_cast or [])
            if isinstance(b, dict) and isinstance(b.get("index"), int)}


def _same_scene(a: dict | None, b: dict | None) -> bool:
    """True if two beats belong to the same scene — same non-empty location and a
    shared character. Mirrors script._continuous so scene grouping and Veo
    interpolation agree on what 'one continuous scene' means."""
    if not a or not b:
        return False
    la, lb = (a.get("location") or ""), (b.get("location") or "")
    if not la or la != lb:
        return False
    return bool(set(a.get("characters") or []) & set(b.get("characters") or []))


def _build_shotlist_prompt(storyboard: list[dict], archetype: str) -> str:
    a = archetypes.get_archetype(archetype)
    lines = []
    for i, b in enumerate(storyboard):
        lines.append(f'{i}. [{b.get("beat", "")}] text: "{b.get("text", "")}" | visual: "{b.get("visual", "")}"')
    beats_block = "\n".join(lines)
    return f"""You are a cinematographer planning camera coverage for a short-form "{a['label']}" video.
For EACH storyboard beat below, decide the camera SHOTS that cover it. Most beats need
one shot; a beat with action or emotional weight may use two (e.g. a wide to establish,
then a close for impact). Never more than two shots per beat.

Shot types: wide, medium, close, reaction, insert.
camera_intent = one short phrase describing the camera move/feel (e.g. "slow dolly in",
"locked-off medium", "handheld push to close-up").

Storyboard beats:
{beats_block}

Return ONLY valid JSON:
{{
  "shots": [
    {{"beat_index": 0, "shot_type": "wide", "camera_intent": "slow establishing push-in"}}
  ]
}}
List shots in playback order. Every beat_index must appear at least once."""


def _normalize_shotlist(data: dict, n_beats: int) -> dict[int, list[dict]]:
    """LLM payload → {beat_index: [{shot_type, camera_intent}, ...]}. Clamps unknown
    shot types and drops out-of-range indices; guarantees every beat has ≥1 shot."""
    valid_types = {"wide", "medium", "close", "reaction", "insert"}
    by_beat: dict[int, list[dict]] = {}
    for s in (data.get("shots") or []):
        if not isinstance(s, dict):
            continue
        bi = s.get("beat_index")
        if not isinstance(bi, int) or bi < 0 or bi >= n_beats:
            continue
        st = (s.get("shot_type") or "").strip().lower()
        if st not in valid_types:
            st = "medium"
        cam = (s.get("camera_intent") or "").strip() or _SHOT_CAMERA.get(st, "")
        by_beat.setdefault(bi, [])
        if len(by_beat[bi]) < 2:  # cap at two shots per beat
            by_beat[bi].append({"shot_type": st, "camera_intent": cam})
    return by_beat


def _stub_shotlist(storyboard: list[dict]) -> dict[int, list[dict]]:
    """Deterministic one-shot-per-beat coverage keyed off the beat type."""
    out: dict[int, list[dict]] = {}
    for i, b in enumerate(storyboard):
        st = _BEAT_SHOT_TYPE.get((b.get("beat") or "").strip().lower(), "medium")
        out[i] = [{"shot_type": st, "camera_intent": _SHOT_CAMERA.get(st, "")}]
    return out


async def _shotlist_with_gemini(prompt: str) -> dict:
    import asyncio
    from google import genai
    from google.genai import types

    client = genai.Client()
    response = await asyncio.to_thread(
        client.models.generate_content,
        model="gemini-2.5-flash",
        contents=prompt,
        config=types.GenerateContentConfig(response_mime_type="application/json"),
    )
    return json.loads(response.text)


async def _shotlist_with_gpt(prompt: str, api_key: str) -> dict:
    from openai import AsyncOpenAI

    client = AsyncOpenAI(api_key=api_key)
    response = await client.chat.completions.create(
        model="gpt-4o",
        messages=[{"role": "user", "content": prompt}],
        response_format={"type": "json_object"},
        max_tokens=1200,
    )
    return json.loads(response.choices[0].message.content)


async def _resolve_shotlist(storyboard: list[dict], archetype: str) -> dict[int, list[dict]]:
    prompt = _build_shotlist_prompt(storyboard, archetype)
    n = len(storyboard)
    if settings.GOOGLE_CLOUD_PROJECT:
        try:
            return _ensure_full(_normalize_shotlist(await _shotlist_with_gemini(prompt), n), storyboard)
        except Exception as e:
            logger.warning("[scene_planner] Gemini failed, falling back: %s", e)
    if settings.OPENAI_API_KEY:
        try:
            return _ensure_full(_normalize_shotlist(await _shotlist_with_gpt(prompt, settings.OPENAI_API_KEY), n), storyboard)
        except Exception as e:
            logger.warning("[scene_planner] GPT failed, falling back: %s", e)
    return _stub_shotlist(storyboard)


def _ensure_full(by_beat: dict[int, list[dict]], storyboard: list[dict]) -> dict[int, list[dict]]:
    """Backfill any beat the LLM skipped with a stub shot so coverage is complete."""
    stub = _stub_shotlist(storyboard)
    for i in range(len(storyboard)):
        if not by_beat.get(i):
            by_beat[i] = stub[i]
    return by_beat


def flatten_shots(cinematic: dict) -> list[dict]:
    """Ordered list of live shot dicts across all scenes (mutate-in-place safe).
    The single iteration order every cinematic stage shares — keyframes, clips,
    timing, and the EDL builder all walk shots in this order."""
    shots: list[dict] = []
    for scene in (cinematic or {}).get("scenes") or []:
        for shot in scene.get("shots") or []:
            shots.append(shot)
    shots.sort(key=lambda s: s.get("index", 0))
    return shots


async def plan_scenes(storyboard: list[dict], storyboard_cast: list[dict],
                      narrative: dict | None, brief, archetype: str) -> dict:
    """Decompose the storyboard into a scene → shot tree. Returns the full
    render_spec['cinematic'] block with timing_status='estimated'. Never raises."""
    if not storyboard:
        return {"version": CINEMATIC_VERSION, "timing_status": "estimated", "scenes": [], "shot_plan": []}

    cast = _cast_by_index(storyboard_cast)
    shotlist = await _resolve_shotlist(storyboard, archetype)

    scenes: list[dict] = []
    shot_counter = 0
    cur: dict | None = None
    prev_cast: dict | None = None

    for i, beat in enumerate(storyboard):
        cb = cast.get(i) or {}
        # Start a new scene when this beat doesn't continue the previous one.
        if cur is None or not _same_scene(prev_cast, cb):
            cur = {
                "id": f"sc-{len(scenes)}",
                "index": len(scenes),
                "beat": beat.get("beat", ""),
                "location": cb.get("location") or "",
                "characters": list(cb.get("characters") or []),
                "mood": (narrative or {}).get("genre", "") or "",
                "summary": (beat.get("text") or "")[:160],
                "shots": [],
            }
            scenes.append(cur)
        else:
            # Same scene — union the cast so the scene reflects everyone present.
            for c in (cb.get("characters") or []):
                if c not in cur["characters"]:
                    cur["characters"].append(c)

        beat_shots = shotlist.get(i) or [{"shot_type": "medium", "camera_intent": ""}]
        n_shots = len(beat_shots)
        # Spoken line lives on the first shot; extra shots are silent coverage.
        per = _est_duration(beat.get("text", ""), beat.get("duration", _MIN_SHOT)) / n_shots
        per = max(_MIN_SHOT, min(_MAX_SHOT, per))
        for si, sh in enumerate(beat_shots):
            is_lead = si == 0
            text = (beat.get("text") or "") if is_lead else ""
            speaker = cb.get("speaker") if is_lead else None
            cur["shots"].append({
                "id": f"sh-{cur['index']}-{len(cur['shots'])}",
                "index": shot_counter,
                "scene_id": cur["id"],
                "beat_index": i,
                "shot_type": sh.get("shot_type", "medium"),
                "camera_intent": sh.get("camera_intent", ""),
                "framing": beat.get("beat", ""),  # canonical beat drives framing/blocking
                "visual": beat.get("visual", ""),
                "text": text,
                "speaker": speaker,
                "visible_characters": list(cb.get("characters") or []),
                "location": cb.get("location") or "",
                "est_duration": round(per, 2),
                "locked_duration": None,
                # First shot of a scene cuts; later shots flow as continuation.
                "transition_in": "cut" if (len(cur["shots"]) == 0 and len(scenes) > 1) else
                                 ("motion_continuation" if not is_lead else "fade"),
                "keyframe_a": None,
                "keyframe_b": None,
                "clip_url": None,
                "has_dialogue": False,
                "voice_url": None,
                "word_timings": None,
            })
            shot_counter += 1
        prev_cast = cb

    return {
        "version": CINEMATIC_VERSION,
        "timing_status": "estimated",
        "scenes": scenes,
        "shot_plan": [],  # built by Phase 3 (lock-timing) from real audio
    }
