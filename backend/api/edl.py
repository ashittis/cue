"""
EDL API (Pipeline B v2 editor) — serve and persist the editable multi-track
timeline, plus drive the debounced low-res proxy preview.

  GET  /api/edl/{video_id}                 → the EDL (lazily built on first open)
  PUT  /api/edl/{video_id}                 → replace EDL (explicit save + snapshot)
  POST /api/edl/{video_id}/autosave        → debounced save (no snapshot)
  POST /api/edl/{video_id}/rebuild         → re-seed from analysis (revert-to-auto)
  POST /api/edl/{video_id}/proxy-render     → render a low-res preview (single-flight)
  GET  /api/edl/{video_id}/versions         → snapshot history (restore UI is later)

Invariants:
  - An EDL, once edited (edl_origin == "edited"), is NEVER auto-overwritten by a
    rebuild unless ?force=true (the explicit "revert to auto" action).
  - Proxy renders are single-flight per video: a new request supersedes the
    in-flight one so debounced edits can't swap a stale preview back in.
"""

from __future__ import annotations

import asyncio
import logging
import uuid
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Body
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.attributes import flag_modified

from db.database import get_db
from models.project import ProjectVideo, CreativeBrief, RepurposeAsset, EDLVersion
from utils.config import settings

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/edl", tags=["edl"])

# video_id -> in-flight proxy render task (single-flight; new request supersedes)
_proxy_tasks: dict[str, asyncio.Task] = {}


async def _load_video(db: AsyncSession, video_id: uuid.UUID) -> ProjectVideo:
    res = await db.execute(select(ProjectVideo).where(ProjectVideo.id == video_id))
    video = res.scalar_one_or_none()
    if not video:
        raise HTTPException(status_code=404, detail="Video not found")
    return video


async def _load_brief(db: AsyncSession, project_id: uuid.UUID) -> Optional[CreativeBrief]:
    res = await db.execute(select(CreativeBrief).where(CreativeBrief.project_id == project_id))
    return res.scalar_one_or_none()


async def _load_assets(db: AsyncSession) -> list[dict]:
    res = await db.execute(select(RepurposeAsset))
    return [{"id": str(a.id), "label": a.label, "tags": a.tags, "storage_path": a.storage_path}
            for a in res.scalars().all()]


def _validate_edl(edl: dict) -> None:
    if not isinstance(edl, dict):
        raise HTTPException(status_code=422, detail="EDL must be an object")
    for key in ("tracks", "items"):
        if not isinstance(edl.get(key), list):
            raise HTTPException(status_code=422, detail=f"EDL.{key} must be a list")


@router.get("/{video_id}")
async def get_edl(video_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    """Return the EDL. If none exists yet, lazily build the auto EDL from the
    analysis outputs and persist it — this is what makes the timeline appear
    within seconds of analysis completing."""
    video = await _load_video(db, video_id)
    if video.edl:
        return {"edl": video.edl, "version": video.edl_version,
                "origin": video.edl_origin or video.edl.get("origin"),
                "proxy_url": video.proxy_url}

    brief = await _load_brief(db, video.project_id)
    assets = await _load_assets(db)

    from services.edl_builder import build_edl
    loop = asyncio.get_event_loop()
    edl = await loop.run_in_executor(
        None, build_edl, video, video.render_spec or {}, brief, settings, assets
    )
    video.edl = edl
    video.edl_version = edl.get("revision", 0)
    video.edl_origin = "auto"
    flag_modified(video, "edl")
    await db.commit()
    return {"edl": edl, "version": video.edl_version, "origin": "auto", "proxy_url": video.proxy_url}


@router.get("/{video_id}/suggestions")
async def get_suggestions(video_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    """Just the opt-in suggestion markers — fetched after a `suggestions_updated`
    WS event so the editor refreshes markers without reloading (and overwriting) the
    whole EDL the user may be editing."""
    video = await _load_video(db, video_id)
    return {"suggestions": (video.edl or {}).get("suggestions", [])}


@router.put("/{video_id}")
async def put_edl(video_id: uuid.UUID, edl: dict = Body(..., embed=True), db: AsyncSession = Depends(get_db)):
    """Replace the EDL with a user-edited document (explicit save). Snapshots the
    previous revision into edl_versions so a bad edit can be rolled back."""
    _validate_edl(edl)
    video = await _load_video(db, video_id)

    # Snapshot the prior state before overwriting.
    if video.edl:
        db.add(EDLVersion(video_id=video.id, revision=video.edl_version, edl=video.edl, label="pre-save"))

    edl["origin"] = "edited"
    edl["revision"] = int(edl.get("revision", video.edl_version) or 0) + 1
    video.edl = edl
    video.edl_version = edl["revision"]
    video.edl_origin = "edited"
    flag_modified(video, "edl")
    await db.commit()
    return {"version": video.edl_version, "origin": "edited"}


@router.post("/{video_id}/autosave")
async def autosave_edl(video_id: uuid.UUID, edl: dict = Body(..., embed=True), db: AsyncSession = Depends(get_db)):
    """Debounced save — updates the EDL without a snapshot (keeps edl_versions lean;
    explicit saves and pre-render are the snapshot points)."""
    _validate_edl(edl)
    video = await _load_video(db, video_id)
    edl["origin"] = "edited"
    edl["revision"] = int(edl.get("revision", video.edl_version) or 0)
    video.edl = edl
    video.edl_version = edl["revision"]
    video.edl_origin = "edited"
    flag_modified(video, "edl")
    await db.commit()
    return {"version": video.edl_version, "origin": "edited"}


@router.post("/{video_id}/rebuild")
async def rebuild_edl(video_id: uuid.UUID, force: bool = False, db: AsyncSession = Depends(get_db)):
    """Re-seed the EDL from current analysis. Conservative: if the EDL has been
    edited, it is preserved unless force=true (the explicit revert-to-auto)."""
    video = await _load_video(db, video_id)
    if video.edl_origin == "edited" and not force:
        return {"edl": video.edl, "version": video.edl_version, "origin": "edited",
                "reconciled": False, "message": "Edited EDL preserved. Pass force=true to revert to auto."}

    brief = await _load_brief(db, video.project_id)
    assets = await _load_assets(db)
    from services.edl_builder import build_edl
    loop = asyncio.get_event_loop()
    edl = await loop.run_in_executor(
        None, build_edl, video, video.render_spec or {}, brief, settings, assets
    )
    if video.edl:
        db.add(EDLVersion(video_id=video.id, revision=video.edl_version, edl=video.edl, label="pre-revert"))
    video.edl = edl
    video.edl_version = 0
    video.edl_origin = "auto"
    flag_modified(video, "edl")
    await db.commit()
    return {"edl": edl, "version": 0, "origin": "auto", "reconciled": True}


@router.get("/{video_id}/versions")
async def list_versions(video_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    res = await db.execute(
        select(EDLVersion).where(EDLVersion.video_id == video_id).order_by(EDLVersion.created_at.desc())
    )
    return [{"id": str(v.id), "revision": v.revision, "label": v.label,
             "created_at": v.created_at.isoformat()} for v in res.scalars().all()]


@router.get("/{video_id}/silences")
async def get_silences(video_id: uuid.UUID, threshold: float = 0.6, db: AsyncSession = Depends(get_db)):
    """Silent gap ranges (from transcript word timings) the editor can ripple-cut.
    The cut itself is applied client-side as one EDL transform so it's undoable."""
    from services.cleanup import silence_ranges
    video = await _load_video(db, video_id)
    ranges = silence_ranges(video.transcript, threshold=threshold)
    removed = round(sum(b - a for a, b in ranges), 2)
    return {"ranges": ranges, "count": len(ranges), "removed_seconds": removed}


@router.get("/{video_id}/fillers")
async def get_fillers(video_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    """Filler-word spans (um/uh/you-know/…) the editor can ripple-cut. Each carries
    the matched word so the UI can let the user keep/drop individual hits."""
    from services.cleanup import filler_ranges
    video = await _load_video(db, video_id)
    hits = filler_ranges(video.transcript)
    removed = round(sum(h["end"] - h["start"] for h in hits), 2)
    return {"fillers": hits, "count": len(hits), "removed_seconds": removed}


@router.post("/{video_id}/proxy-render")
async def proxy_render(video_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    """Kick off a debounced low-res preview render. Single-flight: a new request
    supersedes any in-flight proxy so a later edit's preview always wins."""
    video = await _load_video(db, video_id)
    if not video.edl:
        raise HTTPException(status_code=409, detail="No EDL to render yet")

    vid = str(video_id)
    old = _proxy_tasks.get(vid)
    if old and not old.done():
        old.cancel()
    _proxy_tasks[vid] = asyncio.create_task(_run_proxy(video_id, video.edl_version))
    return {"status": "proxy_rendering", "version": video.edl_version}


async def _run_proxy(video_id: uuid.UUID, version: int) -> None:
    """Render a proxy preview off the request path; broadcast the swap over WS.
    Does NOT touch video.status (the proxy is a preview, not the final render)."""
    from db.database import AsyncSessionLocal
    from services import archetypes
    from services.assembly_edl import render_edl
    from api.ws import broadcast

    try:
        async with AsyncSessionLocal() as db:
            video = await _load_video(db, video_id)
            brief = await _load_brief(db, video.project_id)
            archetype = brief.archetype if brief else None
            intensity = archetypes.resolve_intensity(archetype, brief.intensity if brief else None)
            result = await render_edl(video, video.render_spec or {}, settings, archetype, intensity, proxy=True)
            video.proxy_url = result["outputs"][0] if result.get("outputs") else None
            await db.commit()
            await broadcast(str(video_id), {
                "type": "proxy_ready", "version": version, "proxy_url": video.proxy_url,
            })
    except asyncio.CancelledError:
        raise
    except Exception as e:
        logger.warning("[edl] proxy render failed for %s: %s", video_id, e)
        try:
            from api.ws import broadcast as _b
            await _b(str(video_id), {"type": "proxy_error", "version": version, "detail": str(e)[:200]})
        except Exception:
            pass
    finally:
        _proxy_tasks.pop(str(video_id), None)
