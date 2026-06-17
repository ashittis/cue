import uuid
import os

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from db.database import get_db
from models.project import ProjectVideo

router = APIRouter(prefix="/voice", tags=["voice"])


class TTSRequest(BaseModel):
    text: str
    voice_id: str = "Rachel"
    stability: float = 0.5
    similarity_boost: float = 0.75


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

    api_key = os.getenv("ELEVENLABS_API_KEY", "")
    if not api_key:
        return {"status": "stub", "message": "Add ELEVENLABS_API_KEY to enable TTS", "audio_url": None}

    try:
        import httpx
        async with httpx.AsyncClient(timeout=60.0) as client:
            resp = await client.post(
                f"https://api.elevenlabs.io/v1/text-to-speech/{body.voice_id}",
                headers={"xi-api-key": api_key, "content-type": "application/json"},
                json={
                    "text": body.text,
                    "model_id": "eleven_multilingual_v2",
                    "voice_settings": {
                        "stability": body.stability,
                        "similarity_boost": body.similarity_boost,
                    },
                },
            )
            resp.raise_for_status()

            filename = f"tts_{uuid.uuid4()}.mp3"
            from utils.config import settings
            dest = os.path.join(settings.UPLOAD_DIR, "voice", filename)
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            with open(dest, "wb") as f:
                f.write(resp.content)
            return {"status": "ready", "audio_url": f"/uploads/voice/{filename}"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/voices")
async def list_voices():
    api_key = os.getenv("ELEVENLABS_API_KEY", "")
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
            return resp.json()
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
