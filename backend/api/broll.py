import uuid
from typing import List

from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from sqlalchemy.orm.attributes import flag_modified
from sqlalchemy.ext.asyncio import AsyncSession

from db.database import get_db
from models.project import (
    ProjectVideo, ProjectBible, CreativeBrief,
    BibleCharacter, BibleCharacterPhoto,
    BibleLocation, BibleLocationPhoto,
)
from services.broll_prompt_composer import compose_broll_prompt
from services.broll_generator import generate_broll_for_opportunity
from services.vision_qc import validate_shot, QCResult
from services.campaign_continuity import update_character_state
from services.bible_ref_builder import build_character_profiles_for_qc, build_character_ref_map

router = APIRouter(prefix="/broll", tags=["broll"])

_BIBLE_LOAD = [
    selectinload(ProjectBible.characters).selectinload(BibleCharacter.photos),
    selectinload(ProjectBible.locations).selectinload(BibleLocation.photos),
    selectinload(ProjectBible.props),
]


async def _fetch_bible(project_id, db: AsyncSession):
    """Fetch bible with all nested relationships eagerly loaded."""
    result = await db.execute(
        select(ProjectBible)
        .where(ProjectBible.project_id == project_id)
        .options(*_BIBLE_LOAD)
    )
    return result.scalar_one_or_none()


async def _fetch_brief(project_id, db: AsyncSession):
    """Fetch the Creative Brief so the composer can inject locale/casting."""
    result = await db.execute(select(CreativeBrief).where(CreativeBrief.project_id == project_id))
    return result.scalar_one_or_none()


class BrollRequest(BaseModel):
    segment_index: int
    opportunity_index: int
    override_prompt: str | None = None


@router.post("/{video_id}/generate")
async def generate_broll(
    video_id: uuid.UUID,
    body: BrollRequest,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(ProjectVideo).where(ProjectVideo.id == video_id))
    video = result.scalar_one_or_none()
    if not video:
        raise HTTPException(status_code=404, detail="Video not found")

    segments = video.segments or []
    if body.segment_index >= len(segments):
        raise HTTPException(status_code=400, detail="Segment index out of range")

    seg = segments[body.segment_index]
    opportunities = seg.get("broll_opportunities", [])
    if body.opportunity_index >= len(opportunities):
        raise HTTPException(status_code=400, detail="Opportunity index out of range")

    opp = opportunities[body.opportunity_index]

    # Eagerly load bible so compose_broll_prompt can access .characters / .locations
    bible = await _fetch_bible(video.project_id, db)
    brief = await _fetch_brief(video.project_id, db)

    if body.override_prompt:
        composed_prompt = body.override_prompt
        reference_image_paths: List[str] = []
    else:
        composed_prompt, reference_image_paths = await compose_broll_prompt(
            segment=seg,
            opportunity=opp,
            bible=bible,
            brief=brief,
        )

    # Pass project_id as UUID — background task re-fetches bible fresh
    background_tasks.add_task(
        _generate_and_store,
        video_id,
        body.segment_index,
        body.opportunity_index,
        composed_prompt,
        reference_image_paths,
        video.project_id,
    )
    return {
        "status": "generating",
        "prompt": composed_prompt,
        "reference_images": len(reference_image_paths),
    }


async def _generate_and_store(
    video_id: uuid.UUID,
    seg_idx: int,
    opp_idx: int,
    prompt: str,
    reference_image_paths: List[str],
    project_id: uuid.UUID,
) -> None:
    from db.database import AsyncSessionLocal

    async with AsyncSessionLocal() as db:
        result = await db.execute(select(ProjectVideo).where(ProjectVideo.id == video_id))
        video = result.scalar_one_or_none()
        if not video:
            return

        segments = list(video.segments or [])
        seg = segments[seg_idx]
        opps = list(seg.get("broll_opportunities", []))
        if opp_idx >= len(opps):
            return

        # Generate
        result_url = await generate_broll_for_opportunity(
            prompt=prompt,
            bible_ctx={},
            reference_image_paths=reference_image_paths,
        )

        # Fetch bible fresh (with eager loading) for QC + continuity
        bible = await _fetch_bible(project_id, db)

        # Vision QC — non-blocking, never fails the generation
        qc_result: QCResult | None = None
        if bible and result_url and not result_url.startswith("https://placehold.co"):
            import os
            from utils.config import settings
            if result_url.startswith("/uploads/"):
                local_path = os.path.join(settings.UPLOAD_DIR, result_url[len("/uploads/"):])
                if os.path.exists(local_path):
                    ref_map = build_character_ref_map(bible, prompt)
                    profiles = build_character_profiles_for_qc(bible, ref_map)
                    if profiles:
                        qc_result = await validate_shot(
                            image_path=local_path,
                            shot_index=opp_idx,
                            character_profiles=profiles,
                            scene_context=seg.get("text", "")[:100],
                        )

        # Update continuity state for each character used
        if bible and reference_image_paths:
            ref_map = build_character_ref_map(bible, prompt)
            for char_name in ref_map:
                update_character_state(project_id, char_name)

        # Store result
        opp = dict(opps[opp_idx])
        opp["generated_url"] = result_url
        opp["status"] = "ready"
        opp["composed_prompt"] = prompt
        if qc_result:
            opp["qc"] = qc_result.to_dict()
        opps[opp_idx] = opp
        seg = dict(seg)
        seg["broll_opportunities"] = opps
        segments[seg_idx] = seg
        video.segments = segments
        flag_modified(video, "segments")
        await db.commit()

        # Notify the EDL editor so the suggestion's preview updates live.
        try:
            from api.ws import broadcast
            await broadcast(str(video_id), {
                "type": "broll_ready",
                "segment_index": seg_idx,
                "opportunity_index": opp_idx,
                "generated_url": result_url,
                "qc": opp.get("qc"),
            })
        except Exception:
            pass
