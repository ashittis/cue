"""
Clip discovery (Pipeline C / "Sequence") — the AI editor brain.

Given a long-form transcript + the already-enriched segments (semantic density,
engagement, hooks, emotion from services.intelligence), find the self-contained
MOMENTS worth publishing as standalone short-form clips. Each moment carries a
clean [start, end] window (snapped to transcript word/segment boundaries), a
punchy title, a hook line, a 0..1 quality/virality score, and a one-line reason.

Mirrors the LLM ladder used elsewhere (cast_extractor / intelligence):
  Gemini 2.5 Flash  →  GPT-4o  →  deterministic stub (no API key, offline dev).

The output feeds edl_builder.build_clip_edl(), which trims the shared source file
to each window and emits a vertical EDL the existing renderer understands.
"""

from __future__ import annotations

import os
import json
import asyncio
from typing import List, Optional

from services import archetypes

# Discovery never returns more than this many candidates regardless of input size,
# matching the product spec ("20–50 candidate short clips").
DEFAULT_MAX_CLIPS = 30
_MIN_CLIPS_FLOOR = 1  # always surface at least one moment when there is any content


async def discover_moments(
    transcript: Optional[dict],
    segments: List[dict],
    archetype: Optional[str],
    brief=None,
    *,
    max_clips: int = DEFAULT_MAX_CLIPS,
    length_range: Optional[tuple[int, int]] = None,
) -> List[dict]:
    """Return clip-worthy moments sorted by score (best first).

    Each moment: {start, end, title, hook, score, reason, keywords}.
    `length_range` (seconds) defaults to the archetype's duration_range.
    """
    segments = [s for s in (segments or []) if isinstance(s, dict)]
    if not segments:
        return []

    lo, hi = length_range or archetypes.duration_range(archetype)
    focus = _focus_from_brief(brief)

    gcp_project = os.getenv("GOOGLE_CLOUD_PROJECT", "")
    openai_key = os.getenv("OPENAI_API_KEY", "")

    if gcp_project:
        moments = await _discover_with_gemini(transcript, segments, archetype, focus, lo, hi)
    elif openai_key:
        moments = await _discover_with_openai(transcript, segments, archetype, focus, lo, hi, openai_key)
    else:
        await asyncio.sleep(0.2)
        moments = _discover_stub(segments, archetype, lo, hi)

    if not moments:
        moments = _discover_stub(segments, archetype, lo, hi)

    # Normalise, snap to real boundaries, dedupe, sort, cap.
    cleaned = _normalise(moments, segments, transcript, lo, hi)
    cleaned.sort(key=lambda m: m.get("score", 0), reverse=True)
    return cleaned[: max(_MIN_CLIPS_FLOOR, max_clips)]


# ── Helpers ───────────────────────────────────────────────────────────────────

def _focus_from_brief(brief) -> str:
    """The creator's topic focus biases what counts as clip-worthy."""
    if not brief:
        return ""
    intent = getattr(brief, "intent", None) or {}
    audience = getattr(brief, "audience", None) or {}
    return str(intent.get("topic_focus") or audience.get("topic_focus") or "").strip()


def _seg_bounds(segments: List[dict]) -> tuple[float, float]:
    starts = [float(s.get("start", 0) or 0) for s in segments]
    ends = [float(s.get("end", 0) or 0) for s in segments]
    return (min(starts) if starts else 0.0, max(ends) if ends else 0.0)


def _word_times(transcript: Optional[dict]) -> List[float]:
    """Flat sorted list of word boundary times (seconds) for snapping."""
    words = (transcript or {}).get("words") or []
    times: List[float] = []
    for w in words:
        s, e = w.get("start"), w.get("end")
        if s is not None:
            times.append(float(s) / 1000.0)
        if e is not None:
            times.append(float(e) / 1000.0)
    return sorted(times)


def _snap(t: float, boundaries: List[float]) -> float:
    """Snap a time to the nearest boundary (word or segment edge) if one is close."""
    if not boundaries:
        return t
    best = min(boundaries, key=lambda b: abs(b - t))
    return best if abs(best - t) <= 0.6 else t


def _normalise(moments, segments, transcript, lo, hi) -> List[dict]:
    """Clamp to the media bounds, snap boundaries, clamp score, dedupe overlaps."""
    media_start, media_end = _seg_bounds(segments)
    # Snap targets: word edges (precise) plus segment edges (always available).
    boundaries = _word_times(transcript)
    for s in segments:
        boundaries.append(float(s.get("start", 0) or 0))
        boundaries.append(float(s.get("end", 0) or 0))
    boundaries = sorted(set(boundaries))

    out: List[dict] = []
    for m in moments:
        try:
            start = float(m.get("start", 0) or 0)
            end = float(m.get("end", 0) or 0)
        except (TypeError, ValueError):
            continue
        start = max(media_start, _snap(start, boundaries))
        end = min(media_end, _snap(end, boundaries))
        if end - start < max(2.0, lo * 0.4):  # too short to be a clip
            continue
        # Soft-cap overly long windows to the archetype's upper bound.
        if end - start > hi * 1.6:
            end = start + hi
        score = m.get("score", 0.5)
        try:
            score = max(0.0, min(1.0, float(score)))
        except (TypeError, ValueError):
            score = 0.5
        out.append({
            "start": round(start, 3),
            "end": round(end, 3),
            "title": (str(m.get("title") or "Untitled moment").strip())[:120],
            "hook": (str(m.get("hook") or "").strip())[:200],
            "score": round(score, 3),
            "reason": (str(m.get("reason") or "").strip())[:240],
            "keywords": [str(k).strip() for k in (m.get("keywords") or []) if str(k).strip()][:8],
        })

    return _dedupe_overlaps(out)


def _dedupe_overlaps(moments: List[dict], iou_thresh: float = 0.6) -> List[dict]:
    """Drop near-duplicate windows, keeping the higher-scored one."""
    kept: List[dict] = []
    for m in sorted(moments, key=lambda x: x["score"], reverse=True):
        a0, a1 = m["start"], m["end"]
        dup = False
        for k in kept:
            b0, b1 = k["start"], k["end"]
            inter = max(0.0, min(a1, b1) - max(a0, b0))
            union = (a1 - a0) + (b1 - b0) - inter
            if union > 0 and inter / union >= iou_thresh:
                dup = True
                break
        if not dup:
            kept.append(m)
    return kept


# ── Stub (offline / no API key) ────────────────────────────────────────────────

def _discover_stub(segments: List[dict], archetype, lo: int, hi: int) -> List[dict]:
    """Deterministic windowing: greedily group consecutive segments into moments
    of ~target length, scoring each by its enrichment metrics so the gallery still
    ranks sensibly without any LLM."""
    target = (lo + hi) / 2.0
    moments: List[dict] = []
    window: List[dict] = []

    def flush(win: List[dict]) -> None:
        if not win:
            return
        start = float(win[0].get("start", 0) or 0)
        end = float(win[-1].get("end", 0) or 0)
        if end <= start:
            return
        text = " ".join(str(s.get("text", "")).strip() for s in win).strip()
        eng = _avg(win, "engagement_score", 0.55)
        sem = _avg(win, "semantic_density", 0.5)
        en = _avg(win, "energy", 0.5)
        score = round(0.5 * eng + 0.3 * sem + 0.2 * en, 3)
        moments.append({
            "start": start,
            "end": end,
            "title": (text[:60] or "Moment") + ("…" if len(text) > 60 else ""),
            "hook": text[:90],
            "score": score,
            "reason": "self-contained moment with strong engagement" if score >= 0.6
                      else "candidate moment surfaced from the transcript",
            "keywords": [w for w in text.split()[:5]],
        })

    for seg in segments:
        window.append(seg)
        wlen = float(window[-1].get("end", 0) or 0) - float(window[0].get("start", 0) or 0)
        if wlen >= target:
            flush(window)
            window = []
    flush(window)
    return moments


def _avg(items: List[dict], key: str, default: float) -> float:
    vals = []
    for it in items:
        v = it.get(key)
        if isinstance(v, (int, float)):
            vals.append(float(v))
    return sum(vals) / len(vals) if vals else default


# ── LLM paths ──────────────────────────────────────────────────────────────────

def _build_prompt(transcript, segments, archetype, focus, lo, hi) -> str:
    a = archetypes.get_archetype(archetype)
    full_text = (transcript or {}).get("text", "") or ""
    # A compact, timestamped index of the segments keeps the model grounded in real
    # timings without resending every word.
    lines = []
    for s in segments[:400]:
        lines.append(
            f'[{float(s.get("start", 0) or 0):.1f}-{float(s.get("end", 0) or 0):.1f}] '
            f'({s.get("segment_type", "?")}, eng={s.get("engagement_score", "?")}) '
            f'{str(s.get("text", "")).strip()[:160]}'
        )
    index = "\n".join(lines)
    focus_line = f'\nThe creator wants clips focused on: "{focus}".' if focus else ""
    return f"""You are an expert short-form video editor working on a "{a.get('label', 'short-form')}" edit.
You are given a long-form transcript broken into timestamped segments. Find the BEST
self-contained MOMENTS that would each work as a standalone vertical short.{focus_line}

Rules:
- Each moment must stand on its own — a complete thought, story, answer, or payoff.
- Target {lo}-{hi} seconds per clip. Choose start/end that align to the segment
  boundaries shown below so cuts never land mid-sentence.
- Prefer moments with a strong opening hook and clear emotional or informational payoff.
- Return 8-30 moments, the most clip-worthy first. Do not pad with weak material.

Transcript (first 800 chars): "{full_text[:800]}"

Segments (timestamps in seconds):
{index}

Return ONLY valid JSON of the form:
{{
  "moments": [
    {{
      "start": <seconds>,
      "end": <seconds>,
      "title": "<short descriptive title>",
      "hook": "<the opening line or scroll-stopping hook for this clip>",
      "score": <0-1 quality/virality score>,
      "reason": "<one sentence: why this is clip-worthy>",
      "keywords": ["<topic>", "..."]
    }}
  ]
}}"""


async def _discover_with_gemini(transcript, segments, archetype, focus, lo, hi) -> List[dict]:
    try:
        from google import genai
        from google.genai import types

        client = genai.Client()
        prompt = _build_prompt(transcript, segments, archetype, focus, lo, hi)
        response = await asyncio.to_thread(
            client.models.generate_content,
            model="gemini-2.5-flash",
            contents=prompt,
            config=types.GenerateContentConfig(response_mime_type="application/json"),
        )
        data = json.loads(response.text)
        return data.get("moments") or []
    except Exception:
        return []


async def _discover_with_openai(transcript, segments, archetype, focus, lo, hi, api_key: str) -> List[dict]:
    try:
        from openai import AsyncOpenAI
        client = AsyncOpenAI(api_key=api_key)
        prompt = _build_prompt(transcript, segments, archetype, focus, lo, hi)
        resp = await client.chat.completions.create(
            model="gpt-4o",
            messages=[{"role": "user", "content": prompt}],
            response_format={"type": "json_object"},
            max_tokens=2000,
        )
        data = json.loads(resp.choices[0].message.content)
        return data.get("moments") or []
    except Exception:
        return []
