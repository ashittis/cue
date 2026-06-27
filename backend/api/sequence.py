"""
Sequence API (Pipeline C) — turn one long-form upload into MANY auto-edited shorts.

  POST   /sequence/{video_id}/discover   → background: transcribe (if needed) → enrich
                                            → discover moments → materialize a child clip
                                            (vertical EDL) per moment → proxy-render each.
  GET    /sequence/{video_id}/clips       → the discovered clips (gallery), newest first.
  PATCH  /sequence/clip/{clip_id}         → {kept: bool} curation toggle.
  DELETE /sequence/clip/{clip_id}         → discard a clip.

A "clip" is a child ProjectVideo sharing the source's file (parent_video_id set) whose
edl is trimmed to the moment's [start, end]. This lets the existing EDL studio + renderer
(assembly_edl) edit and export each clip with no changes.

Progress streams over /ws/{source_video_id}:
  {type:"progress", step, status, detail}   — phase updates (transcribe / discover / edit)
  {type:"clip_ready", clip:{...}}            — one finished clip (gallery appends live)
  {type:"discovery_done", count}            — all clips materialized
"""

from __future__ import annotations

import logging
import uuid
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.attributes import flag_modified

from db.database import get_db
from models.project import ProjectVideo, CreativeBrief
from utils.config import settings

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/sequence", tags=["sequence"])


class DiscoverRequest(BaseModel):
    max_clips: int = 30


def _clip_dict(v: ProjectVideo) -> dict:
    meta = v.clip_meta or {}
    start = float(meta.get("start", 0) or 0)
    end = float(meta.get("end", 0) or 0)
    return {
        "id": str(v.id),
        "parent_video_id": str(v.parent_video_id) if v.parent_video_id else None,
        "title": meta.get("title") or v.title,
        "hook": meta.get("hook", ""),
        "score": meta.get("score", 0),
        "reason": meta.get("reason", ""),
        "use_case": meta.get("use_case"),
        "start": start,
        "end": end,
        "duration": round(end - start, 3),
        "kept": meta.get("kept", True),
        "status": v.status,
        "proxy_url": v.proxy_url,
        "preview_url": v.preview_url,
    }


@router.post("/{video_id}/discover")
async def start_discovery(
    video_id: uuid.UUID,
    body: DiscoverRequest,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(ProjectVideo).where(ProjectVideo.id == video_id))
    video = result.scalar_one_or_none()
    if not video:
        raise HTTPException(status_code=404, detail="Video not found")
    if not video.source_file_path:
        raise HTTPException(status_code=409, detail="Upload a source video before discovery")

    video.status = "analysing"
    await db.commit()

    background_tasks.add_task(_run_discovery, video_id, body.max_clips)
    return {"status": "discovering", "video_id": str(video_id)}


async def _run_discovery(video_id: uuid.UUID, max_clips: int) -> None:
    from db.database import AsyncSessionLocal
    from api.ws import broadcast, broadcast_progress
    from services.transcription import transcribe_video
    from services.intelligence import analyse_segments
    from services.clip_discovery import discover_moments

    from services.clip_understanding import analyse_source_video

    vid = str(video_id)
    async with AsyncSessionLocal() as db:
        result = await db.execute(select(ProjectVideo).where(ProjectVideo.id == video_id))
        video = result.scalar_one_or_none()
        if not video:
            return

        brief_res = await db.execute(
            select(CreativeBrief).where(CreativeBrief.project_id == video.project_id)
        )
        brief = brief_res.scalar_one_or_none()
        archetype = brief.archetype if brief else None

        try:
            moments = None

            # Fast path: one Gemini pass watches the footage and returns the
            # transcript, segments, AND the clip-worthy moments together — moments are
            # chosen by what is said AND shown.
            if settings.CLIP_VIDEO_ANALYSIS and settings.GOOGLE_CLOUD_PROJECT:
                await broadcast_progress(vid, "analyse", "processing", "Watching the video…")
                analysed = await analyse_source_video(
                    video.source_file_path, archetype, brief, max_clips=max_clips
                )
                if analysed:
                    video.transcript = analysed["transcript"]
                    video.segments = analysed["segments"]
                    flag_modified(video, "transcript")
                    flag_modified(video, "segments")
                    await db.commit()
                    moments = analysed["moments"]

            # Fallback path: transcribe → enrich → discover (text-only). Also runs when
            # the video pass watched the footage but surfaced no moments (e.g. sparse
            # speech) — we still have its segments, so discovery gets a second chance
            # and the deterministic stub guarantees at least one candidate.
            if not moments:
                if not video.segments:
                    await broadcast_progress(vid, "transcribe", "processing", "Transcribing source…")
                    transcript, segments = await transcribe_video(video.source_file_path)
                    video.transcript = transcript
                    video.segments = segments
                    flag_modified(video, "transcript")
                    flag_modified(video, "segments")
                    await db.commit()

                await broadcast_progress(vid, "analyse", "processing", "Analysing for highlights…")
                enriched = await analyse_segments(video.segments or [], video.transcript, archetype)
                video.segments = enriched
                flag_modified(video, "segments")
                await db.commit()

                await broadcast_progress(vid, "discover", "processing", "Finding clip-worthy moments…")
                moments = await discover_moments(
                    video.transcript, enriched, archetype, brief, max_clips=max_clips
                )

            if not moments:
                video.status = "analysed"
                await db.commit()
                await broadcast(vid, {"type": "discovery_done", "count": 0})
                return

            # 4) Materialize a child clip (vertical EDL) per moment, then proxy-render it.
            await broadcast_progress(
                vid, "edit", "processing", f"Auto-editing {len(moments)} clips…"
            )
            made = await _materialize_clips(db, video, brief, moments, archetype)

            video.status = "analysed"
            await db.commit()
            await broadcast(vid, {"type": "discovery_done", "count": made})
            await broadcast_progress(vid, "edit", "complete", f"{made} clips ready")
        except Exception as e:
            logger.warning("[sequence] discovery failed for %s: %s", video_id, e, exc_info=True)
            video.status = "error"
            await db.commit()
            await broadcast_progress(vid, "discover", "error", str(e)[:200])


async def _materialize_clips(db, source: ProjectVideo, brief, moments: list[dict],
                             archetype: Optional[str]) -> int:
    """Create one child ProjectVideo per moment with a trimmed vertical EDL, render a
    proxy preview, and broadcast each as it lands so the gallery fills progressively."""
    import asyncio
    from api.ws import broadcast
    from services.edl_builder import build_clip_edl
    from services import archetypes
    from services.assembly_edl import render_edl

    use_case = archetype
    intensity = archetypes.resolve_intensity(archetype, brief.intensity if brief else None)
    loop = asyncio.get_event_loop()
    made = 0

    for i, m in enumerate(moments):
        try:
            clip = ProjectVideo(
                project_id=source.project_id,
                parent_video_id=source.id,
                position=1000 + i,  # keep clips after any real source slots
                title=m.get("title") or f"Clip {i + 1}",
                status="rendering",
                source_file_path=source.source_file_path,  # shared file on disk
                transcript=source.transcript,               # full transcript; EDL slices it
                clip_meta={
                    "start": m["start"], "end": m["end"], "title": m.get("title"),
                    "hook": m.get("hook", ""), "score": m.get("score", 0),
                    "reason": m.get("reason", ""), "keywords": m.get("keywords", []),
                    "use_case": use_case, "kept": True,
                },
            )
            # Build the trimmed vertical EDL (sync — shells out to ffprobe).
            edl = await loop.run_in_executor(
                None, build_clip_edl, clip, m["start"], m["end"], brief, settings
            )
            clip.edl = edl
            clip.edl_version = 0
            clip.edl_origin = "auto"
            db.add(clip)
            await db.commit()
            await db.refresh(clip)

            # Auto-edit = render a proxy preview so the gallery shows a watchable clip.
            try:
                result = await render_edl(
                    clip, clip.render_spec or {}, settings, archetype, intensity, proxy=True
                )
                clip.proxy_url = result["outputs"][0] if result.get("outputs") else None
            except Exception as re:
                logger.warning("[sequence] proxy render failed for clip %s: %s", clip.id, re)
            clip.status = "ready"
            await db.commit()
            made += 1
            await broadcast(str(source.id), {"type": "clip_ready", "clip": _clip_dict(clip)})
        except Exception as ce:
            logger.warning("[sequence] failed to materialize moment %s: %s", i, ce)
            await db.rollback()

    return made


@router.get("/{video_id}/clips")
async def list_clips(video_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    """Discovered clips for a source video, highest score first."""
    src = (await db.execute(
        select(ProjectVideo).where(ProjectVideo.id == video_id)
    )).scalar_one_or_none()
    if not src:
        raise HTTPException(status_code=404, detail="Video not found")

    res = await db.execute(
        select(ProjectVideo).where(ProjectVideo.parent_video_id == video_id)
    )
    clips = [_clip_dict(v) for v in res.scalars().all()]
    clips.sort(key=lambda c: c.get("score", 0), reverse=True)
    return {"status": src.status, "source_video_id": str(video_id), "clips": clips}


class ClipPatch(BaseModel):
    kept: bool


@router.patch("/clip/{clip_id}")
async def patch_clip(clip_id: uuid.UUID, body: ClipPatch, db: AsyncSession = Depends(get_db)):
    clip = (await db.execute(
        select(ProjectVideo).where(ProjectVideo.id == clip_id)
    )).scalar_one_or_none()
    if not clip or clip.parent_video_id is None:
        raise HTTPException(status_code=404, detail="Clip not found")
    meta = dict(clip.clip_meta or {})
    meta["kept"] = body.kept
    clip.clip_meta = meta
    flag_modified(clip, "clip_meta")
    await db.commit()
    return _clip_dict(clip)


@router.delete("/clip/{clip_id}", status_code=204)
async def delete_clip(clip_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    clip = (await db.execute(
        select(ProjectVideo).where(ProjectVideo.id == clip_id)
    )).scalar_one_or_none()
    if not clip or clip.parent_video_id is None:
        raise HTTPException(status_code=404, detail="Clip not found")
    await db.delete(clip)
    await db.commit()
