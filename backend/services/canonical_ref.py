"""
Canonical reference-image prompts for Character & Prop Bible entities.

One clean, front-facing/establishing reference per entity, conditioned on the
brief's locale/casting + the bible style preset, so the generated reference is
regionally consistent from the start. The reference is then (for characters) fed
through character_profile.py to distill a locked text profile, and reused across
every storyboard beat via the composer's Face/Location Authority layers.

These are deliberately thin prompt builders — styling is delegated to the existing
style presets and the composer's locale block.
"""

from __future__ import annotations

from services.style_presets import get_preset
from services.broll_prompt_composer import _locale_casting_block


def _style_block(bible) -> str:
    return get_preset(getattr(bible, "style_preset", None) or "cinematic")


def _locale(brief) -> str:
    block = _locale_casting_block(brief)
    return block or ""


def canonical_character_prompt(char, bible, brief) -> str:
    """A character reference sheet: single subject, neutral, full face visible."""
    desc = (getattr(char, "description", None) or "").strip()
    parts = [
        f"[CHARACTER REFERENCE SHEET — {char.name}]",
        _locale(brief),
        (f"Subject: {desc}. " if desc else "")
        + "Single subject, centered, plain neutral studio background, even soft lighting, "
        "neutral relaxed expression, looking toward camera, head-and-shoulders to waist-up. "
        "Full face and hair clearly visible and unobstructed. This is a CASTING REFERENCE — "
        "one person only, no other people, no text overlays, no props in hand.",
        _style_block(bible),
        "Vertical 9:16, 1080×1920.",
    ]
    return "\n\n".join(p for p in parts if p and p.strip())


def canonical_location_prompt(loc, bible, brief) -> str:
    """An establishing reference of a place — no people."""
    desc = (getattr(loc, "description", None) or "").strip()
    env = (getattr(loc, "environment_desc", None) or "").strip()
    parts = [
        f"[LOCATION REFERENCE — {loc.name}]",
        _locale(brief),
        (f"{desc}. " if desc else "")
        + (f"Environment: {env}. " if env else "")
        + "Wide establishing shot of the empty location — NO people in frame, no text overlays. "
        "Clear, well-lit, representative view that defines how this place looks.",
        _style_block(bible),
        "Vertical 9:16, 1080×1920.",
    ]
    return "\n\n".join(p for p in parts if p and p.strip())


def canonical_prop_prompt(prop, bible) -> str:
    """A clean product/object reference on a neutral background."""
    desc = (getattr(prop, "description", None) or "").strip()
    parts = [
        f"[PROP REFERENCE — {prop.name}]",
        (f"{desc}. " if desc else "")
        + "Single object, centered on a clean neutral background, studio lighting that reveals "
        "material and form, no hands, no people, no text overlays. This is a product reference.",
        get_preset("product"),
        "Vertical 9:16, 1080×1920.",
    ]
    return "\n\n".join(p for p in parts if p and p.strip())
