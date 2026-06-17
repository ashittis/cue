import uuid

from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from db.database import get_db
from models.project import ProjectVideo
from services.intelligence import analyse_segments

router = APIRouter(prefix="/analyse", tags=["analyse"])


@router.post("/{video_id}")
async def start_analysis(
    video_id: uuid.UUID,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(ProjectVideo).where(ProjectVideo.id == video_id))
    video = result.scalar_one_or_none()
    if not video:
        raise HTTPException(status_code=404, detail="Video not found")
    if not video.segments:
        raise HTTPException(status_code=400, detail="Transcribe video first")

    video.status = "analysing"
    await db.commit()

    background_tasks.add_task(_run_analysis, video_id)
    return {"status": "analysing", "video_id": str(video_id)}


async def _run_analysis(video_id: uuid.UUID):
    from db.database import AsyncSessionLocal
    async with AsyncSessionLocal() as db:
        result = await db.execute(select(ProjectVideo).where(ProjectVideo.id == video_id))
        video = result.scalar_one_or_none()
        if not video:
            return
        try:
            enriched_segments = await analyse_segments(video.segments, video.transcript)
            video.segments = enriched_segments
            video.status = "analysed"
            await db.commit()
            # Auto-infer creator memories from the newly enriched segments
            from sqlalchemy.orm.attributes import flag_modified
            flag_modified(video, "segments")
            from services.creator_memory_service import infer_memories_from_video
            await infer_memories_from_video(db, video)
        except Exception as e:
            video.status = "error"
            await db.commit()


@router.get("/{video_id}/segments")
async def get_segments(video_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(ProjectVideo).where(ProjectVideo.id == video_id))
    video = result.scalar_one_or_none()
    if not video:
        raise HTTPException(status_code=404, detail="Video not found")
    return {"segments": video.segments or [], "status": video.status}
