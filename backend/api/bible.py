import uuid
from typing import List

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, BackgroundTasks
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from db.database import get_db
from models.project import ProjectBible, BibleCharacter, BibleCharacterPhoto, BibleLocation, BibleLocationPhoto, BibleProp
from services.file_storage import save_upload
from services.character_profile import generate_character_profile

router = APIRouter(prefix="/bible", tags=["bible"])


# ── Schemas ──────────────────────────────────────────────────────────────────

class BibleStyleUpdate(BaseModel):
    style_preset: str | None = None
    palette_intent: str | None = None
    tone: str | None = None
    mood: str | None = None
    avoid: str | None = None


class CharacterCreate(BaseModel):
    name: str
    description: str | None = None


class CharacterOut(BaseModel):
    id: uuid.UUID
    name: str
    description: str | None
    profile: dict | None
    photos: List[dict]
    model_config = {"from_attributes": True}


class LocationCreate(BaseModel):
    name: str
    description: str | None = None


class LocationOut(BaseModel):
    id: uuid.UUID
    name: str
    description: str | None
    environment_desc: str | None
    photos: List[dict]
    model_config = {"from_attributes": True}


class PropCreate(BaseModel):
    name: str
    description: str | None = None


class PropOut(BaseModel):
    id: uuid.UUID
    name: str
    description: str | None
    storage_path: str | None
    model_config = {"from_attributes": True}


class BibleOut(BaseModel):
    id: uuid.UUID
    project_id: uuid.UUID
    style_preset: str
    palette_intent: str | None
    tone: str | None
    mood: str | None
    avoid: str | None
    characters: List[CharacterOut]
    locations: List[LocationOut]
    props: List[PropOut]
    model_config = {"from_attributes": True}


# ── Helpers ───────────────────────────────────────────────────────────────────

async def get_bible_or_404(project_id: uuid.UUID, db: AsyncSession) -> ProjectBible:
    result = await db.execute(
        select(ProjectBible)
        .options(
            selectinload(ProjectBible.characters).selectinload(BibleCharacter.photos),
            selectinload(ProjectBible.locations).selectinload(BibleLocation.photos),
            selectinload(ProjectBible.props),
        )
        .where(ProjectBible.project_id == project_id)
    )
    bible = result.scalar_one_or_none()
    if not bible:
        raise HTTPException(status_code=404, detail="Bible not found")
    return bible


def _char_out(c: BibleCharacter) -> dict:
    return {
        "id": c.id,
        "name": c.name,
        "description": c.description,
        "profile": c.profile,
        "photos": [{"id": p.id, "storage_path": p.storage_path, "is_primary": p.is_primary} for p in c.photos],
    }


def _loc_out(l: BibleLocation) -> dict:
    return {
        "id": l.id,
        "name": l.name,
        "description": l.description,
        "environment_desc": l.environment_desc,
        "photos": [{"id": p.id, "storage_path": p.storage_path} for p in l.photos],
    }


# ── Routes ────────────────────────────────────────────────────────────────────

@router.get("/{project_id}")
async def get_bible(project_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    bible = await get_bible_or_404(project_id, db)
    return {
        "id": bible.id,
        "project_id": bible.project_id,
        "style_preset": bible.style_preset,
        "palette_intent": bible.palette_intent,
        "tone": bible.tone,
        "mood": bible.mood,
        "avoid": bible.avoid,
        "characters": [_char_out(c) for c in bible.characters],
        "locations": [_loc_out(l) for l in bible.locations],
        "props": [{"id": p.id, "name": p.name, "description": p.description, "storage_path": p.storage_path} for p in bible.props],
    }


@router.patch("/{project_id}/style")
async def update_style(project_id: uuid.UUID, body: BibleStyleUpdate, db: AsyncSession = Depends(get_db)):
    bible = await get_bible_or_404(project_id, db)
    for field, val in body.model_dump(exclude_none=True).items():
        setattr(bible, field, val)
    await db.commit()
    return {"ok": True}


# Characters
@router.post("/{project_id}/characters", status_code=201)
async def create_character(project_id: uuid.UUID, body: CharacterCreate, db: AsyncSession = Depends(get_db)):
    bible = await get_bible_or_404(project_id, db)
    char = BibleCharacter(bible_id=bible.id, name=body.name, description=body.description)
    db.add(char)
    await db.commit()
    await db.refresh(char)
    return _char_out(char)


@router.patch("/{project_id}/characters/{char_id}")
async def update_character(project_id: uuid.UUID, char_id: uuid.UUID, body: CharacterCreate, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(BibleCharacter).where(BibleCharacter.id == char_id))
    char = result.scalar_one_or_none()
    if not char:
        raise HTTPException(status_code=404, detail="Character not found")
    char.name = body.name
    if body.description is not None:
        char.description = body.description
    await db.commit()
    return {"ok": True}


@router.delete("/{project_id}/characters/{char_id}", status_code=204)
async def delete_character(project_id: uuid.UUID, char_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(BibleCharacter).where(BibleCharacter.id == char_id))
    char = result.scalar_one_or_none()
    if not char:
        raise HTTPException(status_code=404, detail="Character not found")
    await db.delete(char)
    await db.commit()


@router.post("/{project_id}/characters/{char_id}/photos", status_code=201)
async def upload_character_photo(
    project_id: uuid.UUID,
    char_id: uuid.UUID,
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(BibleCharacter).options(selectinload(BibleCharacter.photos)).where(BibleCharacter.id == char_id)
    )
    char = result.scalar_one_or_none()
    if not char:
        raise HTTPException(status_code=404, detail="Character not found")

    path = await save_upload(file, subfolder=f"characters/{char_id}")
    is_primary = len(char.photos) == 0
    photo = BibleCharacterPhoto(character_id=char_id, storage_path=path, is_primary=is_primary)
    db.add(photo)
    await db.commit()
    await db.refresh(photo)
    return {"id": photo.id, "storage_path": path, "is_primary": is_primary}


@router.post("/{project_id}/characters/{char_id}/generate-profile")
async def generate_profile(
    project_id: uuid.UUID,
    char_id: uuid.UUID,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(BibleCharacter).options(selectinload(BibleCharacter.photos)).where(BibleCharacter.id == char_id)
    )
    char = result.scalar_one_or_none()
    if not char:
        raise HTTPException(status_code=404, detail="Character not found")
    if not char.photos:
        raise HTTPException(status_code=400, detail="Upload at least one photo first")

    primary = next((p for p in char.photos if p.is_primary), char.photos[0])
    profile = await generate_character_profile(primary.storage_path)
    char.profile = profile
    await db.commit()
    return {"profile": profile}


# Locations
@router.post("/{project_id}/locations", status_code=201)
async def create_location(project_id: uuid.UUID, body: LocationCreate, db: AsyncSession = Depends(get_db)):
    bible = await get_bible_or_404(project_id, db)
    loc = BibleLocation(bible_id=bible.id, name=body.name, description=body.description)
    db.add(loc)
    await db.commit()
    await db.refresh(loc)
    return _loc_out(loc)


@router.delete("/{project_id}/locations/{loc_id}", status_code=204)
async def delete_location(project_id: uuid.UUID, loc_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(BibleLocation).where(BibleLocation.id == loc_id))
    loc = result.scalar_one_or_none()
    if not loc:
        raise HTTPException(status_code=404, detail="Location not found")
    await db.delete(loc)
    await db.commit()


@router.post("/{project_id}/locations/{loc_id}/photos", status_code=201)
async def upload_location_photo(
    project_id: uuid.UUID,
    loc_id: uuid.UUID,
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(BibleLocation).where(BibleLocation.id == loc_id))
    loc = result.scalar_one_or_none()
    if not loc:
        raise HTTPException(status_code=404, detail="Location not found")
    path = await save_upload(file, subfolder=f"locations/{loc_id}")
    photo = BibleLocationPhoto(location_id=loc_id, storage_path=path)
    db.add(photo)
    await db.commit()
    return {"storage_path": path}


# Props
@router.post("/{project_id}/props", status_code=201)
async def create_prop(project_id: uuid.UUID, body: PropCreate, db: AsyncSession = Depends(get_db)):
    bible = await get_bible_or_404(project_id, db)
    prop = BibleProp(bible_id=bible.id, name=body.name, description=body.description)
    db.add(prop)
    await db.commit()
    await db.refresh(prop)
    return {"id": prop.id, "name": prop.name, "description": prop.description, "storage_path": prop.storage_path}


@router.delete("/{project_id}/props/{prop_id}", status_code=204)
async def delete_prop(project_id: uuid.UUID, prop_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(BibleProp).where(BibleProp.id == prop_id))
    prop = result.scalar_one_or_none()
    if not prop:
        raise HTTPException(status_code=404, detail="Prop not found")
    await db.delete(prop)
    await db.commit()
