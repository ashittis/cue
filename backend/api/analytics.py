"""
Real analytics computed from DB — no mock values.
Aggregates segment-level intelligence scores across all analysed videos.
"""

from collections import Counter

from fastapi import APIRouter, Depends
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from db.database import get_db
from models.project import Project, ProjectVideo, CreatorMemory

router = APIRouter(prefix="/analytics", tags=["analytics"])


@router.get("")
async def get_analytics(db: AsyncSession = Depends(get_db)):
    # Project counts
    proj_result = await db.execute(select(Project))
    projects = list(proj_result.scalars().all())
    total_projects = len(projects)
    pipeline_a = sum(1 for p in projects if p.pipeline_type == "A")
    pipeline_b = sum(1 for p in projects if p.pipeline_type == "B")

    # Video counts
    vid_result = await db.execute(select(ProjectVideo))
    videos = list(vid_result.scalars().all())
    total_videos = len(videos)
    ready_videos = sum(1 for v in videos if v.status in ("ready", "exported"))
    draft_videos = sum(1 for v in videos if v.status == "draft")

    # Segment-level aggregates
    engagement_all: list[float] = []
    semantic_all: list[float] = []
    hook_scores: list[float] = []
    emotions: list[str] = []
    seg_type_counter: Counter = Counter()
    broll_total = 0
    broll_generated = 0
    broll_qc_passed = 0
    videos_analysed = 0

    for video in videos:
        segs = video.segments
        if not segs or not isinstance(segs, list):
            continue
        videos_analysed += 1
        for seg in segs:
            if not isinstance(seg, dict):
                continue
            seg_type = seg.get("segment_type") or seg.get("type") or "unknown"
            seg_type_counter[seg_type] += 1

            e = seg.get("engagement_score")
            if e is not None:
                engagement_all.append(float(e))
                if seg_type == "hook":
                    hook_scores.append(float(e))

            s = seg.get("semantic_density")
            if s is not None:
                semantic_all.append(float(s))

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

    def avg(lst: list) -> float | None:
        return round(sum(lst) / len(lst), 3) if lst else None

    # Creator memory count
    mem_result = await db.execute(select(func.count()).select_from(CreatorMemory))
    memory_count = mem_result.scalar() or 0

    return {
        "projects": {
            "total": total_projects,
            "pipeline_a": pipeline_a,
            "pipeline_b": pipeline_b,
        },
        "videos": {
            "total": total_videos,
            "ready": ready_videos,
            "draft": draft_videos,
            "analysed": videos_analysed,
        },
        "intelligence": {
            "avg_engagement": avg(engagement_all),
            "avg_semantic_density": avg(semantic_all),
            "hook_strength": avg(hook_scores),
            "sample_segments": len(engagement_all),
            "top_emotion": Counter(emotions).most_common(1)[0][0] if emotions else None,
        },
        "broll": {
            "total_opportunities": broll_total,
            "generated": broll_generated,
            "qc_pass_rate": round(broll_qc_passed / max(broll_generated, 1), 3) if broll_generated else None,
        },
        "segment_types": dict(seg_type_counter),
        "creator_memory_count": memory_count,
    }
