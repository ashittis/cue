"""
Intelligence Calendar — publish scheduling API.

CRUD over publish_schedules plus a small analytics-shell aggregate. The actual
timed auto-publish is driven by services/publish_scheduler.py; these endpoints only
manage the rows it scans. Platform keys mirror render.PLATFORM_SPECS.
"""

import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from db.database import get_db
from models.project import PublishSchedule, ProjectVideo
from api.render import PLATFORM_SPECS

router = APIRouter(prefix="/publish", tags=["publish"])

# A render must be in one of these states before it can be queued for publishing.
PUBLISHABLE_VIDEO_STATUSES = {"ready", "exported"}


class ScheduleCreate(BaseModel):
    video_id: uuid.UUID
    platform: str
    scheduled_at: datetime
    caption: str | None = None
    hashtags: str | None = None


class SchedulePatch(BaseModel):
    platform: str | None = None
    scheduled_at: datetime | None = None
    caption: str | None = None
    hashtags: str | None = None


class ScheduleOut(BaseModel):
    id: uuid.UUID
    video_id: uuid.UUID
    project_id: uuid.UUID
    platform: str
    scheduled_at: datetime
    status: str
    caption: str | None
    hashtags: str | None
    published_url: str | None
    error_message: str | None
    attempts: int
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


async def _get_schedule(schedule_id: uuid.UUID, db: AsyncSession) -> PublishSchedule:
    row = (
        await db.execute(select(PublishSchedule).where(PublishSchedule.id == schedule_id))
    ).scalar_one_or_none()
    if not row:
        raise HTTPException(status_code=404, detail="Schedule not found")
    return row


class PublishableVideoOut(BaseModel):
    id: uuid.UUID
    project_id: uuid.UUID
    title: str | None
    status: str
    preview_url: str | None

    model_config = {"from_attributes": True}


@router.get("/publishable-videos", response_model=list[PublishableVideoOut])
async def publishable_videos(
    project_id: uuid.UUID | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
):
    """Rendered videos eligible to be scheduled (the calendar's unscheduled rail)."""
    stmt = select(ProjectVideo).where(ProjectVideo.status.in_(PUBLISHABLE_VIDEO_STATUSES))
    if project_id is not None:
        stmt = stmt.where(ProjectVideo.project_id == project_id)
    stmt = stmt.order_by(ProjectVideo.updated_at.desc())
    rows = (await db.execute(stmt)).scalars().all()
    return list(rows)


@router.post("/schedule", response_model=ScheduleOut, status_code=201)
async def create_schedule(body: ScheduleCreate, db: AsyncSession = Depends(get_db)):
    if body.platform not in PLATFORM_SPECS:
        raise HTTPException(status_code=400, detail=f"Unknown platform: {body.platform}")

    video = (
        await db.execute(select(ProjectVideo).where(ProjectVideo.id == body.video_id))
    ).scalar_one_or_none()
    if not video:
        raise HTTPException(status_code=404, detail="Video not found")
    if video.status not in PUBLISHABLE_VIDEO_STATUSES:
        raise HTTPException(
            status_code=400,
            detail=f"Video is not ready to publish (status={video.status})",
        )

    schedule = PublishSchedule(
        video_id=video.id,
        project_id=video.project_id,
        platform=body.platform,
        scheduled_at=body.scheduled_at,
        caption=body.caption,
        hashtags=body.hashtags,
        status="scheduled",
    )
    db.add(schedule)
    await db.commit()
    await db.refresh(schedule)
    return schedule


@router.get("/schedules", response_model=list[ScheduleOut])
async def list_schedules(
    project_id: uuid.UUID | None = Query(default=None),
    from_: datetime | None = Query(default=None, alias="from"),
    to: datetime | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(PublishSchedule)
    if project_id is not None:
        stmt = stmt.where(PublishSchedule.project_id == project_id)
    if from_ is not None:
        stmt = stmt.where(PublishSchedule.scheduled_at >= from_)
    if to is not None:
        stmt = stmt.where(PublishSchedule.scheduled_at <= to)
    stmt = stmt.order_by(PublishSchedule.scheduled_at)
    rows = (await db.execute(stmt)).scalars().all()
    return list(rows)


@router.patch("/schedule/{schedule_id}", response_model=ScheduleOut)
async def update_schedule(schedule_id: uuid.UUID, body: SchedulePatch, db: AsyncSession = Depends(get_db)):
    schedule = await _get_schedule(schedule_id, db)
    if schedule.status != "scheduled":
        raise HTTPException(status_code=400, detail=f"Cannot edit a {schedule.status} schedule")
    if body.platform is not None:
        if body.platform not in PLATFORM_SPECS:
            raise HTTPException(status_code=400, detail=f"Unknown platform: {body.platform}")
        schedule.platform = body.platform
    if body.scheduled_at is not None:
        schedule.scheduled_at = body.scheduled_at
    if body.caption is not None:
        schedule.caption = body.caption
    if body.hashtags is not None:
        schedule.hashtags = body.hashtags
    await db.commit()
    await db.refresh(schedule)
    return schedule


@router.delete("/schedule/{schedule_id}", response_model=ScheduleOut)
async def cancel_schedule(schedule_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    schedule = await _get_schedule(schedule_id, db)
    if schedule.status in ("published", "publishing"):
        raise HTTPException(status_code=400, detail=f"Cannot cancel a {schedule.status} schedule")
    schedule.status = "canceled"
    await db.commit()
    await db.refresh(schedule)
    return schedule


@router.post("/schedule/{schedule_id}/publish-now", response_model=ScheduleOut)
async def publish_now(schedule_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    schedule = await _get_schedule(schedule_id, db)
    if schedule.status not in ("scheduled",):
        raise HTTPException(status_code=400, detail=f"Cannot publish a {schedule.status} schedule")
    # Bring the due time forward and run the publisher inline for immediate feedback.
    schedule.scheduled_at = datetime.now(timezone.utc)
    await db.commit()

    from services.publish_scheduler import publish_due
    await publish_due()

    await db.refresh(schedule)
    return schedule


@router.get("/analytics")
async def publish_analytics(
    project_id: uuid.UUID | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
):
    """Analytics shell — counts/queues from publish_schedules. Performance metrics
    (views/retention/CTR) are intentionally absent until a real collector lands;
    the frontend renders those as empty states."""
    stmt = select(PublishSchedule)
    if project_id is not None:
        stmt = stmt.where(PublishSchedule.project_id == project_id)
    rows = list((await db.execute(stmt)).scalars().all())

    by_status: dict[str, int] = {}
    by_platform: dict[str, int] = {}
    for r in rows:
        by_status[r.status] = by_status.get(r.status, 0) + 1
        by_platform[r.platform] = by_platform.get(r.platform, 0) + 1

    published = by_status.get("published", 0)
    failed = by_status.get("failed", 0)
    finished = published + failed

    return {
        "total": len(rows),
        "by_status": by_status,
        "by_platform": by_platform,
        "upcoming": by_status.get("scheduled", 0),
        "success_rate": round(published / finished, 3) if finished else None,
        # Performance metrics deferred — present as null so the UI shows empty states.
        "performance": {
            "views": None,
            "reach": None,
            "watch_time": None,
            "completion_rate": None,
            "ctr": None,
        },
    }
