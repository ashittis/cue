"""
Narrative Agent (cinematic pipeline, Phase 1) — the missing pre-script layer.

The legacy "generate" flow goes idea → script directly, so theme / genre / emotional
arc are implicit in the archetype preset rather than reasoned about for THIS idea.
The cinematic flow inserts this step: expand the raw idea into an explicit narrative
spec (theme, genre, logline, emotional arc, structure) that the downstream script,
scene, and shot stages all read from.

Pure metadata — calling this never changes the render path. It mirrors the LLM ladder
in api/script.py (Gemini 2.5-flash → GPT-4o → archetype-aware stub) so behaviour and
fallbacks stay consistent with script generation.
"""

from __future__ import annotations

import json
import logging

from pydantic import BaseModel, Field

from services import archetypes
from utils.config import settings

logger = logging.getLogger(__name__)


class NarrativeOut(BaseModel):
    """The narrative spec stored at render_spec['narrative']."""

    theme: str = ""
    genre: str = ""
    logline: str = ""
    emotional_arc: list[str] = Field(default_factory=list)
    target_duration: int = 45
    structure: str = ""
    tone_keywords: list[str] = Field(default_factory=list)


def _narrative_context(brief) -> dict:
    """Lightweight context pulled from the brief (mirrors script._brief_context but
    only the fields the narrative step reasons about)."""
    ctx = {
        "audience": "", "language": "", "core_message": "",
        "emotional_register": "", "cta": "",
    }
    if brief:
        aud, msg, tone = brief.audience or {}, brief.message or {}, brief.tone or {}
        ctx["audience"] = aud.get("audience") or ""
        ctx["language"] = aud.get("language") or ""
        ctx["core_message"] = msg.get("core_message") or ""
        ctx["cta"] = msg.get("cta") or ""
        ctx["emotional_register"] = tone.get("emotional_register") or ""
    return ctx


def _build_narrative_prompt(idea: str, archetype: str, ctx: dict, target_duration: int) -> str:
    a = archetypes.get_archetype(archetype)
    beats = " → ".join(a["structure"])
    lang = (f'Write the logline in {ctx["language"]}, preserving its natural idiom. '
            if ctx["language"] else "")
    core = f'Core message to land: {ctx["core_message"]}. ' if ctx["core_message"] else ""

    return f"""You are a film director's story brain. Before any script or visuals exist,
expand this raw idea into a tight NARRATIVE SPEC for a short-form "{a['label']}" video.

Idea: {idea}
Audience: {ctx['audience'] or 'general'}. {lang}{core}
Emotional register: {ctx['emotional_register'] or 'natural'}. Pacing: {a['default_pacing']}.
Target duration: ~{target_duration} seconds.

Think about what this idea is REALLY about emotionally — the theme, the genre it should
feel like, and the emotional journey the viewer takes from first frame to last. The
narrative structure should follow this archetype backbone: {beats}.

Return ONLY valid JSON:
{{
  "theme": "the single emotional/thematic throughline in one phrase",
  "genre": "the cinematic genre/feel (e.g. 'aspirational brand film', 'emotional drama', 'punchy explainer')",
  "logline": "one-sentence story summary",
  "emotional_arc": ["3-5 emotions in order, the viewer's journey"],
  "target_duration": {target_duration},
  "structure": "{beats}",
  "tone_keywords": ["3-6 visual/tonal keywords, e.g. 'golden-hour', 'intimate', 'tactile'"]
}}"""


def _narrative_stub(idea: str, archetype: str, ctx: dict, target_duration: int) -> NarrativeOut:
    """Deterministic fallback when no AI provider is configured/available — still
    archetype-shaped so the narrative reads coherently."""
    a = archetypes.get_archetype(archetype)
    subject = ctx["core_message"] or idea
    return NarrativeOut(
        theme=subject[:120],
        genre=a["label"],
        logline=f"{subject}".strip()[:200],
        emotional_arc=["curiosity", "tension", "resolution"],
        target_duration=target_duration,
        structure=" → ".join(a["structure"]),
        tone_keywords=[a.get("broll_strategy", "cinematic"), a.get("default_pacing", "standard")],
    )


async def _generate_with_gemini(idea: str, archetype: str, ctx: dict, target_duration: int) -> NarrativeOut:
    import asyncio
    from google import genai
    from google.genai import types

    client = genai.Client()
    response = await asyncio.to_thread(
        client.models.generate_content,
        model="gemini-2.5-flash",
        contents=_build_narrative_prompt(idea, archetype, ctx, target_duration),
        config=types.GenerateContentConfig(response_mime_type="application/json"),
    )
    return NarrativeOut(**json.loads(response.text))


async def _generate_with_gpt(idea: str, api_key: str, archetype: str, ctx: dict, target_duration: int) -> NarrativeOut:
    from openai import AsyncOpenAI

    client = AsyncOpenAI(api_key=api_key)
    response = await client.chat.completions.create(
        model="gpt-4o",
        messages=[{"role": "user", "content": _build_narrative_prompt(idea, archetype, ctx, target_duration)}],
        response_format={"type": "json_object"},
        max_tokens=600,
    )
    return NarrativeOut(**json.loads(response.choices[0].message.content))


async def expand_narrative(idea: str, brief, archetype: str, target_duration: int = 45) -> dict:
    """Idea → narrative spec. Gemini → GPT → archetype stub, mirroring script gen.
    Returns the spec dict (with the resolved archetype echoed in) ready to store at
    render_spec['narrative']. Never raises — always returns a usable spec."""
    archetype = archetype or archetypes.DEFAULT_ARCHETYPE
    ctx = _narrative_context(brief)
    target = int(target_duration or 45)

    narrative = None
    errors: list[str] = []

    if settings.GOOGLE_CLOUD_PROJECT:
        try:
            narrative = await _generate_with_gemini(idea, archetype, ctx, target)
        except Exception as e:
            logger.warning("Narrative Gemini failed, falling back to GPT: %s", e)
            errors.append(f"Gemini: {e}")

    if narrative is None and settings.OPENAI_API_KEY:
        try:
            narrative = await _generate_with_gpt(idea, settings.OPENAI_API_KEY, archetype, ctx, target)
        except Exception as e:
            logger.error("Narrative GPT failed: %s", e, exc_info=True)
            errors.append(f"GPT: {e}")

    if narrative is None:
        if errors:
            logger.warning("Narrative providers failed (%s); using archetype stub", "; ".join(errors))
        narrative = _narrative_stub(idea, archetype, ctx, target)

    return {**narrative.model_dump(), "archetype": archetype}
