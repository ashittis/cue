"""
Music selection (Pipeline B, v2 step 8) — pick a music bed that matches the
content's mood, beat-aligned and ready to be auto-ducked under speech.

A true CLAP audio-text match needs torch (not installed, would block the loop),
so we approximate: the archetype sets a default music register, and the content's
dominant emotion nudges it. The register resolves to a library file via
archetypes.resolve_music_filename. Returns a plan; the renderer mixes the file if
it exists, else proceeds music-free (graceful).
"""

from __future__ import annotations

import os
from typing import Optional

from services import archetypes

# dominant emotion → music register override (else archetype default)
_EMOTION_REGISTER = {
    "excited": "driving", "urgent": "driving", "hype": "driving",
    "humorous": "light_bed", "calm": "subtle_bed", "sad": "minimal",
    "emotional": "narrative", "inspired": "narrative",
}


def dominant_emotion(segments: list[dict]) -> Optional[str]:
    counts: dict[str, int] = {}
    for s in segments or []:
        if isinstance(s, dict) and s.get("emotion"):
            e = str(s["emotion"]).lower()
            counts[e] = counts.get(e, 0) + 1
    return max(counts, key=counts.get) if counts else None


def select_music(
    archetype: Optional[str],
    segments: Optional[list[dict]] = None,
    intensity: float = 0.5,
    beats: Optional[list[float]] = None,
    upload_dir: Optional[str] = None,
) -> dict:
    """Return {register, file, mood, beat_align, duck}."""
    a = archetypes.get_archetype(archetype)
    register = a.get("music_register", "mood")
    mood = dominant_emotion(segments) if segments else None
    if mood and mood in _EMOTION_REGISTER:
        register = _EMOTION_REGISTER[mood]

    fname = archetypes.resolve_music_filename(register)
    file_path = None
    file_url = None
    if fname and upload_dir:
        cand = os.path.join(upload_dir, "music", fname)
        if os.path.exists(cand):
            file_path = cand
            file_url = f"/uploads/music/{fname}"

    return {
        "register": register,
        "mood": mood,
        "file": file_path,
        "file_url": file_url,
        "beat_align": bool(beats),
        # Higher intensity → louder bed; speech-bearing content always ducks.
        "duck": True,
        "bed_volume": round(0.18 + 0.22 * max(0.0, min(1.0, intensity)), 3),
    }
