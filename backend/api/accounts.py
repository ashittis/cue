"""
Connected social accounts — Settings → Connected accounts.

Stores which platforms the user has linked so the publish scheduler can post on
their behalf. Connecting is a stub (no real OAuth — that needs business accounts +
app review); it persists a handle + a placeholder token so the schedule → publish
pipeline is gated on a real connection. Platform keys mirror render.PLATFORM_SPECS.
"""

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from db.database import get_db
from models.project import SocialAccount
from api.render import PLATFORM_SPECS

router = APIRouter(prefix="/accounts", tags=["accounts"])


class AccountOut(BaseModel):
    platform: str
    handle: str
    display_name: str | None
    status: str
    connected_at: datetime

    model_config = {"from_attributes": True}


class ConnectBody(BaseModel):
    handle: str
    display_name: str | None = None


@router.get("/social", response_model=list[AccountOut])
async def list_accounts(db: AsyncSession = Depends(get_db)):
    """Currently-connected accounts (the Settings page + the publish gate)."""
    rows = (
        await db.execute(
            select(SocialAccount).where(SocialAccount.status == "connected")
        )
    ).scalars().all()
    return list(rows)


@router.put("/social/{platform}", response_model=AccountOut)
async def connect_account(platform: str, body: ConnectBody, db: AsyncSession = Depends(get_db)):
    """Link (or re-link) a platform. Upsert on the unique platform row so a
    re-connect reuses it. Stub auth — stores a handle + placeholder token."""
    if platform not in PLATFORM_SPECS:
        raise HTTPException(status_code=400, detail=f"Unknown platform: {platform}")
    handle = body.handle.strip().lstrip("@")
    if not handle:
        raise HTTPException(status_code=400, detail="Handle is required")

    row = (
        await db.execute(select(SocialAccount).where(SocialAccount.platform == platform))
    ).scalar_one_or_none()
    if row is None:
        row = SocialAccount(platform=platform)
        db.add(row)
    row.handle = handle
    row.display_name = (body.display_name or "").strip() or None
    row.status = "connected"
    # Placeholder credential — a real OAuth token lands with the live adapters.
    row.access_token = f"stub-token::{platform}::{handle}"
    await db.commit()
    await db.refresh(row)
    return row


@router.delete("/social/{platform}")
async def disconnect_account(platform: str, db: AsyncSession = Depends(get_db)):
    """Unlink a platform (soft — flips status + clears the token). Scheduled posts
    to this platform will fail until it is reconnected."""
    row = (
        await db.execute(select(SocialAccount).where(SocialAccount.platform == platform))
    ).scalar_one_or_none()
    if row is not None:
        row.status = "disconnected"
        row.access_token = None
        await db.commit()
    return {"ok": True, "platform": platform}
