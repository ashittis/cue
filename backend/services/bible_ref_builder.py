"""
Character reference resolution for b-roll generation.
Adapted from Board21's character_ref_builder.py — simplified for Cue's flat ProjectBible.

Key pattern: [VISIBLE: Name1, Name2] tag at prompt start scopes which characters'
reference photos get attached to the generation call. Without the tag, falls back
to name-scanning the prompt text. Never attaches refs for absent characters.
"""

import re
from typing import Dict, List, Optional

from models.project import ProjectBible

_VISIBLE_TAG_RE = re.compile(r'^\s*\[VISIBLE:\s*([^\]]+)\]', re.IGNORECASE)


def extract_visible_characters(prompt: str) -> Optional[List[str]]:
    """Extract names from a [VISIBLE: Name1, Name2] tag at the start of a prompt.
    Returns None if no tag (backward compat). Returns [] for [VISIBLE: NONE]."""
    m = _VISIBLE_TAG_RE.match(prompt)
    if not m:
        return None
    raw = m.group(1).strip()
    if raw.upper() == "NONE":
        return []
    return [name.strip() for name in raw.split(",") if name.strip()]


def _names_match(a: str, b: str) -> bool:
    return a.strip().lower() == b.strip().lower()


def _photo_paths_for_character(char) -> List[str]:
    photos = getattr(char, "photos", []) or []
    primary = [p.storage_path for p in photos if p.is_primary]
    others = [p.storage_path for p in photos if not p.is_primary]
    return primary + others


def build_character_ref_map(bible: ProjectBible, prompt: str) -> Dict[str, List[str]]:
    """Return {character_name: [photo_path, ...]} for characters visible in this prompt.

    Tier 1: [VISIBLE:] tag present — use only declared characters.
    Tier 2: Name-scan the prompt text.
    Never returns refs for characters not present (prevents face leakage).
    """
    chars = getattr(bible, "characters", []) or []
    if not chars:
        return {}

    visible = extract_visible_characters(prompt)
    if visible is not None:
        ref_map: Dict[str, List[str]] = {}
        for name in visible:
            char = next((c for c in chars if _names_match(c.name, name)), None)
            if char:
                paths = _photo_paths_for_character(char)
                if paths:
                    ref_map[char.name] = paths
        return ref_map

    # Tier 2: name scan
    prompt_lower = prompt.lower()
    ref_map = {}
    for char in chars:
        if char.name.lower() in prompt_lower:
            paths = _photo_paths_for_character(char)
            if paths:
                ref_map[char.name] = paths
    return ref_map


def ref_map_from_names(bible: ProjectBible, names: List[str]) -> Dict[str, List[str]]:
    """Build a character ref map from an EXPLICIT name list (e.g. a per-beat
    visibility mapping), instead of substring-scanning prompt text.

    Unlike build_character_ref_map, characters with no photos are still included
    (with an empty path list) so the composer emits their Face Authority text block
    even before a reference image exists — the canonical-text-profile mechanism.
    """
    chars = getattr(bible, "characters", []) or []
    ref_map: Dict[str, List[str]] = {}
    for name in names:
        char = next((c for c in chars if _names_match(c.name, name)), None)
        if char:
            ref_map[char.name] = _photo_paths_for_character(char)
    return ref_map


def location_map_from_names(bible: ProjectBible, names: List[str]) -> Dict[str, str]:
    """Build a location ref map from an explicit name list. Locations with no photo
    map to "" so the composer still emits their Location Authority text block."""
    locations = getattr(bible, "locations", []) or []
    loc_map: Dict[str, str] = {}
    for name in names:
        loc = next((l for l in locations if _names_match(l.name, name)), None)
        if loc:
            photos = getattr(loc, "photos", []) or []
            loc_map[loc.name] = photos[0].storage_path if photos else ""
    return loc_map


def build_location_ref_map(bible: ProjectBible, prompt: str) -> Dict[str, str]:
    """Return {location_name: first_photo_path} for locations mentioned in prompt."""
    locations = getattr(bible, "locations", []) or []
    if not locations:
        return {}

    prompt_lower = prompt.lower()
    loc_map: Dict[str, str] = {}
    for loc in locations:
        if loc.name.lower() in prompt_lower:
            photos = getattr(loc, "photos", []) or []
            if photos:
                loc_map[loc.name] = photos[0].storage_path
    return loc_map


def build_character_profiles_for_qc(
    bible: ProjectBible, character_ref_map: Dict[str, List[str]]
) -> Dict[str, dict]:
    """Build profile dicts for Vision QC, keyed by name."""
    chars = getattr(bible, "characters", []) or []
    profiles: Dict[str, dict] = {}
    for char in chars:
        if char.name not in character_ref_map:
            continue
        profile = char.profile or {}
        profiles[char.name] = {
            "apparent_age": profile.get("apparent_age"),
            "forbidden_attire": profile.get("forbidden_attire", []),
            "description": char.description or "",
        }
    return profiles


async def build_bible_context(bible: ProjectBible) -> dict:
    """Build a flat context dict for legacy callers."""
    ctx: dict = {}

    if bible.style_preset:
        ctx["style"] = bible.style_preset
    if bible.palette_intent:
        ctx["palette"] = bible.palette_intent
    if bible.mood:
        ctx["mood"] = bible.mood
    if bible.tone:
        ctx["tone"] = bible.tone
    if bible.avoid:
        ctx["avoid"] = bible.avoid

    chars = []
    for char in getattr(bible, "characters", []):
        c = {"name": char.name, "description": char.description}
        profile = char.profile or {}
        if profile:
            parts = []
            if profile.get("gender"):
                parts.append(profile["gender"])
            if profile.get("apparent_age"):
                parts.append(f"age {profile['apparent_age']}")
            if profile.get("hair"):
                parts.append(f"{profile['hair']} hair")
            if profile.get("skin_tone"):
                parts.append(f"{profile['skin_tone']} skin")
            if profile.get("distinctive_features"):
                parts.append(", ".join(profile["distinctive_features"][:2]))
            c["profile_summary"] = ", ".join(parts)
        primary = next((p for p in char.photos if p.is_primary), None) if char.photos else None
        if primary:
            c["reference_photo"] = primary.storage_path
        chars.append(c)
    if chars:
        ctx["characters"] = chars

    return ctx
