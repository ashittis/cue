"""
Cast / prop / location extraction for Pipeline A.

After a script is generated, the storyboard beats are the first place named
characters, recurring props, and locations actually appear — the idea and brief
alone don't know them. This pulls a structured cast/prop/location list out of the
storyboard so the Character & Prop Bible can be populated and one canonical
reference generated per entity (see services/canonical_ref.py).

It also returns a per-beat visibility mapping so the storyboard image step can
write an explicit [VISIBLE: ...] tag per beat instead of substring-scanning the
prompt text (which false-matches short/common names — see bible_ref_builder).

LLM ladder mirrors api/script.py exactly: Gemini 2.5 Flash (JSON) → GPT-4o
(json_object) → a deterministic offline stub.
"""

import json
import logging
import re

from services import archetypes
from utils.config import settings

logger = logging.getLogger(__name__)

# Words that are capitalized but never an entity — used by the offline stub only.
_STOPWORDS = {
    "The", "A", "An", "This", "That", "These", "Those", "It", "He", "She", "They",
    "We", "You", "I", "On", "In", "At", "Of", "To", "For", "And", "But", "Or",
    "Close", "Wide", "Medium", "Shot", "Camera", "Cut", "Scene", "B-Roll", "Broll",
    "Hook", "Body", "Cta", "Problem", "Solution", "Proof", "Offer", "Value", "Brand",
}


def _brief_locale(brief) -> str:
    """One-line locale/casting hint so extracted entities are regionally consistent."""
    if brief is None:
        return ""
    aud = getattr(brief, "audience", None) or {}
    cast = getattr(brief, "casting", None) or {}
    bits = []
    region = aud.get("region") or aud.get("locale")
    if region:
        bits.append(f"region {region}")
    for k in ("apparent_age", "regional_appearance", "wardrobe"):
        if cast.get(k):
            bits.append(f"{k.replace('_', ' ')} {cast[k]}")
    return "; ".join(bits)


def _build_extraction_prompt(storyboard: list[dict], brief, archetype: str) -> str:
    a = archetypes.get_archetype(archetype)
    locale = _brief_locale(brief)
    locale_line = f"Casting / locale context (keep entities consistent with this): {locale}.\n" if locale else ""
    beat_lines = []
    for i, b in enumerate(storyboard):
        beat_lines.append(
            f'{i}. [{b.get("beat", "")}] text: "{b.get("text", "")}" | visual: "{b.get("visual", "")}"'
        )
    beats_block = "\n".join(beat_lines)
    return f"""You are a production designer breaking down a short-form "{a['label']}" video storyboard.
Extract every recurring on-screen ENTITY the storyboard needs so each can get one canonical reference image.

Definitions:
- character: a specific person who appears in one or more beats (named or describable, e.g. "the presenter", "Maya").
- location: a distinct place a beat is set in.
- prop: a recurring physical object that must look the same across beats (a product, a logo item, a vehicle).
Do NOT invent entities the storyboard doesn't imply. Merge duplicates (same person across beats = one character).

{locale_line}Storyboard beats:
{beats_block}

Return ONLY valid JSON:
{{
  "characters": [{{"name": "short stable name", "description": "one-line visual description", "role": "protagonist|presenter|secondary"}}],
  "locations": [{{"name": "short stable name", "description": "one-line visual description"}}],
  "props": [{{"name": "short stable name", "description": "one-line visual description"}}],
  "beats": [{{"index": 0, "characters": ["names visible in this beat"], "location": "location name or null", "speaker": "name of the character speaking ON CAMERA in this beat, or null if it's narration/b-roll"}}]
}}"""


def _normalize(data: dict, n_beats: int) -> dict:
    """Coerce an LLM/stub payload into the canonical shape; clamp beat indices."""
    def _entities(key):
        out = []
        for e in (data.get(key) or []):
            if isinstance(e, dict) and (e.get("name") or "").strip():
                out.append(e)
        return out

    beats = []
    for b in (data.get("beats") or []):
        if not isinstance(b, dict):
            continue
        idx = b.get("index")
        if not isinstance(idx, int) or idx < 0 or idx >= n_beats:
            continue
        chars = [c for c in (b.get("characters") or []) if isinstance(c, str) and c.strip()]
        loc = b.get("location") if isinstance(b.get("location"), str) and b.get("location") else None
        spk = b.get("speaker") if isinstance(b.get("speaker"), str) and b.get("speaker") else None
        beats.append({"index": idx, "characters": chars, "location": loc, "speaker": spk})
    return {
        "characters": _entities("characters"),
        "locations": _entities("locations"),
        "props": _entities("props"),
        "beats": beats,
    }


async def extract_entities(storyboard: list[dict], brief, archetype: str) -> dict:
    """Return {characters:[...], locations:[...], props:[...], beats:[...]}.

    Never raises — falls back to the deterministic stub on any provider failure.
    """
    if not storyboard:
        return {"characters": [], "locations": [], "props": [], "beats": []}

    prompt = _build_extraction_prompt(storyboard, brief, archetype)
    n = len(storyboard)

    if settings.GOOGLE_CLOUD_PROJECT:
        try:
            return _normalize(await _extract_with_gemini(prompt), n)
        except Exception as e:
            logger.warning("[cast_extractor] Gemini failed, falling back: %s", e)

    if settings.OPENAI_API_KEY:
        try:
            return _normalize(await _extract_with_gpt(prompt, settings.OPENAI_API_KEY), n)
        except Exception as e:
            logger.warning("[cast_extractor] GPT failed, falling back: %s", e)

    return _stub_extract(storyboard)


async def _extract_with_gemini(prompt: str) -> dict:
    import asyncio
    from google import genai
    from google.genai import types

    client = genai.Client()
    response = await asyncio.to_thread(
        client.models.generate_content,
        model="gemini-2.5-flash",
        contents=prompt,
        config=types.GenerateContentConfig(response_mime_type="application/json"),
    )
    return json.loads(response.text)


async def _extract_with_gpt(prompt: str, api_key: str) -> dict:
    from openai import AsyncOpenAI

    client = AsyncOpenAI(api_key=api_key)
    response = await client.chat.completions.create(
        model="gpt-4o",
        messages=[{"role": "user", "content": prompt}],
        response_format={"type": "json_object"},
        max_tokens=1000,
    )
    return json.loads(response.choices[0].message.content)


def _stub_extract(storyboard: list[dict]) -> dict:
    """Offline best-effort: treat capitalized non-stopword tokens that recur across
    beats as characters. Crude, but gives the UI something to review without creds."""
    counts: dict[str, int] = {}
    per_beat: list[set[str]] = []
    token_re = re.compile(r"\b[A-Z][a-zA-Z]{2,}\b")
    for b in storyboard:
        found = set()
        text = f"{b.get('text', '')} {b.get('visual', '')}"
        for tok in token_re.findall(text):
            if tok in _STOPWORDS:
                continue
            counts[tok] = counts.get(tok, 0) + 1
            found.add(tok)
        per_beat.append(found)

    # A token recurring in ≥2 beats is likely a real recurring character.
    names = sorted([t for t, c in counts.items() if c >= 2])
    characters = [{"name": n, "description": "", "role": "secondary"} for n in names]
    beats = [
        {"index": i, "characters": sorted(found & set(names)), "location": None, "speaker": None}
        for i, found in enumerate(per_beat)
    ]
    return {"characters": characters, "locations": [], "props": [], "beats": beats}
