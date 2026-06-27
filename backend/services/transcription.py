"""
Video transcription — Gemini watches and listens to the footage. No separate
speech-to-text provider; this is a thin wrapper over services.clip_understanding
so the existing `transcribe_video` call sites (api/transcribe.py, api/sequence.py)
keep working unchanged. Falls back to a stub when no GCP project is configured.
"""

from typing import Tuple

from services.clip_understanding import transcribe


async def transcribe_video(file_path: str) -> Tuple[dict, list]:
    """Return (transcript_dict, segments_list) for the video at file_path."""
    return await transcribe(file_path)
