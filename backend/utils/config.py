# pyrefly: ignore [missing-import]
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    DATABASE_URL: str = "postgresql+asyncpg://postgres:password@localhost:5432/cue"
    FRONTEND_URL: str = "http://localhost:3001"
    UPLOAD_DIR: str = "./uploads"

    OPENAI_API_KEY: str = ""
    ASSEMBLYAI_API_KEY: str = ""
    ELEVENLABS_API_KEY: str = ""
    KLING_API_KEY: str = ""
    GOOGLE_CLOUD_PROJECT: str = ""
    GOOGLE_CLOUD_LOCATION: str = "global"
    GOOGLE_GENAI_USE_VERTEXAI: str = "true"

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()
