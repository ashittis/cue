"""Shared loaders for the ProjectBible + CreativeBrief.

Both the Pipeline B b-roll path (api/broll.py) and the Pipeline A storyboard path
(api/script.py) need the bible with every nested relationship eagerly loaded so the
6-layer composer can read .characters / .locations / .props without lazy-load errors
on a closed async session. Keep the eager-load list in one place.
"""

from sqlalchemy import select
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession

from models.project import (
    ProjectBible, CreativeBrief,
    BibleCharacter, BibleLocation,
)

# Eager-load every relationship the composer / ref builder touches.
BIBLE_LOAD = [
    selectinload(ProjectBible.characters).selectinload(BibleCharacter.photos),
    selectinload(ProjectBible.locations).selectinload(BibleLocation.photos),
    selectinload(ProjectBible.props),
]


async def fetch_bible(project_id, db: AsyncSession) -> ProjectBible | None:
    """Fetch the bible with all nested relationships eagerly loaded."""
    result = await db.execute(
        select(ProjectBible)
        .where(ProjectBible.project_id == project_id)
        .options(*BIBLE_LOAD)
    )
    return result.scalar_one_or_none()


async def fetch_brief(project_id, db: AsyncSession) -> CreativeBrief | None:
    """Fetch the Creative Brief so the composer can inject locale/casting."""
    result = await db.execute(
        select(CreativeBrief).where(CreativeBrief.project_id == project_id)
    )
    return result.scalar_one_or_none()
