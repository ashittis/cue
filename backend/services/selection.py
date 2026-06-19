"""
Segment scoring + selection (Pipeline B).

intelligence.analyse_segments only ENRICHES segments; it never ranks them. This
module adds the missing ranking layer: it turns an archetype's scoring_weights
into a per-segment score, then selects the subset that best fits the target
duration and the archetype's structure. This is what makes the SAME footage cut
differently per archetype — an ad keeps the product/offer/cta beats, a podcast
clip keeps the dense self-contained moment.
"""

from __future__ import annotations

from typing import Optional

from services import archetypes

_POSITIVE_EMOTIONS = {
    "excited", "urgent", "humorous", "emotional", "surprised", "inspired", "happy",
}
_PRODUCT_BEATS = {"solution", "offer", "proof", "brand", "product"}


def _norm(x, default: float = 0.5) -> float:
    try:
        return max(0.0, min(1.0, float(x)))
    except (TypeError, ValueError):
        return default


def _duration(seg: dict) -> float:
    try:
        return max(0.0, float(seg.get("end", 0)) - float(seg.get("start", 0)))
    except (TypeError, ValueError):
        return 0.0


def _signal(seg: dict, name: str, archetype_key: Optional[str]) -> float:
    """Derive a 0..1 value for a named scoring signal from a segment's fields,
    with graceful fallbacks for signals not yet computed (e.g. beat_match)."""
    seg_type = (seg.get("segment_type") or seg.get("type") or "").lower()
    struct = archetypes.structure(archetype_key)

    if name == "engagement":
        return _norm(seg.get("engagement_score"))
    if name == "semantic_density":
        return _norm(seg.get("semantic_density"))
    if name == "energy":
        return _norm(seg.get("energy"), default=_norm(seg.get("engagement_score")))
    if name == "emotion":
        return 1.0 if (seg.get("emotion") or "").lower() in _POSITIVE_EMOTIONS else 0.4
    if name == "structure_match":
        if seg_type in struct:
            return 1.0
        return 0.0 if seg_type == "filler" else 0.35
    if name == "product_moment":
        return 1.0 if seg_type in _PRODUCT_BEATS else 0.4
    if name == "self_contained":
        length_bonus = min(1.0, _duration(seg) / 20.0)  # ~20s reads as a full idea
        return 0.5 * _norm(seg.get("semantic_density")) + 0.5 * length_bonus
    if name == "claim_strength":
        return 1.0 if seg_type in {"claim", "proof"} else _norm(seg.get("engagement_score"))
    if name == "beat_match":
        return 0.5  # neutral until real beat detection (P3/P4)
    return 0.5


def score_segment(seg: dict, weights: dict, archetype_key: Optional[str]) -> float:
    """Weighted average of the archetype's signals, normalised to 0..1."""
    if not weights:
        return _norm(seg.get("engagement_score"))
    total_w = sum(weights.values()) or 1.0
    s = sum(w * _signal(seg, name, archetype_key) for name, w in weights.items())
    return round(s / total_w, 4)


def annotate_and_select(
    segments: list[dict],
    archetype_key: Optional[str],
    target_duration: Optional[float] = None,
) -> tuple[list[dict], dict]:
    """Annotate every segment with `selection_score` and pick the keepers for the
    archetype + target duration. Returns (annotated_segments, selection_meta)."""
    weights = archetypes.scoring_weights(archetype_key)

    scored: list[dict] = []
    for seg in segments:
        if not isinstance(seg, dict):
            scored.append(seg)
            continue
        sc = score_segment(seg, weights, archetype_key)
        scored.append({**seg, "selection_score": sc})

    if not target_duration:
        lo, hi = archetypes.get_archetype(archetype_key).get("duration_range", [30, 60])
        target_duration = (lo + hi) / 2

    # Greedy by score, drop fillers, fill until we reach the target duration.
    candidates = [s for s in scored if isinstance(s, dict)
                  and (s.get("segment_type") or s.get("type") or "").lower() != "filler"]
    ranked = sorted(candidates, key=lambda s: s.get("selection_score", 0), reverse=True)

    selected: list[dict] = []
    dur = 0.0
    for s in ranked:
        if dur >= target_duration and selected:
            break
        selected.append(s)
        dur += _duration(s)

    selected_sorted = sorted(selected, key=lambda s: float(s.get("start", 0)))
    meta = {
        "archetype": archetype_key,
        "structure": archetypes.structure(archetype_key),
        "target_duration": round(float(target_duration), 2),
        "selected_duration": round(dur, 2),
        "selected_ids": [s.get("id") for s in selected_sorted],
        "scores": {str(s.get("id")): s.get("selection_score") for s in scored if isinstance(s, dict)},
    }
    return scored, meta
