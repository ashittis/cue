import uuid
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from db.database import get_db
from models.project import ProjectVideo
from services.creator_memory_service import (
    upsert_memory, get_all_memories, delete_memory, infer_memories_from_video,
)

router = APIRouter(prefix="/memory", tags=["memory"])


class MemoryUpsert(BaseModel):
    key: str
    value: Any
    category: str = "preference"
    note: Optional[str] = None


@router.get("")
async def list_memories(db: AsyncSession = Depends(get_db)):
    memories = await get_all_memories(db)
    return [
        {
            "id": str(m.id),
            "key": m.key,
            "value": m.value,
            "category": m.category,
            "note": m.note,
            "updated_at": m.updated_at.isoformat(),
        }
        for m in memories
    ]


@router.post("")
async def set_memory(body: MemoryUpsert, db: AsyncSession = Depends(get_db)):
    m = await upsert_memory(db, body.key, body.value, body.category, body.note)
    return {"id": str(m.id), "key": m.key, "value": m.value}


@router.delete("/{key}")
async def remove_memory(key: str, db: AsyncSession = Depends(get_db)):
    deleted = await delete_memory(db, key)
    if not deleted:
        raise HTTPException(status_code=404, detail="Memory key not found")
    return {"deleted": key}


@router.post("/infer/{video_id}")
async def infer_from_video(video_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(ProjectVideo).where(ProjectVideo.id == video_id))
    video = result.scalar_one_or_none()
    if not video:
        raise HTTPException(status_code=404, detail="Video not found")
    if not video.segments:
        raise HTTPException(status_code=400, detail="Video has no analysed segments yet")
    keys = await infer_memories_from_video(db, video)
    return {"inferred": keys, "count": len(keys)}
