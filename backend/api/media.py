"""
Media preview endpoints for the Pipeline B editor timeline — thumbnail filmstrips
and audio waveforms for a clip's source file. Both are cached to disk on first
request (uploads/thumbs, uploads/waveforms) and served as static files thereafter.

Source resolution mirrors assembly_edl._disk: an EDL source carries a `path` or a
`/uploads/...` url; we also fall back to the video's source_file_path so the strip
works before an EDL exists.
"""

import os
import uuid
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from db.database import get_db
from models.project import ProjectVideo
from utils.config import settings
from services.clip_analysis import probe_duration
from services.media_preview import build_filmstrip, build_waveform

router = APIRouter(prefix="/media", tags=["media"])


def _disk(url_or_path: Optional[str]) -> Optional[str]:
    """Resolve a stored url/path to an on-disk file (same logic as assembly_edl)."""
    if not url_or_path:
        return None
    if os.path.exists(url_or_path):
        return url_or_path
    p = os.path.join(settings.UPLOAD_DIR, url_or_path.replace("/uploads/", "").lstrip("/"))
    return p if os.path.exists(p) else None


def _resolve_source(video: ProjectVideo, source_id: Optional[str]) -> tuple[Optional[str], str]:
    """Return (disk_path, cache_key) for the requested source.

    cache_key is stable per source so the cached sprite/waveform is reused across
    requests. Falls back to the video's own source file when no source_id matches.
    """
    edl = video.edl or {}
    if source_id:
        for s in edl.get("sources", []):
            if s.get("id") == source_id:
                path = s.get("path") or _disk(s.get("url"))
                return path, source_id
    # Fall back to the raw uploaded source.
    return _disk(video.source_file_path), f"src_{video.id}"


async def _load_video(video_id: uuid.UUID, db: AsyncSession) -> ProjectVideo:
    result = await db.execute(select(ProjectVideo).where(ProjectVideo.id == video_id))
    video = result.scalar_one_or_none()
    if not video:
        raise HTTPException(status_code=404, detail="Video not found")
    return video


@router.get("/{video_id}/thumbnails")
async def get_thumbnails(
    video_id: uuid.UUID,
    source_id: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
):
    video = await _load_video(video_id, db)
    path, key = _resolve_source(video, source_id)
    if not path:
        raise HTTPException(status_code=404, detail="Source file not found")

    out_dir = os.path.join(settings.UPLOAD_DIR, "thumbs")
    out_path = os.path.join(out_dir, f"{key}.jpg")
    meta = build_filmstrip(path, out_path, probe_duration(path))
    if not meta:
        raise HTTPException(status_code=422, detail="Could not build filmstrip")

    return {
        "url": f"/uploads/thumbs/{key}.jpg",
        "frames": meta["frames"],
        "interval": meta["interval"],
        "height": meta["height"],
        "duration": meta["duration"],
    }


@router.get("/{video_id}/waveform")
async def get_waveform(
    video_id: uuid.UUID,
    source_id: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
):
    video = await _load_video(video_id, db)
    path, key = _resolve_source(video, source_id)
    if not path:
        raise HTTPException(status_code=404, detail="Source file not found")

    out_dir = os.path.join(settings.UPLOAD_DIR, "waveforms")
    out_path = os.path.join(out_dir, f"{key}.json")
    data = build_waveform(path, out_path, probe_duration(path))
    if data is None:
        raise HTTPException(status_code=422, detail="Could not build waveform")

    return {"peaks": data.get("peaks", []), "duration": data.get("duration", 0)}
