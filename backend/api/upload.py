import uuid
import os

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from db.database import get_db
from models.project import ProjectVideo
from services.file_storage import save_upload

router = APIRouter(prefix="/upload", tags=["upload"])

ALLOWED_VIDEO_TYPES = {"video/mp4", "video/quicktime", "video/x-msvideo", "video/webm", "video/mpeg"}
MAX_SIZE_MB = 2048  # 2 GB


@router.post("/{video_id}/source")
async def upload_source_video(
    video_id: uuid.UUID,
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
):
    if file.content_type and file.content_type not in ALLOWED_VIDEO_TYPES:
        raise HTTPException(status_code=400, detail=f"Unsupported type: {file.content_type}")

    result = await db.execute(select(ProjectVideo).where(ProjectVideo.id == video_id))
    video = result.scalar_one_or_none()
    if not video:
        raise HTTPException(status_code=404, detail="Video not found")

    path = await save_upload(file, subfolder=f"sources/{video_id}")
    video.source_file_path = path
    video.status = "uploaded"
    await db.commit()

    return {"video_id": video_id, "path": path, "status": "uploaded"}
