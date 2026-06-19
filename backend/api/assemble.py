"""
Assemble API (Pipeline B, "assemble" input shape) — ingest MANY clips, analyse
each, score + select for the archetype, then sequence them into an arc.

  POST /api/assemble/{video_id}/clips    multi-file upload → background analyse+sequence
  GET  /api/assemble/{video_id}/sequence  the ordered sequence + metadata
"""

import os
import uuid
from typing import List

from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks, UploadFile, File
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from db.database import get_db
from models.project import ProjectVideo, CreativeBrief
from services.file_storage import save_upload
from utils.config import settings

router = APIRouter(prefix="/assemble", tags=["assemble"])


@router.post("/{video_id}/clips")
async def upload_clips(
    video_id: uuid.UUID,
    background_tasks: BackgroundTasks,
    files: List[UploadFile] = File(...),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(ProjectVideo).where(ProjectVideo.id == video_id))
    video = result.scalar_one_or_none()
    if not video:
        raise HTTPException(status_code=404, detail="Video not found")
    if not files:
        raise HTTPException(status_code=400, detail="No clips uploaded")

    saved: list[dict] = []
    for i, f in enumerate(files):
        url = await save_upload(f, subfolder=f"clips/{video_id}")
        disk = os.path.join(settings.UPLOAD_DIR, url.replace("/uploads/", ""))
        saved.append({"id": i, "path": disk, "url": url})

    video.status = "analysing"
    await db.commit()

    background_tasks.add_task(_run_assemble, video_id, saved)
    return {"status": "analysing", "video_id": str(video_id), "clips": len(saved)}


async def _run_assemble(video_id: uuid.UUID, clip_specs: list[dict]) -> None:
    from db.database import AsyncSessionLocal
    from sqlalchemy.orm.attributes import flag_modified
    from services.candidate_pool import from_clips
    from services.selection import annotate_and_select
    from services.sequencing import order

    async with AsyncSessionLocal() as db:
        result = await db.execute(select(ProjectVideo).where(ProjectVideo.id == video_id))
        video = result.scalar_one_or_none()
        if not video:
            return

        brief_res = await db.execute(select(CreativeBrief).where(CreativeBrief.project_id == video.project_id))
        brief = brief_res.scalar_one_or_none()
        archetype = brief.archetype if brief else None
        target_duration = (brief.output or {}).get("duration_target") if brief else None

        try:
            # 1) Analyse every clip → candidate pool
            pool = await from_clips(clip_specs)
            # 2) Score + select keepers for this archetype
            scored, sel_meta = annotate_and_select(pool, archetype, target_duration)
            keep_ids = set(sel_meta["selected_ids"])
            selected = [c for c in scored if c.get("id") in keep_ids]
            # 3) Sequence the keepers into an arc (energy arc + visual variety)
            ordered, seq_meta = order(selected, archetype, source_mode="assemble")

            video.segments = ordered  # the ordered sequence drives the timeline/preview
            video.render_spec = {
                **(video.render_spec or {}),
                "source_mode": "assemble",
                "candidate_pool": scored,
                "selection": sel_meta,
                "sequence": seq_meta,
            }
            video.status = "analysed"
            flag_modified(video, "segments")
            flag_modified(video, "render_spec")
            await db.commit()
        except Exception:
            import logging
            logging.getLogger(__name__).warning("[assemble] failed for %s", video_id, exc_info=True)
            video.status = "error"
            await db.commit()


@router.get("/{video_id}/sequence")
async def get_sequence(video_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(ProjectVideo).where(ProjectVideo.id == video_id))
    video = result.scalar_one_or_none()
    if not video:
        raise HTTPException(status_code=404, detail="Video not found")
    spec = video.render_spec or {}
    return {
        "status": video.status,
        "sequence": spec.get("sequence"),
        "selection": spec.get("selection"),
        "clips": video.segments or [],
    }
