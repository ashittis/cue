"""
Repurpose library API (the /library page) + insertion planning.

  POST   /api/library/upload                 add a reusable asset (clip/image)
  GET    /api/library                          list assets
  DELETE /api/library/{asset_id}               remove an asset
  POST   /api/library/plan-inserts/{video_id}  decide retrieve-vs-generate per opportunity
"""

import os
import uuid

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from db.database import get_db
from models.project import RepurposeAsset, ProjectVideo, CreativeBrief
from services.file_storage import save_upload
from services.insertion import plan_inserts
from utils.config import settings

router = APIRouter(prefix="/library", tags=["library"])


def _serialize(a: RepurposeAsset) -> dict:
    return {
        "id": str(a.id), "label": a.label, "storage_path": a.storage_path,
        "kind": a.kind, "tags": a.tags, "duration": a.duration,
    }


@router.post("/upload")
async def upload_asset(
    file: UploadFile = File(...),
    label: str = Form(...),
    tags: str = Form(""),
    db: AsyncSession = Depends(get_db),
):
    url = await save_upload(file, subfolder="library")
    disk = os.path.join(settings.UPLOAD_DIR, url.replace("/uploads/", ""))

    # Analyse for a perceptual hash + duration (ffmpeg-only, off the event loop)
    from services.clip_analysis import analyze_clip
    a = await analyze_clip(disk)
    is_image = (a.get("duration") or 0) < 0.05
    asset = RepurposeAsset(
        label=label,
        storage_path=url,
        kind="image" if is_image else "clip",
        tags=tags or None,
        ahash=format(a["ahash"], "x") if a.get("ahash") is not None else None,
        duration=a.get("duration"),
    )
    db.add(asset)
    await db.commit()
    await db.refresh(asset)
    return _serialize(asset)


@router.get("")
async def list_assets(db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(RepurposeAsset).order_by(RepurposeAsset.created_at.desc()))
    return [_serialize(a) for a in result.scalars().all()]


@router.delete("/{asset_id}", status_code=204)
async def delete_asset(asset_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(RepurposeAsset).where(RepurposeAsset.id == asset_id))
    asset = result.scalar_one_or_none()
    if not asset:
        raise HTTPException(status_code=404, detail="Asset not found")
    await db.delete(asset)
    await db.commit()


@router.post("/plan-inserts/{video_id}")
async def plan_video_inserts(video_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    """Decide, per b-roll opportunity, whether to RETRIEVE a library asset or
    GENERATE one. Stores the plan in render_spec['inserts']."""
    result = await db.execute(select(ProjectVideo).where(ProjectVideo.id == video_id))
    video = result.scalar_one_or_none()
    if not video:
        raise HTTPException(status_code=404, detail="Video not found")

    assets = [_serialize(a) for a in (await db.execute(select(RepurposeAsset))).scalars().all()]
    brief = (await db.execute(select(CreativeBrief).where(CreativeBrief.project_id == video.project_id))).scalar_one_or_none()
    archetype = brief.archetype if brief else None

    decisions = plan_inserts(video.segments or [], assets, archetype)
    from sqlalchemy.orm.attributes import flag_modified
    video.render_spec = {**(video.render_spec or {}), "inserts": decisions}
    flag_modified(video, "render_spec")
    await db.commit()

    retrieved = sum(1 for d in decisions if d["source"] == "retrieve")
    return {"inserts": decisions, "total": len(decisions), "retrieved": retrieved,
            "generated": len(decisions) - retrieved}
