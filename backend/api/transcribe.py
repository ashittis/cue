import uuid

from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from db.database import get_db
from models.project import ProjectVideo
from services.transcription import transcribe_video

router = APIRouter(prefix="/transcribe", tags=["transcribe"])


@router.post("/{video_id}")
async def start_transcription(
    video_id: uuid.UUID,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(ProjectVideo).where(ProjectVideo.id == video_id))
    video = result.scalar_one_or_none()
    if not video:
        raise HTTPException(status_code=404, detail="Video not found")
    if not video.source_file_path:
        raise HTTPException(status_code=400, detail="Upload source video first")

    video.status = "transcribing"
    await db.commit()

    background_tasks.add_task(_run_transcription, video_id)
    return {"status": "transcribing", "video_id": str(video_id)}


async def _run_transcription(video_id: uuid.UUID):
    from db.database import AsyncSessionLocal
    async with AsyncSessionLocal() as db:
        result = await db.execute(select(ProjectVideo).where(ProjectVideo.id == video_id))
        video = result.scalar_one_or_none()
        if not video:
            return
        try:
            transcript, segments = await transcribe_video(video.source_file_path)
            video.transcript = transcript
            video.segments = segments
            video.status = "transcribed"
        except Exception as e:
            video.status = "error"
        await db.commit()


@router.get("/{video_id}/status")
async def get_transcription_status(video_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(ProjectVideo).where(ProjectVideo.id == video_id))
    video = result.scalar_one_or_none()
    if not video:
        raise HTTPException(status_code=404, detail="Video not found")
    return {
        "status": video.status,
        "has_transcript": video.transcript is not None,
        "segment_count": len(video.segments or []),
    }
