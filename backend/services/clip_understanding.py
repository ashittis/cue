"""
Gemini video understanding — the analysis brain for Pipeline C (auto-clip) and
Pipeline B (clip → storyboard). Gemini *watches* the footage and returns structured
data; there is no separate speech-to-text step. All audio/visual understanding is
one provider.

Three entry points, each a ladder that degrades to a deterministic stub so the app
keeps working offline / without a GCP project:

  transcribe(path)              → (transcript, segments)         [transcribe endpoint]
  analyse_source_video(path…)   → {transcript, segments, moments} [Pipeline C, one pass]
  analyse_clip_window(path…)    → {transcript, full_script, storyboard} [Pipeline B]

Moment windows are snapped to the returned segment boundaries (reusing the
clip_discovery normaliser) so cuts land cleanly. Gemini timestamps are ~second-
level, which we accept for cut points.
"""

from __future__ import annotations

import asyncio
import logging
from typing import List, Optional, Tuple

from services import archetypes
from services.gemini_media import analyse_video_json

logger = logging.getLogger(__name__)


# ── Stubs (offline / no GCP project) ───────────────────────────────────────────

STUB_TRANSCRIPT = {
    "text": "[Stub transcript — set GOOGLE_CLOUD_PROJECT to analyse real footage]",
    "confidence": 0.99,
    "words": [],
    "utterances": [],
}

STUB_SEGMENTS = [
    {"id": 0, "start": 0.0, "end": 3.5, "text": "Opening hook",
     "speaker": "A", "energy": 0.82, "visual": "Speaker on camera, tight frame"},
    {"id": 1, "start": 3.5, "end": 9.0, "text": "Main content block",
     "speaker": "A", "energy": 0.65, "visual": "Speaker gesturing, mid-shot"},
    {"id": 2, "start": 9.0, "end": 13.0, "text": "Call to action",
     "speaker": "A", "energy": 0.91, "visual": "Direct to camera"},
]


def _transcript_obj(text: str) -> dict:
    return {"text": text or "", "confidence": 0.9, "words": [], "utterances": []}


def _coerce_segments(raw: list) -> List[dict]:
    """Normalise Gemini's segment list into the shape the rest of the app expects."""
    out: List[dict] = []
    for i, s in enumerate(raw or []):
        if not isinstance(s, dict):
            continue
        try:
            start = float(s.get("start", 0) or 0)
            end = float(s.get("end", 0) or 0)
        except (TypeError, ValueError):
            continue
        if end <= start:
            continue
        out.append({
            "id": i,
            "start": round(start, 3),
            "end": round(end, 3),
            "text": str(s.get("text", "")).strip(),
            "speaker": str(s.get("speaker", "A") or "A"),
            "energy": _clamp01(s.get("energy"), 0.6),
            "visual": str(s.get("visual", "")).strip()[:240],
        })
    return out


def _clamp01(v, default: float) -> float:
    try:
        return max(0.0, min(1.0, float(v)))
    except (TypeError, ValueError):
        return default


# ── Transcription (Gemini watches + listens) ───────────────────────────────────

_TRANSCRIBE_PROMPT = """You are transcribing a video. Watch and listen to the whole
clip, then return ONLY valid JSON of the form:
{
  "transcript": "<the full spoken transcript, verbatim>",
  "segments": [
    {
      "start": <seconds from clip start>,
      "end": <seconds>,
      "text": "<what is said in this segment>",
      "speaker": "<A, B, … if distinguishable>",
      "visual": "<one short phrase: what is on screen here>",
      "energy": <0-1 delivery energy/intensity>
    }
  ]
}
Break the transcript into natural segments of a few seconds each, in order. Use real
timestamps you observe. If there is no speech, transcribe on-screen text or describe
the action instead."""


async def transcribe(file_path: str) -> Tuple[dict, list]:
    """Transcribe a video with Gemini. Falls back to a stub when video analysis is
    unavailable. Returns (transcript_dict, segments_list)."""
    data = await analyse_video_json(file_path, _TRANSCRIBE_PROMPT)
    if not data:
        await asyncio.sleep(0.2)
        return STUB_TRANSCRIPT, STUB_SEGMENTS

    segments = _coerce_segments(data.get("segments"))
    transcript = _transcript_obj(data.get("transcript") or
                                 " ".join(s["text"] for s in segments))
    if not segments:
        return STUB_TRANSCRIPT, STUB_SEGMENTS
    return transcript, segments


# ── Pipeline C: one-pass source analysis (transcript + segments + moments) ──────

def _source_prompt(archetype: Optional[str], focus: str, lo: int, hi: int) -> str:
    a = archetypes.get_archetype(archetype)
    focus_line = f'\nThe creator wants clips focused on: "{focus}".' if focus else ""
    return f"""You are an expert short-form video editor working on a "{a.get('label', 'short-form')}" edit.
Watch and listen to this long-form video. Do TWO things grounded in what is actually
said AND shown:{focus_line}

1. Transcribe it into ordered segments with real timestamps.
2. Find the BEST self-contained MOMENTS that each work as a standalone vertical short.
   - Each moment is a complete thought/story/answer/payoff with a strong opening hook.
   - Target {lo}-{hi} seconds. Choose start/end on natural sentence boundaries so cuts
     never land mid-word.
   - Prefer moments that are visually alive (a face, action, a reveal) — not dead air.
   - Return 8-30 moments, most clip-worthy first. Do not pad with weak material.

Return ONLY valid JSON:
{{
  "transcript": "<full transcript>",
  "segments": [
    {{"start": <s>, "end": <s>, "text": "<said>", "speaker": "<A/B>",
      "visual": "<what's on screen>", "energy": <0-1>}}
  ],
  "moments": [
    {{"start": <s>, "end": <s>, "title": "<short title>", "hook": "<scroll-stopping opening line>",
      "score": <0-1 virality>, "reason": "<one sentence why>", "keywords": ["<topic>"]}}
  ]
}}"""


async def analyse_source_video(
    source_file_path: str,
    archetype: Optional[str],
    brief=None,
    *,
    max_clips: int = 30,
    length_range: Optional[Tuple[int, int]] = None,
) -> Optional[dict]:
    """Pipeline C: watch the full source once and return transcript + segments +
    snapped moments. Returns None when video analysis is unavailable so the caller
    falls back to the transcript-only discovery pipeline."""
    lo, hi = length_range or archetypes.duration_range(archetype)
    focus = _focus_from_brief(brief)

    data = await analyse_video_json(source_file_path, _source_prompt(archetype, focus, lo, hi))
    if not data:
        return None

    segments = _coerce_segments(data.get("segments"))
    if not segments:
        return None

    # Gemini's video timestamps drift on longer footage and can run PAST the true end.
    # Clamp every segment to the real duration (dropping any that fall entirely beyond
    # it) so no downstream cut/render ever references a region that doesn't exist —
    # _normalise then clamps moment ends to these in-range segment bounds.
    from services.gemini_media import probe_duration
    duration = await probe_duration(source_file_path)
    if duration > 0:
        segments = _clamp_segments(segments, duration)
        if not segments:
            return None

    transcript = _transcript_obj(data.get("transcript") or
                                 " ".join(s["text"] for s in segments))

    # Snap/clamp/dedupe the moment windows against the (now in-range) segment boundaries.
    from services.clip_discovery import _normalise, _discover_stub, _dedupe_overlaps
    raw_moments = data.get("moments") or []
    moments = _normalise(raw_moments, segments, transcript, lo, hi)

    # Guarantee enough in-range candidates: when Gemini surfaces too few usable moments
    # (sparse speech or timestamp drift dropped most), top up with deterministic segment
    # windowing — those windows are built from the clamped segments, so always valid.
    floor = min(max_clips, 3)
    if len(moments) < floor:
        extra = _normalise(_discover_stub(segments, archetype, lo, hi),
                           segments, transcript, lo, hi)
        moments = _dedupe_overlaps(moments + extra)

    moments.sort(key=lambda m: m.get("score", 0), reverse=True)
    return {
        "transcript": transcript,
        "segments": segments,
        "moments": moments[: max(1, max_clips)],
    }


def _clamp_segments(segs: List[dict], duration: float) -> List[dict]:
    """Clamp each segment to [0, duration]; drop any with no in-range span left."""
    out: List[dict] = []
    for s in segs:
        start = min(max(0.0, float(s.get("start", 0) or 0)), duration)
        end = min(float(s.get("end", 0) or 0), duration)
        if end - start < 0.3:
            continue
        out.append({**s, "start": round(start, 3), "end": round(end, 3)})
    return out


# ── Pipeline B: clip window → transcript + archetype storyboard ─────────────────

def _clip_prompt(archetype: str, focus: str, target_duration: int) -> str:
    a = archetypes.get_archetype(archetype)
    beats = " → ".join(a["structure"])
    allowed = ", ".join(a["structure"])
    lo, hi = archetypes.beat_bounds(archetype)
    focus_line = f' The creator focuses on: "{focus}".' if focus else ""
    return f"""You are turning a single short video clip into a "{a['label']}" storyboard.
Watch and listen to the clip, then ground everything in what is ACTUALLY said and shown.{focus_line}

Use these stages as the backbone, in order: {beats}. Produce between {lo} and {hi}
storyboard beats — split or drop stages as the content needs. No beat over 8 seconds;
split longer content into another beat. Total ≈ {target_duration} seconds.

Each beat's "text" is the spoken line for that beat (transcribed/condensed from the
clip). Each beat's "visual" is specific on-screen direction matching what's in the clip.

Return ONLY valid JSON:
{{
  "transcript": "<the clip's spoken transcript>",
  "full_script": "<the clip's script ready to read aloud>",
  "storyboard": [
    {{"beat": "<one of: {allowed}>", "text": "<spoken text>", "visual": "<visual direction>", "duration": <int seconds, max 8>}}
  ]
}}"""


async def analyse_clip_window(
    source_file_path: str,
    start: float,
    end: float,
    archetype: Optional[str],
    brief=None,
    *,
    target_duration: int = 30,
) -> Optional[dict]:
    """Pipeline B: watch one clip window and return {transcript, full_script,
    storyboard}. Returns None when video analysis is unavailable (caller may fall
    back to text-based script generation)."""
    arch = archetype or "brand_marketing"
    focus = _focus_from_brief(brief)
    data = await analyse_video_json(
        source_file_path, _clip_prompt(arch, focus, target_duration),
        start=start, end=end,
    )
    if not data:
        return None

    storyboard = _coerce_storyboard(data.get("storyboard"), arch)
    if not storyboard:
        return None
    return {
        "transcript": str(data.get("transcript") or "").strip(),
        "full_script": str(data.get("full_script") or "").strip(),
        "storyboard": storyboard,
    }


def _coerce_storyboard(raw: list, archetype: str) -> List[dict]:
    """Normalise Gemini's storyboard into the {beat,text,visual,duration} schema the
    storyboard-images endpoint already consumes."""
    allowed = set((archetypes.get_archetype(archetype) or {}).get("structure") or [])
    out: List[dict] = []
    for b in (raw or []):
        if not isinstance(b, dict):
            continue
        text = str(b.get("text", "")).strip()
        visual = str(b.get("visual", "")).strip()
        if not (text or visual):
            continue
        beat = str(b.get("beat", "") or "").strip().lower()
        if allowed and beat not in allowed:
            beat = beat or "body"
        try:
            dur = int(float(b.get("duration", 5) or 5))
        except (TypeError, ValueError):
            dur = 5
        out.append({
            "beat": beat or "body",
            "text": text[:280],
            "visual": (visual or text)[:280],
            "duration": max(1, min(8, dur)),
        })
    return out


# ── shared ─────────────────────────────────────────────────────────────────────

def _focus_from_brief(brief) -> str:
    if not brief:
        return ""
    intent = getattr(brief, "intent", None) or {}
    audience = getattr(brief, "audience", None) or {}
    return str(intent.get("topic_focus") or audience.get("topic_focus") or "").strip()
