"""
Generate a structured character profile from a reference photo.
Uses Gemini Vision (Vertex AI) when GOOGLE_CLOUD_PROJECT is set,
falls back to GPT-4o Vision when OPENAI_API_KEY is set, otherwise returns a stub.
"""

import json
import logging
import os

from utils.config import settings

logger = logging.getLogger(__name__)

PROFILE_PROMPT = """
You are analyzing a reference photo of a character for a video campaign.
Extract a structured visual profile that will be used to maintain consistency
across AI-generated images.

Return ONLY valid JSON with these fields:
{
  "gender": "string",
  "apparent_age": "string (e.g. '28-32')",
  "build": "string",
  "hair": "string (color, length, texture, style)",
  "skin_tone": "string",
  "distinctive_features": ["list of notable features"],
  "default_attire": "string",
  "forbidden_attire": ["list of clothing that would break character"]
}
"""

STUB_PROFILE = {
    "gender": "Not analyzed (set GOOGLE_CLOUD_PROJECT or OPENAI_API_KEY to enable)",
    "apparent_age": "unknown",
    "build": "unknown",
    "hair": "unknown",
    "skin_tone": "unknown",
    "distinctive_features": [],
    "default_attire": "unknown",
    "forbidden_attire": [],
}


_VOICE_PROMPT = """You are casting the SPEAKING VOICE for a video character. From the
character's name, description, and market, infer a consistent voice identity that can
be written into every generation prompt so the voice stays recognizable across clips.

Return ONLY valid JSON:
{
  "tone": "string (e.g. warm, authoritative, playful)",
  "accent": "string (regional/language accent appropriate to the market)",
  "pitch": "low | medium | high",
  "pace": "slow | moderate | fast",
  "characteristics": ["2-4 short vocal traits"]
}"""

_VOICE_STUB = {"tone": "", "accent": "", "pitch": "medium", "pace": "moderate", "characteristics": []}


async def generate_voice_profile(name: str, description: str, locale: str = "") -> dict:
    """Infer a stable voice identity (text-only LLM, Gemini→GPT→stub). Used to keep
    a character's voice consistent across Veo dialogue clips (no true cloning)."""
    import json as _json
    import asyncio
    ctx = f"Name: {name}\nDescription: {description or 'n/a'}\nMarket/locale: {locale or 'n/a'}"
    prompt = f"{_VOICE_PROMPT}\n\n{ctx}"

    if os.getenv("GOOGLE_CLOUD_PROJECT") or settings.GOOGLE_CLOUD_PROJECT:
        try:
            from google import genai
            from google.genai import types
            client = genai.Client()
            resp = await asyncio.to_thread(
                client.models.generate_content,
                model="gemini-2.5-flash", contents=prompt,
                config=types.GenerateContentConfig(response_mime_type="application/json"),
            )
            return _json.loads(resp.text)
        except Exception as e:
            logger.warning("[voice_profile] gemini failed: %s", e)
    if settings.OPENAI_API_KEY:
        try:
            from openai import AsyncOpenAI
            client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY)
            resp = await client.chat.completions.create(
                model="gpt-4o", messages=[{"role": "user", "content": prompt}],
                response_format={"type": "json_object"}, max_tokens=300)
            return _json.loads(resp.choices[0].message.content)
        except Exception as e:
            logger.warning("[voice_profile] gpt failed: %s", e)
    return dict(_VOICE_STUB)


async def generate_character_profile(photo_path: str) -> dict:
    gcp_project = os.getenv("GOOGLE_CLOUD_PROJECT", "")
    openai_key = os.getenv("OPENAI_API_KEY", "")

    if gcp_project:
        return await _profile_with_gemini(photo_path)
    elif openai_key:
        return await _profile_with_openai(photo_path, openai_key)
    else:
        return {**STUB_PROFILE, "_note": "Set GOOGLE_CLOUD_PROJECT or OPENAI_API_KEY for real profile generation"}


async def _profile_with_gemini(photo_path: str) -> dict:
    try:
        import asyncio
        from google import genai
        from google.genai import types
        from utils.config import settings

        local_path = photo_path
        if photo_path.startswith("/uploads/"):
            local_path = os.path.join(settings.UPLOAD_DIR, photo_path[len("/uploads/"):])

        with open(local_path, "rb") as f:
            image_bytes = f.read()

        mime_type = "image/jpeg"
        lower = local_path.lower()
        if lower.endswith(".png"):
            mime_type = "image/png"
        elif lower.endswith(".webp"):
            mime_type = "image/webp"

        client = genai.Client()
        response = await asyncio.to_thread(
            client.models.generate_content,
            model="gemini-2.5-flash",
            contents=[
                types.Part.from_bytes(data=image_bytes, mime_type=mime_type),
                types.Part.from_text(text=PROFILE_PROMPT),
            ],
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
            ),
        )
        return json.loads(response.text)
    except Exception as e:
        return {**STUB_PROFILE, "_error": str(e)}


async def _profile_with_openai(photo_path: str, api_key: str) -> dict:
    try:
        from openai import AsyncOpenAI
        client = AsyncOpenAI(api_key=api_key)

        base_url = "http://localhost:8000"
        image_url = f"{base_url}{photo_path}"

        response = await client.chat.completions.create(
            model="gpt-4o",
            messages=[{
                "role": "user",
                "content": [
                    {"type": "image_url", "image_url": {"url": image_url}},
                    {"type": "text", "text": PROFILE_PROMPT},
                ],
            }],
            response_format={"type": "json_object"},
            max_tokens=500,
        )
        return json.loads(response.choices[0].message.content)
    except Exception as e:
        return {**STUB_PROFILE, "_error": str(e)}
