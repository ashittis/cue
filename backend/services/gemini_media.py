"""
Low-level Gemini *video understanding* helpers — the single place that turns a
file on disk into something Gemini can watch, and runs a JSON-returning video
prompt against it.

Everything in Cue's analysis stack (transcription, Pipeline C moment discovery,
Pipeline B clip storyboarding) is built on Gemini watching the footage — there is
no separate speech-to-text provider. This module owns the two awkward bits:

  1. Getting bytes to the model. Short windows go INLINE (trimmed + downscaled with
     ffmpeg). Long sources are too big for an inline request, so they are downscaled
     to a 480p proxy and uploaded to GCS, then passed as a gs:// URI. With no bucket
     configured we fall back to an aggressive inline downscale and hope it fits.
  2. The Vertex client. Video understanding wants a regional endpoint, so we coerce
     the default "global" location to us-central1 (same as the Veo path).

Nothing here raises to the caller: every failure returns None so the analysis
ladder can fall through to its next rung (text path / deterministic stub).
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import uuid
from dataclasses import dataclass
from typing import Optional, Tuple

from utils.config import settings

logger = logging.getLogger(__name__)

_PROXY_HEIGHT = 480          # downscale target for analysis proxies (plenty for Gemini)
_TRIM_HEIGHT = 360           # short clip windows can go smaller still
_FFMPEG_TIMEOUT = 600        # seconds; long sources re-encode slowly


def _abs_path(path: str) -> str:
    """Resolve an /uploads/... URL or a relative path to an absolute disk path."""
    if path.startswith("/uploads/"):
        return os.path.join(settings.UPLOAD_DIR, path[len("/uploads/"):])
    if os.path.isabs(path):
        return path
    return os.path.join(settings.UPLOAD_DIR, path)


async def _run(cmd: list[str], timeout: int = _FFMPEG_TIMEOUT) -> bool:
    """Run a subprocess; return True on exit 0. Never raises."""
    try:
        proc = await asyncio.create_subprocess_exec(
            *cmd, stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.PIPE,
        )
        _, err = await asyncio.wait_for(proc.communicate(), timeout=timeout)
        if proc.returncode != 0:
            logger.warning("[gemini_media] %s failed: %s", cmd[0], (err or b"")[:300])
            return False
        return True
    except Exception as e:
        logger.warning("[gemini_media] %s errored: %s", cmd[0], e)
        return False


async def probe_duration(path: str) -> float:
    """Media duration in seconds via ffprobe, or 0.0 if it can't be read."""
    abs_path = _abs_path(path)
    try:
        proc = await asyncio.create_subprocess_exec(
            "ffprobe", "-v", "error", "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1", abs_path,
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL,
        )
        out, _ = await asyncio.wait_for(proc.communicate(), timeout=60)
        return float((out or b"0").decode().strip() or 0.0)
    except Exception:
        return 0.0


async def _transcode(src: str, dst: str, *, height: int,
                     start: Optional[float], end: Optional[float]) -> bool:
    """Downscale (and optionally trim) src → dst as H.264/AAC mp4, audio preserved
    (Gemini needs the audio to transcribe). Fast-seek with -ss before -i."""
    cmd = ["ffmpeg", "-y"]
    if start is not None:
        cmd += ["-ss", f"{max(0.0, start):.3f}"]
    cmd += ["-i", src]
    if end is not None and start is not None and end > start:
        cmd += ["-t", f"{end - start:.3f}"]
    cmd += [
        "-vf", f"scale=-2:{height}",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "30",
        "-c:a", "aac", "-b:a", "64k",
        "-movflags", "+faststart", dst,
    ]
    return await _run(cmd)


async def _upload_gcs(local_path: str) -> Optional[str]:
    """Upload a local file to settings.GCS_BUCKET; return its gs:// URI or None."""
    bucket = settings.GCS_BUCKET
    if not bucket:
        return None
    try:
        from google.cloud import storage  # lazy: optional dependency
    except Exception as e:
        logger.warning("[gemini_media] google-cloud-storage missing: %s", e)
        return None
    try:
        blob_name = f"cue-analysis/{uuid.uuid4().hex}.mp4"

        def _do() -> str:
            client = storage.Client(project=settings.GOOGLE_CLOUD_PROJECT or None)
            client.bucket(bucket).blob(blob_name).upload_from_filename(
                local_path, content_type="video/mp4")
            return f"gs://{bucket}/{blob_name}"

        return await asyncio.to_thread(_do)
    except Exception as e:
        logger.warning("[gemini_media] GCS upload failed: %s", e)
        return None


@dataclass
class VideoRef:
    """A Gemini-ready handle to a video, plus the temp files to clean up after."""
    inline_bytes: Optional[bytes] = None
    gcs_uri: Optional[str] = None
    _tmp: Optional[str] = None

    def to_part(self):
        """Build the genai Part for this ref (inline bytes or gs:// URI)."""
        from google.genai import types
        if self.gcs_uri:
            return types.Part.from_uri(file_uri=self.gcs_uri, mime_type="video/mp4")
        return types.Part.from_bytes(data=self.inline_bytes or b"", mime_type="video/mp4")

    def cleanup(self) -> None:
        if self._tmp and os.path.exists(self._tmp):
            try:
                os.remove(self._tmp)
            except OSError:
                pass


async def build_video_ref(
    file_path: str, *, start: Optional[float] = None, end: Optional[float] = None,
) -> Optional[VideoRef]:
    """Prepare `file_path` (optionally trimmed to [start, end]) for Gemini.

    Trimmed windows are always downscaled inline. A full source is sent inline when
    small; otherwise it's downscaled to a proxy and uploaded to GCS (falling back to
    an inline proxy when no bucket is set). Returns None if the media can't be read.
    """
    src = _abs_path(file_path)
    if not os.path.exists(src):
        logger.warning("[gemini_media] source missing: %s", src)
        return None

    trimming = start is not None or end is not None
    inline_cap = max(1, settings.GEMINI_INLINE_MAX_MB) * 1024 * 1024

    # Small, untrimmed source → send the original bytes inline, no transcode.
    if not trimming:
        try:
            if os.path.getsize(src) <= inline_cap:
                with open(src, "rb") as f:
                    return VideoRef(inline_bytes=f.read())
        except OSError:
            return None

    # Otherwise produce a downscaled (and maybe trimmed) proxy.
    tmp = os.path.join(settings.UPLOAD_DIR, "tmp", f"analysis_{uuid.uuid4().hex}.mp4")
    os.makedirs(os.path.dirname(tmp), exist_ok=True)
    height = _TRIM_HEIGHT if trimming else _PROXY_HEIGHT
    if not await _transcode(src, tmp, height=height, start=start, end=end):
        if os.path.exists(tmp):
            os.remove(tmp)
        return None

    try:
        size = os.path.getsize(tmp)
    except OSError:
        return None

    # Full-source (Pipeline C) proxies route through GCS whenever a bucket is set —
    # a multi-MB inline upload over a long-lived request is the flaky part, and a
    # gs:// URI sidesteps it entirely. Only fall back to inline when there's no bucket
    # and the proxy is small enough. Short trimmed clips (Pipeline B) stay inline.
    prefer_gcs = (not trimming) and bool(settings.GCS_BUCKET)
    if not prefer_gcs and size <= inline_cap:
        with open(tmp, "rb") as f:
            data = f.read()
        return VideoRef(inline_bytes=data, _tmp=tmp)

    gcs_uri = await _upload_gcs(tmp)
    if gcs_uri:
        return VideoRef(gcs_uri=gcs_uri, _tmp=tmp)

    logger.warning("[gemini_media] proxy %.1fMB exceeds inline cap and no GCS bucket; "
                   "sending inline anyway", size / 1024 / 1024)
    with open(tmp, "rb") as f:
        return VideoRef(inline_bytes=f.read(), _tmp=tmp)


def _vertex_client():
    """A Vertex genai client on a regional endpoint (video wants non-global)."""
    from google import genai
    location = settings.GOOGLE_CLOUD_LOCATION or "us-central1"
    if location == "global":
        location = "us-central1"
    return genai.Client(
        vertexai=True, project=settings.GOOGLE_CLOUD_PROJECT, location=location)


async def analyse_video_json(
    file_path: str, prompt: str, *,
    start: Optional[float] = None, end: Optional[float] = None,
    model: Optional[str] = None,
) -> Optional[dict]:
    """Watch `file_path` (optionally trimmed) and return Gemini's JSON response as a
    dict, or None on any failure / when video analysis is unavailable."""
    if not (settings.CLIP_VIDEO_ANALYSIS and settings.GOOGLE_CLOUD_PROJECT):
        return None

    ref = await build_video_ref(file_path, start=start, end=end)
    if ref is None:
        return None
    try:
        from google.genai import types
        client = _vertex_client()
        contents = [ref.to_part(), prompt]
        response = await asyncio.to_thread(
            client.models.generate_content,
            model=model or settings.GEMINI_VIDEO_MODEL,
            contents=contents,
            config=types.GenerateContentConfig(response_mime_type="application/json"),
        )
        return json.loads(response.text)
    except Exception as e:
        logger.warning("[gemini_media] video analysis failed for %s: %s", file_path, e)
        return None
    finally:
        ref.cleanup()
