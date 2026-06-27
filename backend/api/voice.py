import uuid
import os

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from db.database import get_db
from models.project import ProjectVideo
from utils.config import settings

router = APIRouter(prefix="/voice", tags=["voice"])


class TTSRequest(BaseModel):
    text: str
    voice_id: str = "Rachel"
    stability: float = 0.5
    similarity_boost: float = 0.75


class TTSBeatsRequest(BaseModel):
    voice_id: str = "Rachel"
    stability: float = 0.5
    similarity_boost: float = 0.75


# Well-known premade voice → ID, used as a fallback when the live /v1/voices
# lookup is unavailable. ElevenLabs' TTS endpoint needs the ID, not the name.
_KNOWN_VOICE_IDS = {
    "rachel": "21m00Tcm4TlvDq8ikWAM",
    "adam": "pNInz6obpgDQGcFmaJgB",
}
_DEFAULT_VOICE_ID = "21m00Tcm4TlvDq8ikWAM"  # Rachel


async def _resolve_voice_id(api_key: str, voice_id: str) -> str:
    """Accept either a real voice ID or a display name and return a usable ID.
    ElevenLabs IDs are ~20-char tokens; names like 'Rachel' must be looked up."""
    import httpx

    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get(
                "https://api.elevenlabs.io/v1/voices",
                headers={"xi-api-key": api_key},
            )
            resp.raise_for_status()
            voices = resp.json().get("voices", [])
        by_id = {v.get("voice_id") for v in voices}
        if voice_id in by_id:
            return voice_id
        for v in voices:
            if (v.get("name") or "").strip().lower() == voice_id.strip().lower():
                return v.get("voice_id")
    except Exception:
        pass
    # Fallback: known premade name, else the requested value as-is, else default.
    return _KNOWN_VOICE_IDS.get(voice_id.strip().lower(), voice_id) or _DEFAULT_VOICE_ID


async def _synthesize_to_file(api_key: str, resolved_voice_id: str, text: str,
                              stability: float, similarity_boost: float) -> str:
    """Synthesize `text` via ElevenLabs and save it under uploads/voice. Returns the
    /uploads/... URL. Raises on HTTP error (caller decides how to handle)."""
    import httpx

    async with httpx.AsyncClient(timeout=60.0) as client:
        resp = await client.post(
            f"https://api.elevenlabs.io/v1/text-to-speech/{resolved_voice_id}",
            headers={"xi-api-key": api_key, "content-type": "application/json"},
            json={
                "text": text,
                "model_id": "eleven_multilingual_v2",
                "voice_settings": {
                    "stability": stability,
                    "similarity_boost": similarity_boost,
                },
            },
        )
        resp.raise_for_status()

    filename = f"tts_{uuid.uuid4()}.mp3"
    dest = os.path.join(settings.UPLOAD_DIR, "voice", filename)
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    with open(dest, "wb") as f:
        f.write(resp.content)
    return f"/uploads/voice/{filename}"


def _char_alignment_to_words(chars: list[str], starts: list[float], ends: list[float]) -> list[dict]:
    """Collapse ElevenLabs per-character alignment into word-level timings
    ({text, start, end} in seconds) — splitting on whitespace."""
    words: list[dict] = []
    cur = ""
    w_start: float | None = None
    w_end: float = 0.0
    for ch, st, en in zip(chars, starts, ends):
        if ch.isspace():
            if cur:
                words.append({"text": cur, "start": round(w_start or 0.0, 3), "end": round(w_end, 3)})
                cur, w_start = "", None
            continue
        if w_start is None:
            w_start = st
        cur += ch
        w_end = en
    if cur:
        words.append({"text": cur, "start": round(w_start or 0.0, 3), "end": round(w_end, 3)})
    return words


def even_word_timings(text: str, duration: float) -> list[dict]:
    """Distribute a line's words evenly across `duration` — the fallback when no
    char-level alignment is available (Veo-native dialogue, or no API key)."""
    toks = [t for t in (text or "").split() if t]
    if not toks or duration <= 0:
        return []
    step = duration / len(toks)
    return [{"text": t, "start": round(i * step, 3), "end": round((i + 1) * step, 3)}
            for i, t in enumerate(toks)]


async def synthesize_with_timestamps(
    api_key: str, resolved_voice_id: str, text: str,
    stability: float = 0.5, similarity_boost: float = 0.75,
) -> tuple[str, list[dict], float | None]:
    """TTS with word-level timings via ElevenLabs' with-timestamps endpoint.
    Returns (/uploads/... url, word_timings, duration_seconds). Raises on HTTP error."""
    import base64
    import httpx

    async with httpx.AsyncClient(timeout=60.0) as client:
        resp = await client.post(
            f"https://api.elevenlabs.io/v1/text-to-speech/{resolved_voice_id}/with-timestamps",
            headers={"xi-api-key": api_key, "content-type": "application/json"},
            json={
                "text": text,
                "model_id": "eleven_multilingual_v2",
                "voice_settings": {"stability": stability, "similarity_boost": similarity_boost},
            },
        )
        resp.raise_for_status()
        data = resp.json()

    filename = f"tts_{uuid.uuid4()}.mp3"
    dest = os.path.join(settings.UPLOAD_DIR, "voice", filename)
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    with open(dest, "wb") as f:
        f.write(base64.b64decode(data.get("audio_base64") or data.get("audio") or ""))

    align = data.get("alignment") or data.get("normalized_alignment") or {}
    words = _char_alignment_to_words(
        align.get("characters") or [],
        align.get("character_start_times_seconds") or [],
        align.get("character_end_times_seconds") or [],
    )
    duration = words[-1]["end"] if words else None
    return f"/uploads/voice/{filename}", words, duration


@router.post("/{video_id}/tts")
async def text_to_speech(
    video_id: uuid.UUID,
    body: TTSRequest,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(ProjectVideo).where(ProjectVideo.id == video_id))
    video = result.scalar_one_or_none()
    if not video:
        raise HTTPException(status_code=404, detail="Video not found")

    api_key = settings.ELEVENLABS_API_KEY
    if not api_key:
        return {"status": "stub", "message": "Add ELEVENLABS_API_KEY to enable TTS", "audio_url": None}

    try:
        resolved_voice_id = await _resolve_voice_id(api_key, body.voice_id)
        audio_url = await _synthesize_to_file(
            api_key, resolved_voice_id, body.text, body.stability, body.similarity_boost)
        return {"status": "ready", "audio_url": audio_url}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/{video_id}/tts-beats")
async def text_to_speech_beats(
    video_id: uuid.UUID,
    body: TTSBeatsRequest,
    db: AsyncSession = Depends(get_db),
):
    """Per-beat narration TTS for dialogue (hybrid) mode. Synthesizes one clip ONLY for
    narration beats — beats with an on-camera `speaker` are voiced by Veo's lip-synced
    audio instead, so they get a null entry here. Stores `beat_voice_urls` (aligned to the
    storyboard) in render_spec for the assembler. Voiceover mode keeps using /tts."""
    result = await db.execute(select(ProjectVideo).where(ProjectVideo.id == video_id))
    video = result.scalar_one_or_none()
    if not video:
        raise HTTPException(status_code=404, detail="Video not found")

    rs = video.render_spec or {}
    storyboard = ((rs.get("script") or {}).get("storyboard")) or []
    speaker_by_idx = {b["index"]: b.get("speaker")
                      for b in (rs.get("storyboard_cast") or [])
                      if isinstance(b, dict) and isinstance(b.get("index"), int)}

    api_key = settings.ELEVENLABS_API_KEY
    if not api_key:
        return {"status": "stub", "message": "Add ELEVENLABS_API_KEY to enable TTS",
                "beat_voice_urls": [None] * len(storyboard)}

    try:
        resolved_voice_id = await _resolve_voice_id(api_key, body.voice_id)
        beat_voice_urls: list[str | None] = []
        for i, beat in enumerate(storyboard):
            text = (beat.get("text") or "").strip()
            # Narration beat = no on-camera speaker. Speaker beats are voiced by Veo.
            if speaker_by_idx.get(i) or not text:
                beat_voice_urls.append(None)
                continue
            url = await _synthesize_to_file(
                api_key, resolved_voice_id, text, body.stability, body.similarity_boost)
            beat_voice_urls.append(url)

        video.render_spec = {**rs, "beat_voice_urls": beat_voice_urls}
        await db.commit()
        return {"status": "ready", "beat_voice_urls": beat_voice_urls}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/voices")
async def list_voices():
    api_key = settings.ELEVENLABS_API_KEY
    if not api_key:
        return {"voices": [
            {"id": "Rachel", "name": "Rachel", "category": "premade"},
            {"id": "Adam", "name": "Adam", "category": "premade"},
            {"id": "Bella", "name": "Bella", "category": "premade"},
        ], "_stub": True}

    try:
        import httpx
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.get(
                "https://api.elevenlabs.io/v1/voices",
                headers={"xi-api-key": api_key},
            )
            # Normalise ElevenLabs' raw shape (voice_id/name/category) to the
            # frontend contract {id, name, category} — matches the stub above so the
            # <select> has stable, unique keys/values whether or not a key is set.
            raw = resp.json().get("voices", [])
            return {"voices": [
                {
                    "id": v.get("voice_id"),
                    "name": v.get("name"),
                    "category": v.get("category", "premade"),
                }
                for v in raw if v.get("voice_id")
            ]}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
