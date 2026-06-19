"""
Transition selection (Pipeline B, v2 step 5) — pick a transition per cut instead
of slapping one style everywhere, gated by the archetype's intensity dial.

  - hard cut    the default, most cuts;
  - match cut   when two adjacent clips are visually similar (composition/subject);
  - whip/slide  when there's strong directional motion — disguises the cut, adds energy;
  - crossfade   for tonal/time shifts, slower or emotional beats;
  - beat cut    fired exactly on a beat.

Overdone transitions are the #1 tell of a templated auto-editor, so the intensity
gate keeps it tasteful: a hype/ad reel leans on whips + beat cuts; a cinematic or
educational piece is mostly hard cuts with the occasional dissolve.
"""

from __future__ import annotations

from typing import Optional

from services.clip_analysis import clip_similarity

_MATCH_GATE = 0.78      # above this, adjacent shots are similar enough to "match cut"
_HIGH_MOTION = 0.04     # motion score above this reads as strong directional motion

# Each transition maps to an ffmpeg xfade name + a base duration (seconds).
# "hard"/"match"/"beat" use a near-instant fade so the xfade chain stays uniform.
PRESETS = {
    "hard":      {"xfade": "fade",       "duration": 0.05},
    "match":     {"xfade": "fade",       "duration": 0.05},
    "beat":      {"xfade": "fade",       "duration": 0.06},
    "whip":      {"xfade": "slideleft",  "duration": 0.22},
    "crossfade": {"xfade": "fade",       "duration": 0.40},
    "dissolve":  {"xfade": "dissolve",   "duration": 0.55},
}


def _choose(sim: float, motion: float, on_beat: bool, intensity: float) -> str:
    """Pick a transition kind from the cut's signals + the intensity dial."""
    # Visually matched shots → a match cut reads best regardless of intensity.
    if sim >= _MATCH_GATE:
        return "match"

    if intensity < 0.3:
        # Restrained: almost all hard cuts; a dissolve only on calm, low-motion shifts.
        return "dissolve" if motion < 0.01 else "hard"

    if intensity < 0.6:
        # Medium: hard by default, crossfade on calmer moments, beat cut on beats.
        if on_beat:
            return "beat"
        return "crossfade" if motion < 0.015 else "hard"

    # Hot (ad / hype): whips on motion, beat cuts on beats, else hard.
    if motion >= _HIGH_MOTION:
        return "whip"
    if on_beat:
        return "beat"
    return "hard"


def plan_transitions(
    sequence: list[dict],
    archetype: Optional[str],
    intensity: float,
    beats: Optional[list[float]] = None,
) -> list[dict]:
    """One decision per cut between adjacent clips in the ordered sequence."""
    decisions: list[dict] = []
    for i in range(len(sequence) - 1):
        a, b = sequence[i], sequence[i + 1]
        sim = clip_similarity(a, b)
        motion = max(float(a.get("motion", 0) or 0), float(b.get("motion", 0) or 0))
        on_beat = bool(b.get("on_beat"))
        kind = _choose(sim, motion, on_beat, intensity)
        preset = PRESETS[kind]
        decisions.append({
            "from": a.get("id"),
            "to": b.get("id"),
            "type": kind,
            "xfade": preset["xfade"],
            "duration": preset["duration"],
            "on_beat": on_beat,
            "similarity": round(sim, 3),
        })
    return decisions


def summarize(decisions: list[dict]) -> dict:
    """Counts per transition type — used to show the intensity gate is working."""
    counts: dict[str, int] = {}
    for d in decisions:
        counts[d["type"]] = counts.get(d["type"], 0) + 1
    return counts
