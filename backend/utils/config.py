# pyrefly: ignore [missing-import]
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    DATABASE_URL: str = "postgresql+asyncpg://postgres:password@localhost:5432/cue"
    FRONTEND_URL: str = "http://localhost:3001"
    UPLOAD_DIR: str = "./uploads"

    OPENAI_API_KEY: str = ""
    ELEVENLABS_API_KEY: str = ""
    KLING_API_KEY: str = ""
    GOOGLE_CLOUD_PROJECT: str = ""
    GOOGLE_CLOUD_LOCATION: str = "global"
    GOOGLE_GENAI_USE_VERTEXAI: str = "true"

    # Video understanding (transcription + moment discovery + clip storyboard) runs
    # entirely on Gemini watching the footage — no separate speech-to-text provider.
    # On by default whenever GOOGLE_CLOUD_PROJECT is set; with no project it falls
    # back to a deterministic offline stub. Gemini's video timestamps are ~second-
    # level (vs word-level), which we accept for cut points.
    CLIP_VIDEO_ANALYSIS: bool = True
    GEMINI_VIDEO_MODEL: str = "gemini-2.5-flash"
    # Long-form sources (podcasts/interviews) are too big for inline bytes, so they
    # are uploaded to this GCS bucket and passed to Gemini as a gs:// URI. Short
    # clips (Pipeline B windows) always go inline and never need a bucket.
    GCS_BUCKET: str = ""
    # Files at or below this size (MB) are sent to Gemini inline; larger ones route
    # through GCS (or an ffmpeg downscale when no bucket is configured).
    GEMINI_INLINE_MAX_MB: int = 18

    # Reference-conditioned image generation. "off" → text-only (canonical profile
    # reused across beats). "openai_edit" → gpt-image-1 images.edit with the entity's
    # reference photo. "imagen_subject" → Imagen 3 subject-reference. Off by default
    # because the edit/subject endpoints need org verification and tuning.
    REFERENCE_IMAGE_MODE: str = "off"  # off | openai_edit | imagen_subject
    # Max auto-retries when a storyboard beat fails Vision QC with a critical drift.
    STORYBOARD_QC_RETRY_CAP: int = 1

    # Per-beat image-to-video animation. "off" → static stills (Ken Burns). "veo" →
    # animate each storyboard still via Vertex Veo (reuses GOOGLE_CLOUD_PROJECT).
    # Off by default: Veo is slow, paid, and may not be enabled on the project.
    MOTION_VIDEO_MODE: str = "off"  # off | veo
    VEO_MODEL: str = "veo-3.1-generate-preview"
    VEO_RESOLUTION: str = "720p"  # 720p | 1080p

    # Pipeline B auto-flow. The frontend already chains upload → transcribe →
    # analyse; AUTO_GENERATE_BROLL completes the chain by pre-generating b-roll
    # previews for the selected/high-value opportunities at the tail of analysis, so
    # suggestion markers arrive "ready" (the user still approves to place them).
    # AUTO_BROLL_MAX caps images generated per analysis run.
    AUTO_GENERATE_BROLL: bool = True
    AUTO_BROLL_MAX: int = 6

    # Intelligence Calendar — auto-publishing. The in-process scheduler
    # (services/publish_scheduler.py) wakes every PUBLISH_POLL_SECONDS and publishes
    # any due publish_schedules rows. PUBLISH_PUBLISHER selects the implementation:
    # "stub" marks rows published + logs (no real upload); "live" routes to per-
    # platform OAuth adapters (not implemented yet — they raise NotImplementedError).
    # Disable the whole engine with PUBLISH_SCHEDULER_ENABLED=false (endpoints still
    # create rows; nothing auto-publishes).
    PUBLISH_SCHEDULER_ENABLED: bool = True
    PUBLISH_PUBLISHER: str = "stub"  # stub | live
    PUBLISH_POLL_SECONDS: int = 30

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()
