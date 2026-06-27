from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker
from sqlalchemy.orm import DeclarativeBase

from utils.config import settings

engine = create_async_engine(settings.DATABASE_URL, echo=False)
AsyncSessionLocal = async_sessionmaker(engine, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


# Additive columns that may be missing on databases created before the column was
# introduced. create_all() only creates missing TABLES — it never ALTERs existing
# ones — so new columns on existing tables need this. Postgres ADD COLUMN IF NOT
# EXISTS keeps it idempotent (no-op on fresh DBs), preserving the no-migration setup.
_ENSURE_COLUMNS = [
    ("project_videos", "edl", "JSON"),
    ("project_videos", "edl_version", "INTEGER DEFAULT 0"),
    ("project_videos", "edl_origin", "VARCHAR(10)"),
    ("project_videos", "proxy_url", "TEXT"),
    # Pipeline C (Sequence) — discovered clips are child ProjectVideos linked to
    # their source via parent_video_id; clip_meta carries the moment metadata.
    ("project_videos", "parent_video_id", "UUID REFERENCES project_videos(id) ON DELETE CASCADE"),
    ("project_videos", "clip_meta", "JSON"),
    # auto | manual — marks bible entities created by cast extraction vs by the
    # user, so re-extraction can skip manually-edited entities (see cast_extractor).
    ("bible_characters", "source", "VARCHAR(10)"),
    ("bible_locations", "source", "VARCHAR(10)"),
    ("bible_props", "source", "VARCHAR(10)"),
    ("bible_characters", "voice", "JSON"),
]


async def get_db() -> AsyncSession:
    async with AsyncSessionLocal() as session:
        yield session


async def init_db() -> None:
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        for table, column, coltype in _ENSURE_COLUMNS:
            await conn.execute(text(f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS {column} {coltype}"))
