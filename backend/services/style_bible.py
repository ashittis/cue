"""
Style Bible (Pipeline A, v2 step 2) — propose a coherent visual design system
(colour grade, lighting, lens, mood, art direction) from the brief's locale and
archetype, BEFORE any image is generated. Locked into the ProjectBible and reused
so every shot matches.

Heuristic locale→look mapping (deterministic, no provider needed); the result can
be edited by the user in the Bible UI. The b-roll composer's [LOCALE & CASTING]
layer reads the brief directly, so locale always influences generation even if the
Style Bible is never explicitly generated.
"""

from __future__ import annotations

from typing import Optional

from services import archetypes

# (keyword substrings, style proposal). First match wins; merged over archetype default.
_LOCALE_LOOKS: list[tuple[list[str], dict]] = [
    (["south india", "tamil", "telugu", "kerala", "madurai", "small town", "small-town"], {
        "palette_intent": "warm Kodak film grade, golden amber and deep greens",
        "mood": "nostalgic, intimate, sun-warmed",
        "lighting": "golden-hour and practical tungsten, soft haze",
        "style_preset": "cinematic",
    }),
    (["gulf", "dubai", "uae", "abu dhabi", "riyadh", "fintech"], {
        "palette_intent": "cool teal and brushed steel, clean high-key",
        "mood": "modern, premium, crisp",
        "lighting": "even soft daylight, glass reflections",
        "style_preset": "editorial",
    }),
    (["japan", "tokyo", "osaka", "seoul", "korea"], {
        "palette_intent": "neon magenta and cyan over wet asphalt",
        "mood": "urban night energy",
        "lighting": "neon practicals, mixed colour temperature",
        "style_preset": "cinematic",
    }),
    (["us", "usa", "american", "metro", "new york", "la", "california"], {
        "palette_intent": "clean neutral with a single brand accent",
        "mood": "aspirational, polished",
        "lighting": "soft key with controlled contrast",
        "style_preset": "lifestyle",
    }),
]


def propose_style(brief, archetype: Optional[str] = None) -> dict:
    """Return a style proposal dict for the brief's locale + archetype."""
    a = archetypes.get_archetype(archetype or (getattr(brief, "archetype", None)))
    proposal = {
        "style_preset": a.get("style_preset", "cinematic"),
        "palette_intent": None,
        "mood": None,
        "lighting": None,
        "tone": a.get("default_pacing"),
    }

    locale_text = ""
    if brief is not None:
        aud = getattr(brief, "audience", None) or {}
        locale_text = " ".join(
            str(aud.get(k) or "") for k in ("locale", "region", "audience")
        ).lower()

    for keywords, look in _LOCALE_LOOKS:
        if any(k in locale_text for k in keywords):
            proposal.update({k: v for k, v in look.items() if v})
            break

    return proposal


def apply_to_bible(bible, proposal: dict) -> None:
    """Write a style proposal onto a ProjectBible (only fills empty fields unless
    overwrite implied by a non-null proposal value)."""
    if proposal.get("style_preset"):
        bible.style_preset = proposal["style_preset"]
    if proposal.get("palette_intent"):
        bible.palette_intent = proposal["palette_intent"]
    if proposal.get("mood"):
        bible.mood = proposal["mood"]
    if proposal.get("tone") and not bible.tone:
        bible.tone = proposal["tone"]
