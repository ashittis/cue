"""
Sequencing (Pipeline B, v2 step 4) — order the selected candidates into an arc
rather than dumping them in upload order.

  - energy arc      open strong, vary intensity, build to a peak, resolve;
  - visual variety  never place two visually-similar shots back to back
                    (aHash hamming distance from clip_analysis);
  - continuity      chronological where the footage tells a story (mine path);
  - beat-driven     when beats are available, flag cuts to land on them (the
                    actual trimming is applied at render time, P4).

Pure Python; no heavy deps.
"""

from __future__ import annotations

import math
from typing import Optional

from services.clip_analysis import clip_similarity

# archetypes that read as a continuous narrative → keep chronological continuity
_CONTINUITY = {"educational", "testimonial", "podcast_clip"}
_SIMILARITY_GATE = 0.82  # adjacent shots above this are "too similar"


def _arc_target(frac: float) -> float:
    """Desired energy at position `frac` (0..1): strong open, dip, peak ~80%, resolve."""
    # rises to a late peak then resolves
    return 0.5 + 0.4 * math.sin(math.pi * min(1.0, frac / 0.8))


def _energy(c: dict) -> float:
    return float(c.get("energy", c.get("engagement_score", 0.5)) or 0.5)


def _energy_arc(cands: list[dict]) -> list[dict]:
    """Greedy ordering: open on the strongest shot, then at each step pick the
    candidate whose energy best matches the arc while avoiding visual similarity
    to the previous shot."""
    remaining = sorted(cands, key=_energy, reverse=True)
    seq = [remaining.pop(0)]
    n = len(cands)
    while remaining:
        prev = seq[-1]
        frac = len(seq) / n
        target = _arc_target(frac)

        def cost(c: dict) -> float:
            sim = clip_similarity(prev, c)
            e_dist = abs(_energy(c) - target)
            variety_penalty = 1.5 * max(0.0, sim - _SIMILARITY_GATE)
            return e_dist + variety_penalty

        remaining.sort(key=cost)
        seq.append(remaining.pop(0))
    return seq


def _adjacent_similarity(seq: list[dict]) -> list[float]:
    return [round(clip_similarity(seq[i], seq[i + 1]), 3) for i in range(len(seq) - 1)]


def order(
    candidates: list[dict],
    archetype: Optional[str],
    source_mode: str = "assemble",
    beats: Optional[list[float]] = None,
) -> tuple[list[dict], dict]:
    """Return (ordered_candidates, meta)."""
    if not candidates:
        return [], {"strategy": "empty"}

    key = (archetype or "").lower()
    if source_mode == "mine" or key in _CONTINUITY:
        # Continuity: chronological by source timestamp.
        seq = sorted(candidates, key=lambda c: float(c.get("start", 0)))
        strategy = "continuity"
    else:
        seq = _energy_arc(candidates)
        strategy = "energy_arc"

    # Re-time the ordered sequence onto a fresh 0-based timeline + flag beat hits.
    t = 0.0
    beat_set = sorted(beats) if beats else []
    for c in seq:
        dur = float(c.get("duration", 0) or 0)
        c["seq_start"] = round(t, 3)
        c["seq_end"] = round(t + dur, 3)
        if beat_set:
            nearest = min(beat_set, key=lambda b: abs(b - t))
            c["on_beat"] = abs(nearest - t) < 0.12
        t += dur

    meta = {
        "strategy": strategy,
        "order": [c.get("id") for c in seq],
        "adjacent_similarity": _adjacent_similarity(seq),
        "total_duration": round(t, 2),
        "beat_driven": bool(beat_set),
    }
    return seq, meta
