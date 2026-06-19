import uuid
from datetime import datetime, timezone

from sqlalchemy import String, DateTime, Integer, ForeignKey, Text, JSON
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from db.database import Base


def utcnow():
    return datetime.now(timezone.utc)


class Project(Base):
    __tablename__ = "projects"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    pipeline_type: Mapped[str] = mapped_column(String(1), default="B")  # A or B
    status: Mapped[str] = mapped_column(String(50), default="draft")
    thumbnail_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    videos: Mapped[list["ProjectVideo"]] = relationship("ProjectVideo", back_populates="project", cascade="all, delete-orphan")
    bible: Mapped["ProjectBible | None"] = relationship("ProjectBible", back_populates="project", uselist=False, cascade="all, delete-orphan")
    brief: Mapped["CreativeBrief | None"] = relationship("CreativeBrief", back_populates="project", uselist=False, cascade="all, delete-orphan")


class ProjectVideo(Base):
    __tablename__ = "project_videos"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    project_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("projects.id", ondelete="CASCADE"))
    title: Mapped[str | None] = mapped_column(String(255), nullable=True)
    position: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(50), default="draft")
    source_file_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    preview_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    transcript: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    segments: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    render_spec: Mapped[dict | None] = mapped_column(JSON, nullable=True)

    # ── Pipeline B editor (EDL) ────────────────────────────────────────────────
    # The editable multi-track timeline. NULL until the studio first opens (then
    # lazily built from segments + render_spec). Once present it is the single
    # source of truth for render. Strictly additive — legacy paths run unchanged
    # when edl IS NULL.
    edl: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    edl_version: Mapped[int] = mapped_column(Integer, default=0)  # == edl["revision"]
    edl_origin: Mapped[str | None] = mapped_column(String(10), nullable=True)  # auto | edited
    proxy_url: Mapped[str | None] = mapped_column(Text, nullable=True)  # low-res preview render

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    project: Mapped["Project"] = relationship("Project", back_populates="videos")


class ProjectBible(Base):
    __tablename__ = "project_bibles"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    project_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("projects.id", ondelete="CASCADE"), unique=True)
    style_preset: Mapped[str] = mapped_column(String(50), default="production_ready")
    palette_intent: Mapped[str | None] = mapped_column(Text, nullable=True)
    tone: Mapped[str | None] = mapped_column(String(100), nullable=True)
    mood: Mapped[str | None] = mapped_column(Text, nullable=True)
    avoid: Mapped[str | None] = mapped_column(Text, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    project: Mapped["Project"] = relationship("Project", back_populates="bible")
    characters: Mapped[list["BibleCharacter"]] = relationship("BibleCharacter", back_populates="bible", cascade="all, delete-orphan")
    locations: Mapped[list["BibleLocation"]] = relationship("BibleLocation", back_populates="bible", cascade="all, delete-orphan")
    props: Mapped[list["BibleProp"]] = relationship("BibleProp", back_populates="bible", cascade="all, delete-orphan")


class BibleCharacter(Base):
    __tablename__ = "bible_characters"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    bible_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("project_bibles.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    profile: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    bible: Mapped["ProjectBible"] = relationship("ProjectBible", back_populates="characters")
    photos: Mapped[list["BibleCharacterPhoto"]] = relationship("BibleCharacterPhoto", back_populates="character", cascade="all, delete-orphan")


class BibleCharacterPhoto(Base):
    __tablename__ = "bible_character_photos"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    character_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("bible_characters.id", ondelete="CASCADE"))
    storage_path: Mapped[str] = mapped_column(Text, nullable=False)
    is_primary: Mapped[bool] = mapped_column(default=False)
    uploaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    character: Mapped["BibleCharacter"] = relationship("BibleCharacter", back_populates="photos")


class BibleLocation(Base):
    __tablename__ = "bible_locations"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    bible_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("project_bibles.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    environment_desc: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    bible: Mapped["ProjectBible"] = relationship("ProjectBible", back_populates="locations")
    photos: Mapped[list["BibleLocationPhoto"]] = relationship("BibleLocationPhoto", back_populates="location", cascade="all, delete-orphan")


class BibleLocationPhoto(Base):
    __tablename__ = "bible_location_photos"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    location_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("bible_locations.id", ondelete="CASCADE"))
    storage_path: Mapped[str] = mapped_column(Text, nullable=False)
    uploaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    location: Mapped["BibleLocation"] = relationship("BibleLocation", back_populates="photos")


class BibleProp(Base):
    __tablename__ = "bible_props"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    bible_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("project_bibles.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    storage_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    bible: Mapped["ProjectBible"] = relationship("ProjectBible", back_populates="props")


class CreatorMemory(Base):
    __tablename__ = "creator_memories"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    key: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    value: Mapped[dict] = mapped_column(JSON, nullable=False)
    category: Mapped[str] = mapped_column(String(100), default="general")
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_project_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class RepurposeAsset(Base):
    """Reusable footage/stock library (the /library page). Insertion intelligence
    retrieves from here (by keyword / perceptual hash) before generating."""

    __tablename__ = "repurpose_assets"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    label: Mapped[str] = mapped_column(String(255), nullable=False)
    storage_path: Mapped[str] = mapped_column(Text, nullable=False)
    kind: Mapped[str] = mapped_column(String(20), default="clip")  # clip | image
    tags: Mapped[str | None] = mapped_column(Text, nullable=True)  # comma-separated keywords
    ahash: Mapped[str | None] = mapped_column(String(20), nullable=True)  # 64-bit aHash as hex
    duration: Mapped[float | None] = mapped_column(nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class EDLVersion(Base):
    """Snapshot history of a video's EDL (autosave + manual saves), so a bad
    auto-edit pass or manual edit can be rolled back. Create-only table — picked
    up by create_all on startup, no migration. The restore UI is deferred, but the
    table ships now so history is captured from day one."""

    __tablename__ = "edl_versions"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    video_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("project_videos.id", ondelete="CASCADE"), index=True)
    revision: Mapped[int] = mapped_column(Integer, default=0)
    edl: Mapped[dict] = mapped_column(JSON, nullable=False)
    label: Mapped[str | None] = mapped_column(String(50), nullable=True)  # autosave | manual | pre-render
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class CreativeBrief(Base):
    """Layer 0 — the Creative Brief. Per-project intent that travels through both
    pipelines and configures them. 1:1 with Project (mirrors ProjectBible).

    First-class columns are the ones the pipelines branch on; the seven v2 intent
    groups are grouped JSON to keep the schema small and additive (no migrations —
    create_all only creates new tables, never alters existing ones)."""

    __tablename__ = "creative_briefs"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    project_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("projects.id", ondelete="CASCADE"), unique=True)

    # Pipelines branch on these → first-class columns
    archetype: Mapped[str] = mapped_column(String(50), default="brand_marketing")
    source_mode: Mapped[str | None] = mapped_column(String(20), nullable=True)  # generate | mine | assemble
    intensity: Mapped[float | None] = mapped_column(nullable=True)  # 0..1; null → archetype default

    # The seven intent groups (v2 Layer 0) as grouped JSON
    intent: Mapped[dict | None] = mapped_column(JSON, nullable=True)    # goal
    audience: Mapped[dict | None] = mapped_column(JSON, nullable=True)  # audience, region, locale, language, platforms[]
    message: Mapped[dict | None] = mapped_column(JSON, nullable=True)   # core_message, cta, must_say[], mandatory_claims[], banned_words[]
    tone: Mapped[dict | None] = mapped_column(JSON, nullable=True)      # emotional_register, pacing, visual_refs[]
    brand: Mapped[dict | None] = mapped_column(JSON, nullable=True)     # logo, fonts, colours, caption_style, brand_voice, watermark, ai_disclosure
    casting: Mapped[dict | None] = mapped_column(JSON, nullable=True)   # apparent_age, regional_appearance, wardrobe, settings, signage, vehicles, music_genre
    output: Mapped[dict | None] = mapped_column(JSON, nullable=True)    # aspect_ratios[], num_outputs, duration_target, captions_language, voice

    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    project: Mapped["Project"] = relationship("Project", back_populates="brief")
