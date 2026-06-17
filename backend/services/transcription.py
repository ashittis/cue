"""
AssemblyAI transcription with word-level timestamps.
Falls back to stub data when ASSEMBLYAI_API_KEY is not set.
"""

import os
import asyncio
import httpx
from typing import Tuple

STUB_TRANSCRIPT = {
    "text": "[Stub transcript — add ASSEMBLYAI_API_KEY to transcribe real audio]",
    "confidence": 0.99,
    "words": [],
    "utterances": [],
}

STUB_SEGMENTS = [
    {"id": 0, "start": 0.0, "end": 3.5, "text": "Opening hook", "speaker": "A", "energy": 0.82},
    {"id": 1, "start": 3.5, "end": 9.0, "text": "Main content block", "speaker": "A", "energy": 0.65},
    {"id": 2, "start": 9.0, "end": 13.0, "text": "Call to action", "speaker": "A", "energy": 0.91},
]


async def transcribe_video(file_path: str) -> Tuple[dict, list]:
    api_key = os.getenv("ASSEMBLYAI_API_KEY", "")
    if not api_key:
        await asyncio.sleep(1)  # Simulate processing
        return STUB_TRANSCRIPT, STUB_SEGMENTS

    # Get server-accessible URL for the file
    from utils.config import settings
    base = settings.UPLOAD_DIR
    rel = file_path.replace("/uploads/", "")
    abs_path = os.path.join(base, rel)

    async with httpx.AsyncClient(timeout=60.0) as client:
        # 1. Upload to AssemblyAI
        with open(abs_path, "rb") as f:
            upload_resp = await client.post(
                "https://api.assemblyai.com/v2/upload",
                headers={"authorization": api_key},
                content=f.read(),
            )
        upload_url = upload_resp.json()["upload_url"]

        # 2. Request transcription
        transcript_resp = await client.post(
            "https://api.assemblyai.com/v2/transcript",
            headers={"authorization": api_key, "content-type": "application/json"},
            json={
                "audio_url": upload_url,
                "speaker_labels": True,
                "word_boost": [],
            },
        )
        transcript_id = transcript_resp.json()["id"]

        # 3. Poll for completion
        for _ in range(120):
            await asyncio.sleep(3)
            status_resp = await client.get(
                f"https://api.assemblyai.com/v2/transcript/{transcript_id}",
                headers={"authorization": api_key},
            )
            data = status_resp.json()
            if data["status"] == "completed":
                return _parse_transcript(data)
            elif data["status"] == "error":
                raise RuntimeError(data.get("error", "Transcription failed"))

    raise TimeoutError("Transcription timed out")


def _parse_transcript(data: dict) -> Tuple[dict, list]:
    transcript = {
        "text": data.get("text", ""),
        "confidence": data.get("confidence", 0),
        "words": data.get("words", []),
        "utterances": data.get("utterances", []),
    }

    words = data.get("words", [])
    segments = []
    if words:
        chunk_size = max(1, len(words) // 10)
        for i in range(0, len(words), chunk_size):
            chunk = words[i:i + chunk_size]
            segments.append({
                "id": len(segments),
                "start": chunk[0]["start"] / 1000,
                "end": chunk[-1]["end"] / 1000,
                "text": " ".join(w["text"] for w in chunk),
                "speaker": chunk[0].get("speaker", "A"),
                "energy": 0.7,
            })

    return transcript, segments
