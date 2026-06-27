"""
Creative Brief API (Layer 0) + Archetype registry.

  GET  /api/archetypes              → registry that drives the adaptive intake form
  GET  /api/brief/{project_id}      → brief (auto-creates a default if missing)
  PUT  /api/brief/{project_id}      → upsert the brief
  POST /api/brief/{project_id}/defaults → suggested pre-filled brief (archetype + brand memory)
"""

import uuid

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from db.database import get_db
from models.project import Project, CreativeBrief, ProjectBible
from services import archetypes
from services.creator_memory_service import save_brand_defaults, get_brand_defaults
from services.style_bible import propose_style, apply_to_bible

router = APIRouter(tags=["brief"])


# ── Schemas ───────────────────────────────────────────────────────────────────

class BriefUpdate(BaseModel):
    archetype: str | None = None
    source_mode: str | None = None
    intensity: float | None = None
    intent: dict | None = None
    audience: dict | None = None
    message: dict | None = None
    tone: dict | None = None
    brand: dict | None = None
    casting: dict | None = None
    output: dict | None = None


class DefaultsRequest(BaseModel):
    archetype: str = archetypes.DEFAULT_ARCHETYPE
    source_mode: str | None = None


def _serialize(brief: CreativeBrief) -> dict:
    a = archetypes.get_archetype(brief.archetype)
    return {
        "id": brief.id,
        "project_id": brief.project_id,
        "archetype": brief.archetype,
        "source_mode": brief.source_mode,
        "intensity": brief.intensity,
        "resolved_intensity": archetypes.resolve_intensity(brief.archetype, brief.intensity),
        "intent": brief.intent or {},
        "audience": brief.audience or {},
        "message": brief.message or {},
        "tone": brief.tone or {},
        "brand": brief.brand or {},
        "casting": brief.casting or {},
        "output": brief.output or {},
        # echo the active archetype profile so the form can render adaptively
        "archetype_profile": {"key": brief.archetype, **a},
        "intake_fields": archetypes.intake_fields(brief.archetype, brief.source_mode),
    }


# ── Archetype registry ────────────────────────────────────────────────────────

@router.get("/archetypes")
async def get_archetypes():
    """The taxonomy that drives the adaptive form and all pipelines. `sequence_use_cases`
    is the subset of archetype keys offered for Pipeline C's light use-case picker."""
    return {
        "version": archetypes.ARCHETYPES_VERSION,
        "archetypes": archetypes.list_archetypes(),
        "sequence_use_cases": archetypes.SEQUENCE_USE_CASES,
    }


# ── Brief CRUD ────────────────────────────────────────────────────────────────

async def _get_or_create_brief(project_id: uuid.UUID, db: AsyncSession) -> CreativeBrief:
    result = await db.execute(select(CreativeBrief).where(CreativeBrief.project_id == project_id))
    brief = result.scalar_one_or_none()
    if brief:
        return brief

    # Ensure the project exists before creating a brief for it
    proj = await db.execute(select(Project).where(Project.id == project_id))
    project = proj.scalar_one_or_none()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    # Pipeline type seeds the source_mode default (A → generate, C → sequence, B → mine)
    source_mode = {"A": "generate", "C": "sequence"}.get(project.pipeline_type, "mine")
    brief = CreativeBrief(project_id=project_id, source_mode=source_mode)
    db.add(brief)
    await db.commit()
    await db.refresh(brief)
    return brief


@router.get("/brief/{project_id}")
async def get_brief(project_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    brief = await _get_or_create_brief(project_id, db)
    return _serialize(brief)


@router.put("/brief/{project_id}")
async def update_brief(project_id: uuid.UUID, body: BriefUpdate, db: AsyncSession = Depends(get_db)):
    brief = await _get_or_create_brief(project_id, db)

    data = body.model_dump(exclude_unset=True)
    if "archetype" in data and data["archetype"] is not None:
        if data["archetype"] not in archetypes.ARCHETYPES:
            raise HTTPException(status_code=422, detail=f"Unknown archetype: {data['archetype']}")
    for field, value in data.items():
        setattr(brief, field, value)

    await db.commit()
    await db.refresh(brief)

    # Teach the creator's house defaults so the next project pre-fills (brand-memory loop)
    await save_brand_defaults(db, brief.audience, brief.brand, brief.casting)
    return _serialize(brief)


# ── Smart defaults (archetype + brand memory) ─────────────────────────────────

@router.post("/brief/{project_id}/defaults")
async def suggest_defaults(project_id: uuid.UUID, body: DefaultsRequest, db: AsyncSession = Depends(get_db)):
    """Return a suggested, pre-filled brief for an archetype so the form is ~90%
    one-click. Not persisted — the client PUTs it (possibly edited). Pulls
    per-brand learnings from CreatorMemory (namespaced by project)."""
    a = archetypes.get_archetype(body.archetype)

    # Pull the creator's house defaults to pre-fill (brand-memory loop).
    defaults = await get_brand_defaults(db)

    suggested = {
        "archetype": body.archetype,
        "source_mode": body.source_mode,
        "intensity": None,  # null → resolves to archetype default
        "resolved_intensity": a.get("default_intensity", 0.5),
        "intent": {"goal": None},
        "audience": defaults.get("audience", {"audience": None, "region": None, "locale": None, "language": None, "platforms": []}),
        "message": {"core_message": None, "cta": None, "must_say": [], "mandatory_claims": [], "banned_words": []},
        "tone": {"emotional_register": None, "pacing": a.get("default_pacing"), "visual_refs": []},
        "brand": defaults.get("brand", {"brand_voice": None, "caption_style": None, "watermark": False, "ai_disclosure": True}),
        "casting": defaults.get("casting", {}),
        "output": {
            "aspect_ratios": ["9:16"],
            "num_outputs": 1,
            "duration_target": a.get("duration_range", [30, 60])[1],
            "captions_language": None,
            "voice": None,
            "delivery_mode": "voiceover",  # voiceover narration | on-camera dialogue
        },
        "intake_fields": archetypes.intake_fields(body.archetype, body.source_mode),
        "archetype_profile": {"key": body.archetype, **a},
    }
    return suggested


# ── Style Bible (Pipeline A, v2 step 2) ───────────────────────────────────────

@router.post("/brief/{project_id}/style-bible")
async def generate_style_bible(project_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    """Propose a visual design system from the brief's locale + archetype and lock
    it into the ProjectBible (colour grade, lighting, mood, style preset)."""
    brief = await _get_or_create_brief(project_id, db)
    bible_res = await db.execute(select(ProjectBible).where(ProjectBible.project_id == project_id))
    bible = bible_res.scalar_one_or_none()

    proposal = propose_style(brief, brief.archetype)
    if bible:
        apply_to_bible(bible, proposal)
        await db.commit()
    return {"proposal": proposal, "applied": bool(bible)}
