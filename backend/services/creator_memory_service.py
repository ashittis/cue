"""
Creator Memory — learns preferences and performance patterns across videos.

Memories are upserted by key so they accumulate and self-correct over time.
Each memory has a category for UI grouping:
  style       — preferred presets, palettes, tone
  content     — what topics/emotions perform well
  performance — measured averages and benchmarks
  preference  — explicit user-set preferences
"""

from __future__ import annotations

import logging
from collections import Counter
from typing import Any, Optional

from sqlalchemy import select, delete
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from models.project import CreatorMemory, ProjectVideo

logger = logging.getLogger(__name__)


def brand_key(project_id, suffix: str) -> str:
    """Namespace a memory key to a brand/project so brand memory does not leak
    across unrelated projects. CreatorMemory.key is globally unique, so without
    this every project would overwrite the same global keys."""
    return f"brand:{project_id}:{suffix}"


# House-style defaults shared across this creator's projects (the "next video
# inherits the brief" promise — you correct, you don't refill).
BRAND_DEFAULT = "brand:default:"


async def save_brand_defaults(db, audience=None, brand=None, casting=None) -> list[str]:
    """Persist the brief's reusable groups as the creator's house defaults."""
    saved: list[str] = []
    for name, val in (("audience", audience), ("brand", brand), ("casting", casting)):
        if val:  # only overwrite when there's something to remember
            await upsert_memory(db, BRAND_DEFAULT + name, val,
                                category="preference", note="Brand house default")
            saved.append(name)
    return saved


async def get_brand_defaults(db) -> dict:
    """Read the creator's house defaults for pre-filling a new brief."""
    out: dict = {}
    for name in ("audience", "brand", "casting"):
        r = await db.execute(select(CreatorMemory).where(CreatorMemory.key == BRAND_DEFAULT + name))
        m = r.scalar_one_or_none()
        if m:
            out[name] = m.value
    return out


async def upsert_memory(
    db: AsyncSession,
    key: str,
    value: Any,
    category: str = "general",
    note: Optional[str] = None,
    source_project_id=None,
) -> CreatorMemory:
    """Insert or update a memory by key."""
    stmt = (
        pg_insert(CreatorMemory)
        .values(
            key=key,
            value=value if isinstance(value, dict) else {"v": value},
            category=category,
            note=note,
            source_project_id=source_project_id,
        )
        .on_conflict_do_update(
            index_elements=["key"],
            set_={
                "value": value if isinstance(value, dict) else {"v": value},
                "note": note,
                "source_project_id": source_project_id,
            },
        )
        .returning(CreatorMemory)
    )
    result = await db.execute(stmt)
    await db.commit()
    return result.scalar_one()


async def get_all_memories(db: AsyncSession) -> list[CreatorMemory]:
    result = await db.execute(select(CreatorMemory).order_by(CreatorMemory.category, CreatorMemory.key))
    return list(result.scalars().all())


async def delete_memory(db: AsyncSession, key: str) -> bool:
    result = await db.execute(delete(CreatorMemory).where(CreatorMemory.key == key))
    await db.commit()
    return result.rowcount > 0


async def infer_memories_from_video(
    db: AsyncSession,
    video: ProjectVideo,
) -> list[str]:
    """Auto-generate creator memories from a video's analysed segments.
    Returns list of keys that were upserted."""
    segments = video.segments
    if not segments or not isinstance(segments, list):
        return []

    upserted: list[str] = []
    project_id = video.project_id
    bk = lambda s: brand_key(project_id, s)  # namespace all inferred keys to this brand

    # Collect per-segment metrics
    engagement_scores = []
    semantic_scores = []
    energy_scores = []
    emotions: list[str] = []
    seg_types: list[str] = []
    hook_scores = []
    broll_total = 0
    broll_generated = 0
    broll_qc_passed = 0

    for seg in segments:
        if not isinstance(seg, dict):
            continue
        seg_type = seg.get("segment_type") or seg.get("type") or "unknown"
        seg_types.append(seg_type)

        e = seg.get("engagement_score")
        if e is not None:
            engagement_scores.append(float(e))
            if seg_type == "hook":
                hook_scores.append(float(e))

        s = seg.get("semantic_density")
        if s is not None:
            semantic_scores.append(float(s))

        en = seg.get("energy")
        if en is not None:
            energy_scores.append(float(en))

        em = seg.get("emotion")
        if em:
            emotions.append(str(em).lower())

        for opp in seg.get("broll_opportunities", []):
            broll_total += 1
            if opp.get("generated_url"):
                broll_generated += 1
                qc = opp.get("qc")
                if qc and qc.get("passed"):
                    broll_qc_passed += 1

    if not engagement_scores:
        return []

    avg_eng = round(sum(engagement_scores) / len(engagement_scores), 3)
    await upsert_memory(
        db, bk("perf_avg_engagement"),
        {"v": avg_eng, "sample_size": len(engagement_scores)},
        category="performance",
        note=f"Average engagement across {len(engagement_scores)} segments",
        source_project_id=project_id,
    )
    upserted.append(bk("perf_avg_engagement"))

    if semantic_scores:
        avg_sem = round(sum(semantic_scores) / len(semantic_scores), 3)
        await upsert_memory(
            db, bk("perf_avg_semantic_density"),
            {"v": avg_sem, "sample_size": len(semantic_scores)},
            category="performance",
            note=f"Average semantic density across {len(semantic_scores)} segments",
            source_project_id=project_id,
        )
        upserted.append(bk("perf_avg_semantic_density"))

    if hook_scores:
        avg_hook = round(sum(hook_scores) / len(hook_scores), 3)
        await upsert_memory(
            db, bk("perf_hook_strength"),
            {"v": avg_hook, "sample_size": len(hook_scores)},
            category="performance",
            note=f"Average engagement score of hook segments",
            source_project_id=project_id,
        )
        upserted.append(bk("perf_hook_strength"))

    if emotions:
        top_emotion, count = Counter(emotions).most_common(1)[0]
        await upsert_memory(
            db, bk("content_top_emotion"),
            {"v": top_emotion, "count": count, "total": len(emotions)},
            category="content",
            note=f"Most frequent emotional tone in segments",
            source_project_id=project_id,
        )
        upserted.append(bk("content_top_emotion"))

    if seg_types:
        type_dist = dict(Counter(seg_types))
        await upsert_memory(
            db, bk("content_segment_type_distribution"),
            type_dist,
            category="content",
            note="Segment type distribution",
            source_project_id=project_id,
        )
        upserted.append(bk("content_segment_type_distribution"))

    if broll_total > 0:
        qc_rate = round(broll_qc_passed / max(broll_generated, 1), 3) if broll_generated else 0
        await upsert_memory(
            db, bk("perf_broll_qc_pass_rate"),
            {"v": qc_rate, "generated": broll_generated, "total": broll_total},
            category="performance",
            note="B-roll QC pass rate",
            source_project_id=project_id,
        )
        upserted.append(bk("perf_broll_qc_pass_rate"))

    logger.info("[creator_memory] Inferred %d memories from video %s", len(upserted), video.id)
    return upserted
