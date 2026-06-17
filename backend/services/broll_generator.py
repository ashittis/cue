"""
B-roll generation via Vertex AI Imagen 3 (primary) or OpenAI gpt-image-1 (fallback).
Face/location consistency is handled via Face Authority text blocks in the prompt
(Board21 pattern) — not via images.edit(), which requires RGBA masks.
Stubs return placeholder URLs when no API credentials are available.
"""

import asyncio
import base64
import logging
import os
import uuid

from utils.config import settings

logger = logging.getLogger(__name__)

STUB_IMAGE = "https://placehold.co/1080x1920/111118/4D7CFE?text=B-Roll+Stub"
STUB_VIDEO = "https://placehold.co/1080x1920/111118/00D4A8?text=Video+Stub"


async def generate_broll_for_opportunity(
    prompt: str,
    bible_ctx: dict,
    reference_image_paths: list | None = None,
) -> str:
    """Generate a b-roll image for an opportunity.

    Args:
        prompt: The composed prompt (from broll_prompt_composer, includes Face Authority blocks)
        bible_ctx: Legacy flat context dict (kept for compat)
        reference_image_paths: Unused — kept for API compat. Consistency is
            enforced via Face Authority text blocks in the prompt.
    """
    gcp_project = settings.GOOGLE_CLOUD_PROJECT
    openai_key = settings.OPENAI_API_KEY

    if gcp_project:
        return await _generate_imagen(prompt)
    elif openai_key:
        return await _generate_image_openai(prompt, openai_key)
    else:
        await asyncio.sleep(0.5)
        return STUB_IMAGE


async def _generate_imagen(prompt: str) -> str:
    """Generate image b-roll via Vertex AI Imagen 3."""
    try:
        from google import genai
        from google.genai import types
        import aiofiles

        location = settings.GOOGLE_CLOUD_LOCATION or "us-central1"
        if location == "global":
            location = "us-central1"

        client = genai.Client(
            vertexai=True,
            project=settings.GOOGLE_CLOUD_PROJECT,
            location=location,
        )
        response = await asyncio.to_thread(
            client.models.generate_images,
            model="imagen-3.0-generate-001",
            prompt=prompt[:2000],
            config=types.GenerateImagesConfig(
                number_of_images=1,
                aspect_ratio="9:16",
            ),
        )
        image_bytes = response.generated_images[0].image.image_bytes
        filename = f"broll_{uuid.uuid4()}.png"
        dest = os.path.join(settings.UPLOAD_DIR, "broll", filename)
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        async with aiofiles.open(dest, "wb") as f:
            await f.write(image_bytes)
        return f"/uploads/broll/{filename}"

    except Exception as e:
        logger.warning("[broll_gen] Imagen 3 failed: %s", e)
        if settings.OPENAI_API_KEY:
            return await _generate_image_openai(prompt, settings.OPENAI_API_KEY)
        return f"{STUB_IMAGE}&error={str(e)[:50]}"


async def _generate_image_openai(prompt: str, api_key: str) -> str:
    """Fallback: generate image b-roll via OpenAI gpt-image-1."""
    try:
        from openai import AsyncOpenAI
        import aiofiles
        from utils.config import settings

        client = AsyncOpenAI(api_key=api_key)
        response = await client.images.generate(
            model="gpt-image-1",
            prompt=prompt[:4000],
            n=1,
            size="1024x1536",  # portrait — valid for gpt-image-1
        )
        img_data = response.data[0]
        b64 = getattr(img_data, "b64_json", None)
        if b64:
            filename = f"broll_{uuid.uuid4()}.png"
            dest = os.path.join(settings.UPLOAD_DIR, "broll", filename)
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            async with aiofiles.open(dest, "wb") as f:
                await f.write(base64.b64decode(b64))
            return f"/uploads/broll/{filename}"
        url = getattr(img_data, "url", None)
        if url:
            return url

    except Exception as e:
        logger.warning("[broll_gen] OpenAI image gen failed: %s", e)
        return f"{STUB_IMAGE}&error={str(e)[:50]}"

    return STUB_IMAGE
