"""
B-roll generation via Vertex AI Imagen 3 (primary) or OpenAI gpt-image-1 (fallback).
Face/location consistency is handled via Face Authority text blocks in the prompt
(Board21 pattern). When settings.REFERENCE_IMAGE_MODE is enabled, reference photos
are additionally fed to a reference-conditioned model (gpt-image-1 images.edit or
Imagen 3 subject-reference); both degrade to the text-only path on failure.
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
        reference_image_paths: Character/location reference photos. Used for
            consistency ONLY when settings.REFERENCE_IMAGE_MODE is enabled
            ("openai_edit" or "imagen_subject"); otherwise ignored and consistency
            relies on the Face Authority text blocks in the prompt.
    """
    gcp_project = settings.GOOGLE_CLOUD_PROJECT
    openai_key = settings.OPENAI_API_KEY
    mode = (settings.REFERENCE_IMAGE_MODE or "off").lower()
    refs = [p for p in (reference_image_paths or []) if p]

    # Reference-conditioned paths (flagged). Each degrades to its text-only sibling.
    if refs and mode == "openai_edit" and openai_key:
        return await _generate_image_openai_edit(prompt, openai_key, refs)
    if refs and mode == "imagen_subject" and gcp_project:
        return await _generate_imagen_subject_ref(prompt, refs)

    if gcp_project:
        return await _generate_imagen(prompt)
    elif openai_key:
        return await _generate_image_openai(prompt, openai_key)
    else:
        await asyncio.sleep(0.5)
        return STUB_IMAGE


def _resolve_local(path: str) -> str:
    """Map a /uploads/... URL to its on-disk path."""
    if path.startswith("/uploads/"):
        return os.path.join(settings.UPLOAD_DIR, path[len("/uploads/"):])
    return path


async def _save_png(data: bytes) -> str:
    import aiofiles
    filename = f"broll_{uuid.uuid4()}.png"
    dest = os.path.join(settings.UPLOAD_DIR, "broll", filename)
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    async with aiofiles.open(dest, "wb") as f:
        await f.write(data)
    return f"/uploads/broll/{filename}"


async def _generate_image_openai_edit(prompt: str, api_key: str, ref_paths: list) -> str:
    """Reference-conditioned generation via gpt-image-1 images.edit. Requires OpenAI
    org verification — falls back to text-only generation on any failure."""
    files = []
    try:
        from openai import AsyncOpenAI

        for p in ref_paths[:4]:
            local = _resolve_local(p)
            if os.path.exists(local):
                files.append(open(local, "rb"))
        if not files:
            return await _generate_image_openai(prompt, api_key)

        client = AsyncOpenAI(api_key=api_key)
        response = await client.images.edit(
            model="gpt-image-1",
            image=files,
            prompt=prompt[:4000],
            size="1024x1536",
        )
        img_data = response.data[0]
        b64 = getattr(img_data, "b64_json", None)
        if b64:
            return await _save_png(base64.b64decode(b64))
        url = getattr(img_data, "url", None)
        if url:
            return url
        return STUB_IMAGE
    except Exception as e:
        logger.warning("[broll_gen] gpt-image-1 edit failed, falling back to text-only: %s", e)
        return await _generate_image_openai(prompt, api_key)
    finally:
        for f in files:
            try:
                f.close()
            except Exception:
                pass


async def _generate_imagen_subject_ref(prompt: str, ref_paths: list) -> str:
    """Subject-referenced generation via Imagen 3 capability model. Best-effort —
    falls back to text-only Imagen on any failure."""
    try:
        from google import genai
        from google.genai import types

        location = settings.GOOGLE_CLOUD_LOCATION or "us-central1"
        if location == "global":
            location = "us-central1"

        local = _resolve_local(ref_paths[0])
        with open(local, "rb") as f:
            ref_bytes = f.read()

        client = genai.Client(
            vertexai=True, project=settings.GOOGLE_CLOUD_PROJECT, location=location)
        ref_img = types.SubjectReferenceImage(
            reference_id=1,
            reference_image=types.Image(image_bytes=ref_bytes),
            config=types.SubjectReferenceConfig(
                subject_description="the referenced subject",
                subject_type="SUBJECT_TYPE_PERSON",
            ),
        )
        response = await asyncio.to_thread(
            client.models.edit_image,
            model="imagen-3.0-capability-001",
            prompt=prompt[:2000],
            reference_images=[ref_img],
            config=types.EditImageConfig(number_of_images=1, aspect_ratio="9:16"),
        )
        image_bytes = response.generated_images[0].image.image_bytes
        return await _save_png(image_bytes)
    except Exception as e:
        logger.warning("[broll_gen] Imagen subject-ref failed, falling back to text-only: %s", e)
        return await _generate_imagen(prompt)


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
