"""
Sound design (Pipeline B, v2 step 7) — the "risers and stuffs", gated by intensity.

  - risers / whooshes   ramp into punch-ins and transitions;
  - impacts / booms     land on hard cuts and emphasis words;
  - sub-drops           under the single strongest hook moment;
  - transition SFX      matched to the cut type.

Overdone SFX is the other big tell of a templated auto-editor, so intensity gates
how much fires: an educational explainer gets ~one riser per section and no booms;
an ad/hype reel runs hot. Returns a placement plan; the renderer mixes whichever
SFX asset files exist (graceful — no assets → plan only).
"""

from __future__ import annotations

from typing import Optional


def plan_sound(
    sequence: list[dict],
    transitions: list[dict],
    archetype: Optional[str],
    intensity: float,
) -> list[dict]:
    """Return a list of SFX events: {kind, at, asset, gain}."""
    events: list[dict] = []
    if not sequence:
        return events

    intensity = max(0.0, min(1.0, intensity))

    # Sub-drop under the strongest moment (the opener of an energy-arc, or the
    # highest-energy clip). Only when there's enough intensity to justify it.
    if intensity >= 0.4:
        strongest = max(sequence, key=lambda c: float(c.get("energy", 0) or 0))
        events.append({
            "kind": "sub_drop", "at": round(float(strongest.get("seq_start", 0)), 3),
            "asset": "sub_drop.wav", "gain": round(0.4 + 0.4 * intensity, 3),
        })

    # Transition SFX — risers into soft transitions, impacts on hard/beat cuts.
    # Density scales with intensity: low intensity fires on a fraction of cuts.
    every = 1 if intensity >= 0.7 else (2 if intensity >= 0.45 else 4)
    for i, t in enumerate(transitions or []):
        if intensity < 0.25:
            break  # restrained: no transition SFX at all
        if i % every != 0:
            continue
        if t["type"] in ("whip", "crossfade", "dissolve"):
            events.append({"kind": "riser", "at": round(_cut_time(sequence, t), 3),
                           "asset": "riser.wav", "gain": round(0.3 + 0.3 * intensity, 3)})
        elif t["type"] in ("hard", "beat", "match"):
            events.append({"kind": "impact", "at": round(_cut_time(sequence, t), 3),
                           "asset": "impact.wav", "gain": round(0.35 + 0.35 * intensity, 3)})

    return events


def _cut_time(sequence: list[dict], transition: dict) -> float:
    """Timeline position of a cut (the start of the incoming clip)."""
    to_id = transition.get("to")
    for c in sequence:
        if c.get("id") == to_id:
            return float(c.get("seq_start", 0) or 0)
    return 0.0


def summarize(events: list[dict]) -> dict:
    counts: dict[str, int] = {}
    for e in events:
        counts[e["kind"]] = counts.get(e["kind"], 0) + 1
    return counts
