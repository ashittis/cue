import asyncio
import uuid

from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.attributes import flag_modified

from db.database import get_db
from models.project import ProjectVideo, RepurposeAsset
from services.intelligence import analyse_segments
from utils.config import settings

router = APIRouter(prefix="/analyse", tags=["analyse"])


class AnalyseRequest(BaseModel):
    archetype: str | None = None  # optional override; else the project brief's archetype


async def _load_assets(db: AsyncSession) -> list[dict]:
    res = await db.execute(select(RepurposeAsset))
    return [{"id": str(a.id), "label": a.label, "tags": a.tags, "storage_path": a.storage_path}
            for a in res.scalars().all()]


async def _refresh_edl_suggestions(db, video, brief, time_range=None) -> None:
    """After (re-)analysis, refresh the EDL's opt-in suggestion markers from the
    segments. Builds the auto EDL if the editor hasn't been opened yet; otherwise
    merges — preserving the user's approved/rejected decisions and items."""
    from services.edl_builder import build_edl, merge_suggestions
    assets = await _load_assets(db)
    if not video.edl:
        loop = asyncio.get_event_loop()
        video.edl = await loop.run_in_executor(
            None, build_edl, video, video.render_spec or {}, brief, settings, assets
        )
        video.edl_version = video.edl.get("revision", 0)
        video.edl_origin = "auto"
    else:
        merge_suggestions(video.edl, video.segments or [], assets, time_range)
    flag_modified(video, "edl")


@router.post("/{video_id}")
async def start_analysis(
    video_id: uuid.UUID,
    background_tasks: BackgroundTasks,
    body: AnalyseRequest | None = None,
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

    background_tasks.add_task(_run_analysis, video_id, body.archetype if body else None)
    return {"status": "analysing", "video_id": str(video_id)}


async def _run_analysis(video_id: uuid.UUID, archetype_override: str | None = None):
    from db.database import AsyncSessionLocal
    from models.project import CreativeBrief
    from services.selection import annotate_and_select
    async with AsyncSessionLocal() as db:
        result = await db.execute(select(ProjectVideo).where(ProjectVideo.id == video_id))
        video = result.scalar_one_or_none()
        if not video:
            return

        # Load the project's brief so analysis + selection are archetype-aware.
        brief_res = await db.execute(select(CreativeBrief).where(CreativeBrief.project_id == video.project_id))
        brief = brief_res.scalar_one_or_none()
        archetype = archetype_override or (brief.archetype if brief else None)
        target_duration = (brief.output or {}).get("duration_target") if brief else None

        try:
            enriched_segments = await analyse_segments(video.segments, video.transcript, archetype)
            # Score + select the keepers for this archetype (the "what's best" layer).
            scored, selection_meta = annotate_and_select(enriched_segments, archetype, target_duration)
            video.segments = scored
            video.render_spec = {**(video.render_spec or {}), "selection": selection_meta}
            video.status = "analysed"
            flag_modified(video, "segments")
            flag_modified(video, "render_spec")
            # Refresh the opt-in suggestion markers (does not auto-place anything).
            await _refresh_edl_suggestions(db, video, brief)
            await db.commit()
            try:
                from api.ws import broadcast
                await broadcast(str(video_id), {"type": "suggestions_updated"})
            except Exception:
                pass
            # Auto-infer creator memories from the newly enriched segments
            from services.creator_memory_service import infer_memories_from_video
            await infer_memories_from_video(db, video)
        except Exception:
            video.status = "error"
            await db.commit()


class SelectionRequest(BaseModel):
    start: float
    end: float
    archetype: str | None = None


@router.post("/{video_id}/selection")
async def analyse_selection(
    video_id: uuid.UUID,
    body: SelectionRequest,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
):
    """Analyse only the segments overlapping [start, end] — region-scoped
    understanding. Refreshes suggestion markers in that window only; existing
    markers and approved layers elsewhere are untouched."""
    result = await db.execute(select(ProjectVideo).where(ProjectVideo.id == video_id))
    video = result.scalar_one_or_none()
    if not video:
        raise HTTPException(status_code=404, detail="Video not found")
    if not video.segments:
        raise HTTPException(status_code=400, detail="Transcribe video first")
    if body.end <= body.start:
        raise HTTPException(status_code=400, detail="Invalid selection range")

    background_tasks.add_task(_run_selection_analysis, video_id, body.start, body.end, body.archetype)
    return {"status": "analysing_selection", "video_id": str(video_id), "range": [body.start, body.end]}


async def _run_selection_analysis(video_id: uuid.UUID, start: float, end: float, archetype_override: str | None):
    from db.database import AsyncSessionLocal
    from models.project import CreativeBrief
    async with AsyncSessionLocal() as db:
        result = await db.execute(select(ProjectVideo).where(ProjectVideo.id == video_id))
        video = result.scalar_one_or_none()
        if not video:
            return

        brief_res = await db.execute(select(CreativeBrief).where(CreativeBrief.project_id == video.project_id))
        brief = brief_res.scalar_one_or_none()
        archetype = archetype_override or (brief.archetype if brief else None)

        segs = list(video.segments or [])
        in_range = [i for i, s in enumerate(segs)
                    if float(s.get("start", 0)) < end and float(s.get("end", 0)) > start]
        if not in_range:
            return

        try:
            subset = [segs[i] for i in in_range]
            enriched = await analyse_segments(subset, video.transcript, archetype)
            for j, i in enumerate(in_range):
                segs[i] = enriched[j]
            video.segments = segs
            flag_modified(video, "segments")
            # Merge only the in-window markers; preserve decisions + everything else.
            await _refresh_edl_suggestions(db, video, brief, time_range=(start, end))
            await db.commit()
            try:
                from api.ws import broadcast
                await broadcast(str(video_id), {"type": "suggestions_updated", "range": [start, end]})
            except Exception:
                pass
        except Exception:
            import logging
            logging.getLogger(__name__).warning("[analyse_selection] failed for %s", video_id, exc_info=True)


@router.get("/{video_id}/segments")
async def get_segments(video_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(ProjectVideo).where(ProjectVideo.id == video_id))
    video = result.scalar_one_or_none()
    if not video:
        raise HTTPException(status_code=404, detail="Video not found")
    return {"segments": video.segments or [], "status": video.status}
