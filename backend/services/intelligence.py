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


ENGAGEMENT_LABELS = ["hook", "conflict", "reveal", "cta", "filler", "transition"]

STUB_ENRICHMENT = {
    "semantic_density": 0.78,
    "engagement_score": 0.85,
    "segment_type": "hook",
    "emotion": "excited",
    "pacing": "fast",
    "broll_opportunities": [
        {"timestamp_start": 0.0, "timestamp_end": 2.0, "concept": "product close-up", "suggested_prompt": "cinematic close-up product shot on clean background"},
    ],
    "_stub": True,
}


async def analyse_segments(segments: List[dict], transcript: Optional[dict]) -> List[dict]:
    gcp_project = os.getenv("GOOGLE_CLOUD_PROJECT", "")
    openai_key = os.getenv("OPENAI_API_KEY", "")

    if gcp_project:
        return await _analyse_with_gemini(segments, transcript)
    elif openai_key:
        return await _analyse_with_openai(segments, transcript, openai_key)
    else:
        await asyncio.sleep(0.5)
        return [_stub_enrich(s) for s in segments]


async def _analyse_with_gemini(segments: List[dict], transcript: Optional[dict]) -> List[dict]:
    try:
        from google import genai
        from google.genai import types

        client = genai.Client()
        full_text = transcript.get("text", "") if transcript else ""
        enriched = []

        for seg in segments:
            try:
                prompt = _build_analysis_prompt(seg, full_text)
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
                enriched.append(_stub_enrich(seg))

        return enriched
    except Exception:
        return [_stub_enrich(s) for s in segments]


async def _analyse_with_openai(segments: List[dict], transcript: Optional[dict], api_key: str) -> List[dict]:
    from openai import AsyncOpenAI
    client = AsyncOpenAI(api_key=api_key)

    enriched = []
    full_text = transcript.get("text", "") if transcript else ""

    for seg in segments:
        try:
            prompt = _build_analysis_prompt(seg, full_text)
            resp = await client.chat.completions.create(
                model="gpt-4o",
                messages=[{"role": "user", "content": prompt}],
                response_format={"type": "json_object"},
                max_tokens=400,
            )
            analysis = json.loads(resp.choices[0].message.content)
            enriched.append({**seg, **analysis})
        except Exception:
            enriched.append(_stub_enrich(seg))

    return enriched


def _stub_enrich(seg: dict) -> dict:
    return {**seg, **STUB_ENRICHMENT}


def _build_analysis_prompt(segment: dict, full_text: str) -> str:
    return f"""Analyse this video segment and return ONLY valid JSON.

Segment text: "{segment.get('text', '')}"
Full transcript context (first 500 chars): "{full_text[:500]}"
Timestamp: {segment.get('start', 0):.1f}s - {segment.get('end', 0):.1f}s

Return JSON with:
{{
  "semantic_density": <0-1, how information-dense is this segment>,
  "engagement_score": <0-1, predicted viewer retention>,
  "segment_type": "<one of: hook, conflict, reveal, cta, filler, transition>",
  "emotion": "<dominant emotion: excited, calm, urgent, humorous, sad, neutral>",
  "pacing": "<fast, medium, slow>",
  "broll_opportunities": [
    {{
      "timestamp_start": <seconds>,
      "timestamp_end": <seconds>,
      "concept": "<visual concept to illustrate>",
      "suggested_prompt": "<detailed image generation prompt>"
    }}
  ]
}}
"""
