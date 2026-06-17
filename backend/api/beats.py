import uuid
import os
import asyncio

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from db.database import get_db
from models.project import ProjectVideo

router = APIRouter(prefix="/beats", tags=["beats"])

STUB_BEATS = {
    "bpm": 128.0,
    "beats": [0.47, 0.94, 1.41, 1.88, 2.34, 2.81, 3.28, 3.75, 4.22, 4.69],
    "downbeats": [0.47, 1.41, 2.34, 3.28, 4.22],
    "time_signature": "4/4",
    "_stub": True,
}


@router.get("/{video_id}")
async def get_beats(video_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(ProjectVideo).where(ProjectVideo.id == video_id))
    video = result.scalar_one_or_none()
    if not video:
        raise HTTPException(status_code=404, detail="Video not found")

    if not video.source_file_path:
        return STUB_BEATS

    try:
        beats = await _detect_beats(video.source_file_path)
        return beats
    except Exception:
        return STUB_BEATS


async def _detect_beats(file_path: str) -> dict:
    """
    Uses madmom for beat detection when available, otherwise returns stub.
    madmom requires numpy/scipy — detected at runtime to keep install optional.
    """
    try:
        import madmom  # type: ignore
        from utils.config import settings

        rel = file_path.replace("/uploads/", "")
        abs_path = os.path.join(settings.UPLOAD_DIR, rel)

        def _sync():
            proc = madmom.features.beats.RNNBeatProcessor()
            beat_times = madmom.features.beats.DBNBeatTrackingProcessor(fps=100)(proc(abs_path))
            downbeats = beat_times[::4].tolist() if len(beat_times) > 4 else beat_times.tolist()
            if len(beat_times) > 1:
                intervals = [beat_times[i + 1] - beat_times[i] for i in range(min(8, len(beat_times) - 1))]
                avg_interval = sum(intervals) / len(intervals)
                bpm = round(60.0 / avg_interval, 1)
            else:
                bpm = 120.0
            return {
                "bpm": bpm,
                "beats": beat_times.tolist(),
                "downbeats": downbeats,
                "time_signature": "4/4",
            }

        return await asyncio.get_event_loop().run_in_executor(None, _sync)
    except ImportError:
        await asyncio.sleep(0.1)
        return STUB_BEATS
