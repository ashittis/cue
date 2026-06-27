"""
Image-to-video animation for Pipeline A beats, via Vertex AI Veo 3.1.

Turns a storyboard still into a short animated clip. Uses Veo's first/last-frame
mode: the beat's still is the start frame, and (when the next beat is the same
scene) the next still is the last frame, so the clip flows image-1 → image-2.
Character consistency comes from the stills themselves (already locked by the
Face Authority engine), so we do NOT use reference_images — they're mutually
exclusive with image/last_frame in a single Veo call.

Reuses the same Vertex genai client + credentials as Imagen
(services/broll_generator._generate_imagen), so it works on the existing
GOOGLE_CLOUD_PROJECT when Veo is enabled.

Flag-gated by settings.MOTION_VIDEO_MODE (default "off"). Every failure path
returns None so the caller falls back to the still — animation is strictly additive.
"""

import asyncio
import logging
import os
import uuid

from utils.config import settings

logger = logging.getLogger(__name__)

# Veo image-to-video is a long-running operation; cap how long we wait per beat.
_POLL_INTERVAL = 10
_POLL_TIMEOUT = 360

# Veo clips come in fixed-length buckets.
_BUCKETS = (4, 6, 8)


def _snap_bucket(duration: float) -> int:
    """Snap a desired beat length to the nearest Veo bucket (4 / 6 / 8 s)."""
    return min(_BUCKETS, key=lambda b: abs(b - float(duration or 0)))


def _load_image(path: str):
    """Read an /uploads/... URL or disk path into a genai Image, or None."""
    from google.genai import types

    local = path
    if path.startswith("/uploads/"):
        local = os.path.join(settings.UPLOAD_DIR, path[len("/uploads/"):])
    if not os.path.exists(local):
        logger.warning("[veo] image missing: %s", local)
        return None
    with open(local, "rb") as f:
        data = f.read()
    mime = "image/png" if local.lower().endswith(".png") else "image/jpeg"
    return types.Image(image_bytes=data, mime_type=mime)


async def animate_still(
    image_path: str,
    prompt: str,
    duration: float = 6.0,
    *,
    last_frame_path: str | None = None,
    generate_audio: bool = False,
    negative_prompt: str | None = None,
) -> str | None:
    """Animate one still into an MP4 clip. Returns /uploads/clips/<file>.mp4 or None.

    Args:
        image_path: start frame (/uploads/... URL or disk path).
        prompt: motion/scene description.
        duration: desired length; snapped to the nearest Veo bucket (4/6/8 s).
        last_frame_path: optional end frame for first/last-frame interpolation.
        generate_audio: whether Veo should generate audio (off for the motion-only
            phase; on for on-camera dialogue beats later).
        negative_prompt: things to avoid.
    """
    if (settings.MOTION_VIDEO_MODE or "off").lower() != "veo":
        return None
    if not settings.GOOGLE_CLOUD_PROJECT:
        return None

    try:
        from google import genai
        from google.genai import types
        import aiofiles

        start = _load_image(image_path)
        if start is None:
            return None
        last = _load_image(last_frame_path) if last_frame_path else None

        location = settings.GOOGLE_CLOUD_LOCATION or "us-central1"
        if location == "global":
            location = "us-central1"

        client = genai.Client(
            vertexai=True, project=settings.GOOGLE_CLOUD_PROJECT, location=location)

        cfg_kwargs = dict(
            aspect_ratio="9:16",
            resolution=settings.VEO_RESOLUTION,
            number_of_videos=1,
            duration_seconds=_snap_bucket(duration),
            generate_audio=generate_audio,
        )
        if last is not None:
            cfg_kwargs["last_frame"] = last
        if negative_prompt:
            cfg_kwargs["negative_prompt"] = negative_prompt

        def _submit():
            return client.models.generate_videos(
                model=settings.VEO_MODEL,
                prompt=prompt[:1000],
                image=start,
                config=types.GenerateVideosConfig(**cfg_kwargs),
            )

        operation = await asyncio.to_thread(_submit)

        waited = 0
        while not getattr(operation, "done", False) and waited < _POLL_TIMEOUT:
            await asyncio.sleep(_POLL_INTERVAL)
            waited += _POLL_INTERVAL
            operation = await asyncio.to_thread(client.operations.get, operation)

        if not getattr(operation, "done", False):
            logger.warning("[veo] timed out after %ds for %s", waited, image_path)
            return None

        result = getattr(operation, "result", None) or getattr(operation, "response", None)
        videos = getattr(result, "generated_videos", None) or []
        if not videos:
            logger.warning("[veo] no video returned for %s", image_path)
            return None

        video_bytes = videos[0].video.video_bytes
        filename = f"clip_{uuid.uuid4().hex}.mp4"
        dest = os.path.join(settings.UPLOAD_DIR, "clips", filename)
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        async with aiofiles.open(dest, "wb") as f:
            await f.write(video_bytes)
        logger.info("[veo] animated %s (last_frame=%s) → %s",
                    os.path.basename(image_path), bool(last), filename)
        return f"/uploads/clips/{filename}"

    except Exception as e:
        logger.warning("[veo] animation failed for %s: %s", image_path, e)
        return None
