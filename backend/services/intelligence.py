"""
6-layer intelligence analysis:
1. Semantic density (Gemini/GPT-4o)
2. Engagement prediction
3. Hook detection
4. Emotional arc
5. Pacing score
6. B-roll opportunity tagging
"""

import os
import json
import asyncio
from typing import List, Optional

from services import archetypes

ENGAGEMENT_LABELS = ["hook", "conflict", "reveal", "cta", "filler", "transition"]
_STUB_EMOTIONS = ["excited", "calm", "urgent", "humorous", "neutral"]


async def analyse_segments(
    segments: List[dict],
    transcript: Optional[dict],
    archetype: Optional[str] = None,
) -> List[dict]:
    """Enrich each segment. Archetype biases the segment_type labelling toward the
    archetype's canonical beats so downstream selection can match structure."""
    gcp_project = os.getenv("GOOGLE_CLOUD_PROJECT", "")
    openai_key = os.getenv("OPENAI_API_KEY", "")

    if gcp_project:
        return await _analyse_with_gemini(segments, transcript, archetype)
    elif openai_key:
        return await _analyse_with_openai(segments, transcript, openai_key, archetype)
    else:
        await asyncio.sleep(0.3)
        return [_stub_enrich(s, i, archetype) for i, s in enumerate(segments)]


async def _analyse_with_gemini(segments: List[dict], transcript: Optional[dict], archetype: Optional[str]) -> List[dict]:
    try:
        from google import genai
        from google.genai import types

        client = genai.Client()
        full_text = transcript.get("text", "") if transcript else ""
        enriched = []

        for i, seg in enumerate(segments):
            try:
                prompt = _build_analysis_prompt(seg, full_text, archetype)
                response = await asyncio.to_thread(
                    client.models.generate_content,
                    model="gemini-2.5-flash",
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        response_mime_type="application/json",
                    ),
                )
                analysis = json.loads(response.text)
                enriched.append({**seg, **analysis})
            except Exception:
                enriched.append(_stub_enrich(seg, i, archetype))

        return enriched
    except Exception:
        return [_stub_enrich(s, i, archetype) for i, s in enumerate(segments)]


async def _analyse_with_openai(segments: List[dict], transcript: Optional[dict], api_key: str, archetype: Optional[str]) -> List[dict]:
    from openai import AsyncOpenAI
    client = AsyncOpenAI(api_key=api_key)

    enriched = []
    full_text = transcript.get("text", "") if transcript else ""

    for i, seg in enumerate(segments):
        try:
            prompt = _build_analysis_prompt(seg, full_text, archetype)
            resp = await client.chat.completions.create(
                model="gpt-4o",
                messages=[{"role": "user", "content": prompt}],
                response_format={"type": "json_object"},
                max_tokens=400,
            )
            analysis = json.loads(resp.choices[0].message.content)
            enriched.append({**seg, **analysis})
        except Exception:
            enriched.append(_stub_enrich(seg, i, archetype))

    return enriched


def _stub_enrich(seg: dict, idx: int = 0, archetype: Optional[str] = None) -> dict:
    """Deterministic, archetype-varied enrichment for the no-API-key dev path.
    Cycles the archetype's structure beats across segments and varies the scores
    by index so selection still differentiates archetypes without any provider."""
    beats = archetypes.structure(archetype) or archetypes.CANONICAL_BEATS
    seg_type = beats[idx % len(beats)]
    eng = round(0.45 + 0.5 * (((idx * 37) % 11) / 10.0), 3)
    sem = round(0.40 + 0.5 * (((idx * 53) % 9) / 8.0), 3)
    en = round(0.40 + 0.5 * (((idx * 29) % 7) / 6.0), 3)
    return {
        **seg,
        "semantic_density": sem,
        "engagement_score": eng,
        "energy": en,
        "segment_type": seg_type,
        "emotion": _STUB_EMOTIONS[idx % len(_STUB_EMOTIONS)],
        "pacing": archetypes.get_archetype(archetype).get("default_pacing", "medium"),
        "broll_opportunities": [
            {"timestamp_start": float(seg.get("start", 0)), "timestamp_end": float(seg.get("start", 0)) + 2.0,
             "concept": f"{archetypes.get_archetype(archetype).get('broll_strategy', 'illustrative')} insert",
             "reason": "a supporting visual would strengthen this moment",
             "suggested_prompt": "cinematic insert grounded in the spoken line"},
        ],
        "_stub": True,
    }


def _build_analysis_prompt(segment: dict, full_text: str, archetype: Optional[str] = None) -> str:
    a = archetypes.get_archetype(archetype)
    preferred = ", ".join(a.get("structure", [])) or "hook, cta"
    canonical = ", ".join(archetypes.CANONICAL_BEATS)
    return f"""You are analysing a video segment for a "{a.get('label', 'short-form')}" edit.
This archetype is built from these beats (prefer these labels where the content fits): {preferred}.
Return ONLY valid JSON.

Segment text: "{segment.get('text', '')}"
Full transcript context (first 500 chars): "{full_text[:500]}"
Timestamp: {segment.get('start', 0):.1f}s - {segment.get('end', 0):.1f}s

Return JSON with:
{{
  "semantic_density": <0-1, how information-dense is this segment>,
  "engagement_score": <0-1, predicted viewer retention>,
  "segment_type": "<the single best-fitting beat, chosen from: {canonical}>",
  "emotion": "<dominant emotion: excited, calm, urgent, humorous, sad, neutral>",
  "pacing": "<fast, medium, slow>",
  "broll_opportunities": [
    {{
      "timestamp_start": <seconds>,
      "timestamp_end": <seconds>,
      "concept": "<visual concept to illustrate, in the '{a.get('broll_strategy', 'illustrative')}' style>",
      "reason": "<one short sentence: WHY a visual helps at this exact moment — what it clarifies or strengthens>",
      "suggested_prompt": "<detailed image generation prompt>"
    }}
  ]
}}

Only propose a b-roll opportunity where a visual genuinely strengthens the moment;
it is fine to return an empty list for a segment that needs none.
"""
