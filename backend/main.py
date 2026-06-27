from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
import os

from db.database import init_db
from utils.config import settings
from api.health import router as health_router
from api.projects import router as projects_router
from api.bible import router as bible_router
from api.upload import router as upload_router
from api.transcribe import router as transcribe_router
from api.analyse import router as analyse_router
from api.beats import router as beats_router
from api.broll import router as broll_router
from api.voice import router as voice_router
from api.render import router as render_router
from api.ws import router as ws_router
from api.script import router as script_router
from api.memory import router as memory_router
from api.analytics import router as analytics_router
from api.brief import router as brief_router
from api.assemble import router as assemble_router
from api.sequence import router as sequence_router
from api.library import router as library_router
from api.edl import router as edl_router
from api.media import router as media_router
from api.publish import router as publish_router
from api.accounts import router as accounts_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    os.makedirs(settings.UPLOAD_DIR, exist_ok=True)
    if settings.PUBLISH_SCHEDULER_ENABLED:
        from services.publish_scheduler import start_scheduler, shutdown_scheduler
        start_scheduler()
        try:
            yield
        finally:
            shutdown_scheduler()
        return
    yield


app = FastAPI(title="Cue API", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.FRONTEND_URL],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health_router)
app.include_router(projects_router, prefix="/api")
app.include_router(bible_router, prefix="/api")
app.include_router(upload_router, prefix="/api")
app.include_router(transcribe_router, prefix="/api")
app.include_router(analyse_router, prefix="/api")
app.include_router(beats_router, prefix="/api")
app.include_router(broll_router, prefix="/api")
app.include_router(voice_router, prefix="/api")
app.include_router(render_router, prefix="/api")
app.include_router(ws_router)
app.include_router(script_router, prefix="/api")
app.include_router(memory_router, prefix="/api")
app.include_router(analytics_router, prefix="/api")
app.include_router(brief_router, prefix="/api")
app.include_router(assemble_router, prefix="/api")
app.include_router(sequence_router, prefix="/api")
app.include_router(library_router, prefix="/api")
app.include_router(edl_router, prefix="/api")
app.include_router(media_router, prefix="/api")
app.include_router(publish_router, prefix="/api")
app.include_router(accounts_router, prefix="/api")

# Serve uploaded files
os.makedirs(settings.UPLOAD_DIR, exist_ok=True)
app.mount("/uploads", StaticFiles(directory=settings.UPLOAD_DIR), name="uploads")
