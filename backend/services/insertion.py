"""
Insertion intelligence (Pipeline B, v2 step 6 — mainly the *mine* path).

For each segment with a b-roll opportunity, decide original-footage vs insert.
If insert: FIRST try to retrieve a matching asset from the repurpose library /
stock (keyword overlap on label+tags), ELSE fall back to generating one. Each
insert is placed at the opportunity timestamp, Ken-Burns'd, sized to the safe zone.
"""

from __future__ import annotations

import re
from typing import Optional

_STOP = {"the", "and", "for", "with", "that", "this", "your", "you", "are", "was",
         "have", "from", "their", "they", "what", "when", "into", "over", "a", "an"}


def _keywords(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z']+", (text or "").lower())
            if len(w) > 3 and w not in _STOP}


def match_asset(concept: str, assets: list[dict]) -> Optional[dict]:
    """Best library asset for a spoken concept by keyword overlap (label + tags)."""
    kws = _keywords(concept)
    if not kws:
        return None
    best, best_score = None, 0
    for a in assets:
        atext = f"{a.get('label', '')} {a.get('tags', '') or ''}"
        overlap = len(kws & _keywords(atext))
        if overlap > best_score:
            best, best_score = a, overlap
    return best if best_score > 0 else None


def plan_inserts(
    segments: list[dict],
    assets: list[dict],
    archetype: Optional[str] = None,
    allow_generate: bool = True,
) -> list[dict]:
    """Return an insert plan: one decision per b-roll opportunity.
    Each decision: {segment_id, timestamp, source: retrieve|generate, asset_url?,
    concept, ken_burns, safe_zone, track, overwrite}.

    `track`/`overwrite` express the L-cut rule for the EDL builder: an insert is a
    VIDEO-ONLY cutaway placed on the v2 track, overwriting the picture for its
    duration while the dialogue audio underneath (a1) keeps playing untouched — so
    filling a mid-dialogue gap never chops the audio."""
    decisions: list[dict] = []
    for seg in segments or []:
        if not isinstance(seg, dict):
            continue
        opps = seg.get("broll_opportunities") or []
        for opp in opps:
            concept = (opp.get("concept") or opp.get("suggested_prompt") or seg.get("text", ""))[:200]
            ts = opp.get("timestamp_start", seg.get("start", 0))
            # Carry the b-roll's own clip length when known, else leave None (the
            # EDL builder defaults a cutaway length).
            duration = opp.get("timestamp_end")
            if duration is not None:
                duration = max(0.0, float(duration) - float(ts))
            asset = match_asset(concept, assets)
            if asset:
                decisions.append({
                    "segment_id": seg.get("id"),
                    "timestamp": ts,
                    "duration": duration,
                    "source": "retrieve",
                    "asset_id": str(asset.get("id")),
                    "asset_url": asset.get("storage_path"),
                    "concept": concept,
                    "ken_burns": True,
                    "safe_zone": "9:16",
                    "track": "v2",
                    "overwrite": "video_only",
                })
            elif allow_generate:
                decisions.append({
                    "segment_id": seg.get("id"),
                    "timestamp": ts,
                    "duration": duration,
                    "source": "generate",
                    "asset_url": opp.get("generated_url"),
                    "concept": concept,
                    "ken_burns": True,
                    "safe_zone": "9:16",
                    "track": "v2",
                    "overwrite": "video_only",
                })
            # else: keep original footage (no decision recorded)
    return decisions
