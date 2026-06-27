"""
6-layer b-roll prompt composer for Cue.
Adapted from Board21's nool_prompt_composer.py — flattened for short-form video.

Layer order:
  1. VISIBLE scope tag  ([VISIBLE: Name1, Name2] or [VISIBLE: NONE])
  2. Campaign context   (Bible style / palette / mood / tone)
  3. Face Authority     (one block per visible character, with photo reference)
  4. Location Authority (one block per matched location)
  5. Scene brief        (segment type + transcript excerpt + opportunity description)
  5b. Visual decision   (blocking / framing rules per segment type)
  6. Negative constraints (Bible.avoid + per-type clichés)
  Final. Style block    (from style_presets.py)

Returns (prompt_text, reference_image_paths) where reference_image_paths are
character reference photos to pass as inputs to the image generation call.
"""

from __future__ import annotations

import logging
from typing import List, Optional, Tuple

from models.project import ProjectBible
from services import archetypes
from services.style_presets import get_preset
from services.bible_ref_builder import (
    build_character_ref_map, build_location_ref_map,
    ref_map_from_names, location_map_from_names,
)

logger = logging.getLogger(__name__)

COMPOSER_VERSION = 1

_SEGMENT_BLOCKING: dict = {
    "hook":   "Subject isolation, tight frame, urgency implied in composition",
    "cta":    "Direct address — subject clearly directed toward camera or action",
    "story":  "Environmental context, subject in motion or mid-action within scene",
    "bridge": "Transitional framing, movement or scene shift implied",
    "broll":  "Environmental establishing or detail insert as suits description",
}

_SEGMENT_FRAMING: dict = {
    "hook":   "Close-up to medium, 3/4 angle, shallow depth of field on subject",
    "cta":    "Medium, eye-level or slight downward, clean uncluttered background",
    "story":  "Medium-wide to wide, revealing environment and subject action",
    "bridge": "Wide to medium, editorial feel, motion blur acceptable",
    "broll":  "Insert or wide depending on described subject matter",
}

_SEGMENT_CLICHES: dict = {
    "hook":   "talking-head lecture pose; stock-photo smile; hand-on-chin thinking cliche",
    "cta":    "pointing at camera; thumbs up; over-excited expression",
    "story":  "posed candid; fake candid with obvious eye contact to camera",
    "bridge": "calendar flip; clock hands; cheesy transition wipe",
    "broll":  "generic drone city shot; empty desk; laptop and coffee stock photo",
}


def _face_authority_block(
    char_name: str,
    profile: dict,
    description: str,
    reference_attached: bool = False,
) -> str:
    lines = [f"[FACE AUTHORITY — {char_name} — PRIORITY 1 — FACE & HAIR ONLY]"]
    desc_parts: List[str] = []
    if profile.get("gender"):
        desc_parts.append(profile["gender"])
    if profile.get("apparent_age"):
        desc_parts.append(f"age {profile['apparent_age']}")
    if profile.get("hair"):
        desc_parts.append(f"{profile['hair']} hair")
    if profile.get("skin_tone"):
        desc_parts.append(f"{profile['skin_tone']} skin")
    if profile.get("distinctive_features"):
        feats = profile["distinctive_features"]
        if isinstance(feats, list):
            desc_parts.extend(feats[:2])
        elif feats:
            desc_parts.append(str(feats))
    if desc_parts:
        lines.append(", ".join(desc_parts))
    elif description:
        lines.append(description[:200])
    # Only claim an attached photo when one is actually fed to the generator —
    # otherwise the description above IS the authority (canonical-profile mechanism).
    if reference_attached:
        lines.append("Reference photo attached — match face and hair exactly, do not alter.")
    else:
        lines.append("Keep this exact face and hair consistent across every shot — do not alter.")
    return "\n".join(lines)


def _location_authority_block(
    loc_name: str,
    description: Optional[str],
    environment_desc: Optional[str],
) -> str:
    lines = [f"[LOCATION AUTHORITY — {loc_name} — PRIORITY 2]"]
    if description:
        lines.append(description[:200])
    if environment_desc:
        lines.append(f"Environment: {environment_desc[:200]}")
    return "\n".join(lines)


def _locale_casting_block(brief) -> Optional[str]:
    """v2 locale/casting — make generated people and places read as locally
    authentic for the target market instead of generic Western stock."""
    if brief is None:
        return None
    aud = getattr(brief, "audience", None) or {}
    cast = getattr(brief, "casting", None) or {}
    lines: List[str] = []
    region = aud.get("region") or aud.get("locale")
    if region:
        lines.append(f"Region / cultural setting: {region}")
    cast_bits = [f"{k.replace('_', ' ')}: {cast[k]}"
                 for k in ("apparent_age", "regional_appearance", "wardrobe") if cast.get(k)]
    if cast_bits:
        lines.append("Casting — " + "; ".join(cast_bits))
    world_bits = [f"{k}: {cast[k]}"
                  for k in ("settings", "signage", "vehicles", "food", "architecture") if cast.get(k)]
    if world_bits:
        lines.append("World — " + "; ".join(world_bits))
    if not lines:
        return None
    return ("[LOCALE & CASTING]\n" + "\n".join(lines)
            + "\nGenerate locally authentic people and places for this market — not generic Western stock.")


async def compose_broll_prompt(
    segment: dict,
    opportunity: dict,
    bible: Optional[ProjectBible],
    brief=None,
    visible_characters: Optional[List[str]] = None,
    visible_locations: Optional[List[str]] = None,
) -> Tuple[str, List[str]]:
    """
    Build the full 6-layer b-roll prompt for a single opportunity.

    Args:
        segment: Transcript segment — keys: text, type, start, end, score
        opportunity: B-roll opportunity — keys: description, suggested_prompt, visual_notes
        bible: ProjectBible with .characters and .locations loaded (may be None)
        visible_characters: Explicit per-beat character names. When provided, scope
            comes from this list (exact match) instead of substring-scanning the
            prompt text — avoids face leakage for short/common names. Pipeline A
            passes this from the stored per-beat cast map.
        visible_locations: Explicit per-beat location names (same rationale).

    Returns:
        (prompt_text, reference_image_paths)
    """
    seg_type = (segment.get("segment_type") or segment.get("type") or "broll").lower()
    # Map the canonical beat (e.g. "offer", "problem") to a framing bucket the
    # blocking/framing/cliché tables understand (hook|cta|story|bridge|broll).
    framing_key = archetypes.beat_to_framing(seg_type)
    seg_text = (segment.get("text") or "")[:200]
    opp_desc = (opportunity.get("concept") or opportunity.get("description") or "").strip()
    opp_prompt = (opportunity.get("suggested_prompt") or opp_desc).strip()
    opp_notes = (opportunity.get("visual_notes") or "").strip()

    reference_image_paths: List[str] = []
    blocks: List[str] = []

    # Resolve which characters/locations are in this shot. Prefer an explicit
    # per-beat list (exact match, no leakage); otherwise substring-scan the text.
    character_ref_map: dict = {}
    location_ref_map: dict = {}
    if bible:
        if visible_characters is not None:
            character_ref_map = ref_map_from_names(bible, visible_characters)
        else:
            combined = f"{opp_prompt} {opp_desc} {seg_text}"
            character_ref_map = build_character_ref_map(bible, combined)
        if visible_locations is not None:
            location_ref_map = location_map_from_names(bible, visible_locations)
        else:
            combined = f"{opp_prompt} {opp_desc} {seg_text}"
            location_ref_map = build_location_ref_map(bible, combined)

    # ── Layer 1: VISIBLE scope ────────────────────────────────────────────────
    if character_ref_map:
        names = ", ".join(character_ref_map.keys())
        blocks.append(f"[VISIBLE: {names}]")
    else:
        blocks.append("[VISIBLE: NONE]")

    # ── Layer 2: Campaign context ─────────────────────────────────────────────
    if bible:
        ctx_lines = ["[CAMPAIGN CONTEXT]"]
        if bible.style_preset:
            ctx_lines.append(f"Style preset: {bible.style_preset}")
        if bible.palette_intent:
            ctx_lines.append(f"Palette: {bible.palette_intent}")
        if bible.mood:
            ctx_lines.append(f"Mood: {bible.mood}")
        if bible.tone:
            ctx_lines.append(f"Tone: {bible.tone}")
        if len(ctx_lines) > 1:
            blocks.append("\n".join(ctx_lines))

    # ── Layer 2b: Locale & casting (v2) ───────────────────────────────────────
    locale_block = _locale_casting_block(brief)
    if locale_block:
        blocks.append(locale_block)

    # ── Layer 3: Face Authority (one block per visible character) ─────────────
    if bible and character_ref_map:
        from utils.config import settings
        ref_mode_on = (settings.REFERENCE_IMAGE_MODE or "off") != "off"
        char_by_name = {c.name: c for c in (getattr(bible, "characters", []) or [])}
        for char_name, photo_paths in character_ref_map.items():
            char = char_by_name.get(char_name)
            attached = bool(photo_paths) and ref_mode_on
            if char:
                blocks.append(
                    _face_authority_block(
                        char_name, char.profile or {}, char.description or "",
                        reference_attached=attached,
                    )
                )
                # Only pass the photo to the generator when ref-conditioning is on;
                # the text-only path ignores reference_image_paths anyway.
                if photo_paths and ref_mode_on:
                    reference_image_paths.append(photo_paths[0])
            logger.info(
                "[broll_composer] Face Authority: %s → %d photo(s)", char_name, len(photo_paths)
            )

    # ── Layer 4: Location Authority ───────────────────────────────────────────
    if bible and location_ref_map:
        loc_by_name = {loc.name: loc for loc in (getattr(bible, "locations", []) or [])}
        for loc_name in location_ref_map:
            loc = loc_by_name.get(loc_name)
            if loc:
                blocks.append(
                    _location_authority_block(
                        loc_name, loc.description, loc.environment_desc
                    )
                )

    # ── Layer 5: Scene brief ──────────────────────────────────────────────────
    brief_lines = [f"[SCENE BRIEF — {seg_type.upper()}]"]
    if seg_text:
        brief_lines.append(f'"{seg_text}"')
    if opp_desc:
        brief_lines.append(f"B-roll direction: {opp_desc}")
    if opp_notes:
        brief_lines.append(f"Visual notes: {opp_notes}")
    if opp_prompt and opp_prompt != opp_desc:
        brief_lines.append(f"Base prompt: {opp_prompt}")
    blocks.append("\n".join(brief_lines))

    # ── Layer 5b: Visual decision ─────────────────────────────────────────────
    blocking = _SEGMENT_BLOCKING.get(framing_key, _SEGMENT_BLOCKING["broll"])
    framing = _SEGMENT_FRAMING.get(framing_key, _SEGMENT_FRAMING["broll"])
    blocks.append(
        "[VISUAL DECISION]\n"
        f"BLOCKING: {blocking}.\n"
        f"FRAMING: {framing}.\n"
        "Format: Vertical 9:16, 1080×1920. Short-form social video aesthetic."
    )

    # ── Layer 6: Negative constraints ────────────────────────────────────────
    neg_items: List[str] = []
    if bible and bible.avoid:
        neg_items.append(bible.avoid.strip())
    cliche = _SEGMENT_CLICHES.get(framing_key)
    if cliche:
        neg_items.append(cliche)
    if neg_items:
        neg_block = "[NEGATIVE CONSTRAINTS — DO NOT include:]\n" + "\n".join(
            f"- {item}" for item in neg_items
        )
        blocks.append(neg_block)

    # ── Final: Style preset ───────────────────────────────────────────────────
    style_preset = (bible.style_preset if bible else None) or "cinematic"
    blocks.append(get_preset(style_preset))

    prompt_text = "\n\n".join(b for b in blocks if b and b.strip())

    logger.info(
        "[broll_composer] v%d: %d blocks, %d ref images, style=%s, seg_type=%s",
        COMPOSER_VERSION, len(blocks), len(reference_image_paths), style_preset, seg_type,
    )

    return prompt_text, reference_image_paths
