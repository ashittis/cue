"""
Candidate pool (Pipeline B, v2 steps 1-2) — the single intermediate object both
input shapes converge on.

  - mine     one long file segmented into candidates (already enriched + scored
             by intelligence + selection);
  - assemble many clips, each clip IS a candidate (visual analysis per clip).

Everything downstream (selection, sequencing, insertion) operates on this pool.
"""

from __future__ import annotations

import asyncio
from typing import Optional

from services.clip_analysis import analyze_clip


def from_segments(segments: list[dict]) -> list[dict]:
    """Mine path: wrap already-analysed transcript segments as candidates."""
    pool: list[dict] = []
    for s in segments:
        if not isinstance(s, dict):
            continue
        dur = float(s.get("end", 0)) - float(s.get("start", 0))
        pool.append({
            **s,
            "source": "mine",
            "duration": round(max(0.0, dur), 3),
            "energy": s.get("energy", s.get("engagement_score", 0.5)),
        })
    return pool


async def from_clips(clip_specs: list[dict]) -> list[dict]:
    """Assemble path: analyse each clip concurrently and build candidates.
    clip_specs: list of {id, path, url}."""
    analyses = await asyncio.gather(*[analyze_clip(c["path"]) for c in clip_specs])
    pool: list[dict] = []
    for spec, a in zip(clip_specs, analyses):
        pool.append({
            "id": spec["id"],
            "source": "assemble",
            "clip_url": spec.get("url"),
            "clip_path": spec["path"],
            "start": 0.0,
            "end": a["duration"],
            "duration": a["duration"],
            "text": "",
            "segment_type": "clip",
            "ahash": a["ahash"],
            "motion": a["motion"],
            "brightness": a["brightness"],
            "color": a.get("color"),
            # Visual-energy proxies so the archetype scorer (selection.py) works
            # on clips with no transcript.
            "energy": a["motion"],
            "engagement_score": a["motion"],
            "semantic_density": 0.5,
        })
    return pool
