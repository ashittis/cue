"""
In-process auto-publishing scheduler for the Intelligence Calendar.

Rather than registering one APScheduler job per schedule (APScheduler's SQLAlchemy
jobstore is sync-only and fights the async asyncpg engine), we run a single
recurring interval job that re-scans the publish_schedules table every
PUBLISH_POLL_SECONDS. The table is the durable source of truth, so schedules
survive restarts — on boot the next tick simply picks up anything already due.

Lifecycle: start_scheduler() / shutdown_scheduler() are called from main.py's
lifespan, guarded by settings.PUBLISH_SCHEDULER_ENABLED.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone

from sqlalchemy import select

logger = logging.getLogger("cue.publish_scheduler")

_scheduler = None  # AsyncIOScheduler | None


async def publish_due(now: datetime | None = None) -> int:
    """Publish every schedule that is due (status='scheduled', scheduled_at <= now).

    Each row is advanced to 'publishing' and committed before the (possibly slow)
    publish call, so a concurrent tick won't double-pick it. Returns the number of
    rows processed. Importable + callable inline (used by publish-now and tests)."""
    from db.database import AsyncSessionLocal
    from models.project import PublishSchedule, ProjectVideo, SocialAccount
    from services.publisher import get_publisher
    from utils.config import settings
    from api.ws import broadcast_progress

    now = now or datetime.now(timezone.utc)
    processed = 0

    async with AsyncSessionLocal() as db:
        result = await db.execute(
            select(PublishSchedule)
            .where(PublishSchedule.status == "scheduled")
            .where(PublishSchedule.scheduled_at <= now)
            .order_by(PublishSchedule.scheduled_at)
        )
        due = list(result.scalars().all())

        for schedule in due:
            processed += 1
            schedule.status = "publishing"
            schedule.attempts = (schedule.attempts or 0) + 1
            await db.commit()
            await broadcast_progress(schedule.video_id, "publish", "publishing", schedule.platform)

            try:
                # Gate on a linked account — you can queue a post, but it only
                # publishes once the platform is connected in Settings.
                account = (
                    await db.execute(
                        select(SocialAccount)
                        .where(SocialAccount.platform == schedule.platform)
                        .where(SocialAccount.status == "connected")
                    )
                ).scalar_one_or_none()
                if account is None:
                    schedule.status = "failed"
                    schedule.error_message = (
                        f"No connected {schedule.platform} account — link it in Settings to publish."
                    )
                    await db.commit()
                    await broadcast_progress(
                        schedule.video_id, "publish", schedule.status, schedule.error_message,
                    )
                    continue

                video = (
                    await db.execute(select(ProjectVideo).where(ProjectVideo.id == schedule.video_id))
                ).scalar_one_or_none()
                outcome = await get_publisher(settings).publish(schedule, video, settings)

                if outcome.ok:
                    schedule.status = "published"
                    schedule.published_url = outcome.published_url
                    schedule.error_message = None
                else:
                    schedule.status = "failed"
                    schedule.error_message = outcome.error
            except Exception as exc:  # one bad row must not stall the batch
                logger.exception("Publish failed for schedule %s", schedule.id)
                schedule.status = "failed"
                schedule.error_message = str(exc)

            await db.commit()
            await broadcast_progress(
                schedule.video_id, "publish", schedule.status, schedule.published_url or schedule.error_message or "",
            )

    if processed:
        logger.info("publish_due processed %d schedule(s)", processed)
    return processed


async def _tick() -> None:
    try:
        await publish_due()
    except Exception:  # never let a tick crash the scheduler thread
        logger.exception("publish scheduler tick failed")


def start_scheduler() -> None:
    """Start the recurring poll job. No-op if already running."""
    global _scheduler
    if _scheduler is not None:
        return
    from apscheduler.schedulers.asyncio import AsyncIOScheduler
    from utils.config import settings

    _scheduler = AsyncIOScheduler(timezone="UTC")
    _scheduler.add_job(
        _tick,
        "interval",
        seconds=max(5, settings.PUBLISH_POLL_SECONDS),
        id="publish_due",
        max_instances=1,
        coalesce=True,
    )
    _scheduler.start()
    logger.info("Publish scheduler started (every %ss)", settings.PUBLISH_POLL_SECONDS)


def shutdown_scheduler() -> None:
    global _scheduler
    if _scheduler is not None:
        _scheduler.shutdown(wait=False)
        _scheduler = None
