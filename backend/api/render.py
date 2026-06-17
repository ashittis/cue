import uuid
import asyncio
import os
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from db.database import get_db
from models.project import ProjectVideo

router = APIRouter(prefix="/render", tags=["render"])

PLATFORM_SPECS = {
    "instagram_reels": {"width": 1080, "height": 1920, "fps": 30, "max_duration": 90},
    "tiktok":          {"width": 1080, "height": 1920, "fps": 30, "max_duration": 180},
    "youtube_shorts":  {"width": 1080, "height": 1920, "fps": 60, "max_duration": 60},
    "twitter":         {"width": 1280, "height": 720,  "fps": 30, "max_duration": 140},
}

# Multi-format bundle: generates 9:16, 1:1, and 16:9 in one render job
FORMAT_BUNDLE = [
    {"suffix": "916", "w": 1080, "h": 1920},
    {"suffix": "11",  "w": 1080, "h": 1080},
    {"suffix": "169", "w": 1920, "h": 1080},
]


class RenderSpec(BaseModel):
    platform: str = "instagram_reels"
    caption_style: str = "karaoke"  # "karaoke" | "block" | "none"
    include_music: bool = False
    music_url: Optional[str] = None
    voice_url: Optional[str] = None
    broll_urls: List[str] = []
    multi_format: bool = False


class RenderRequest(BaseModel):
    spec: RenderSpec


@router.post("/{video_id}/start")
async def start_render(
    video_id: uuid.UUID,
    body: RenderRequest,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(ProjectVideo).where(ProjectVideo.id == video_id))
    video = result.scalar_one_or_none()
    if not video:
        raise HTTPException(status_code=404, detail="Video not found")

    spec = body.spec.model_dump()
    if spec["platform"] not in PLATFORM_SPECS:
        raise HTTPException(status_code=400, detail=f"Unknown platform: {spec['platform']}")

    video.render_spec = spec
    video.status = "rendering"
    await db.commit()

    background_tasks.add_task(_run_render, video_id, spec)
    return {"status": "rendering", "video_id": str(video_id)}


async def _run_render(video_id: uuid.UUID, spec: dict) -> None:
    from db.database import AsyncSessionLocal
    from utils.config import settings

    async with AsyncSessionLocal() as db:
        result = await db.execute(select(ProjectVideo).where(ProjectVideo.id == video_id))
        video = result.scalar_one_or_none()
        if not video or not video.source_file_path:
            return

        try:
            outputs = await _ffmpeg_render(video, spec, settings)
            video.preview_url = outputs[0] if outputs else None
            video.status = "ready"
        except Exception as e:
            import logging
            logging.getLogger(__name__).warning("[render] Failed: %s", e)
            video.status = "error"
        await db.commit()


async def _ffmpeg_render(video, spec: dict, settings) -> List[str]:
    platform = spec.get("platform", "instagram_reels")
    dims = PLATFORM_SPECS.get(platform, PLATFORM_SPECS["instagram_reels"])
    caption_style = spec.get("caption_style", "karaoke")
    multi_format = spec.get("multi_format", False)

    rel = (video.source_file_path or "").replace("/uploads/", "")
    input_path = os.path.join(settings.UPLOAD_DIR, rel)
    if not os.path.exists(input_path):
        raise FileNotFoundError(f"Source not found: {input_path}")

    output_dir = os.path.join(settings.UPLOAD_DIR, "renders")
    os.makedirs(output_dir, exist_ok=True)

    # Generate ASS captions if requested
    ass_path: Optional[str] = None
    if caption_style in ("karaoke", "block") and video.transcript:
        from services.ass_captions import generate_ass, words_from_transcript
        words = words_from_transcript(video.transcript)
        if words:
            ass_path = os.path.join(output_dir, f"captions_{video.id}.ass")
            generate_ass(words, caption_style=caption_style, output_path=ass_path)

    if multi_format:
        return await _render_multi_format(
            input_path, output_dir, str(video.id), ass_path, spec
        )
    else:
        w, h, fps = dims["width"], dims["height"], dims["fps"]
        out_file = f"render_{video.id}_{platform}.mp4"
        out_path = os.path.join(output_dir, out_file)
        await _run_ffmpeg(input_path, out_path, w, h, fps, ass_path, spec)
        return [f"/uploads/renders/{out_file}"]


async def _render_multi_format(
    input_path: str,
    output_dir: str,
    video_id: str,
    ass_path: Optional[str],
    spec: dict,
) -> List[str]:
    """Render 9:16, 1:1, and 16:9 in parallel."""
    tasks = []
    output_urls: List[str] = []
    for fmt in FORMAT_BUNDLE:
        out_file = f"render_{video_id}_{fmt['suffix']}.mp4"
        out_path = os.path.join(output_dir, out_file)
        tasks.append(_run_ffmpeg(input_path, out_path, fmt["w"], fmt["h"], 30, ass_path, spec))
        output_urls.append(f"/uploads/renders/{out_file}")
    await asyncio.gather(*tasks)
    return output_urls


async def _run_ffmpeg(
    input_path: str,
    output_path: str,
    w: int,
    h: int,
    fps: int,
    ass_path: Optional[str],
    spec: dict,
) -> None:
    """Build and run FFmpeg command with optional Ken Burns, ASS captions, sidechain ducking."""
    # Video filter chain
    vf_parts = [
        f"scale={w}:{h}:force_original_aspect_ratio=decrease",
        f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:black",
        # Ken Burns zoompan for still images (no-op on video — safe to include)
        "zoompan=z='if(lte(zoom,1.0),1.05,max(1.001,zoom-0.0015))':d=1:fps=25" if spec.get("ken_burns") else None,
    ]
    vf_parts = [p for p in vf_parts if p]

    if ass_path and os.path.exists(ass_path):
        # ASS path must use forward slashes and escape colons on Windows
        safe_ass = ass_path.replace("\\", "/").replace(":", "\\:")
        vf_parts.append(f"ass={safe_ass}")

    vf = ",".join(vf_parts)

    cmd = [
        "ffmpeg", "-y",
        "-i", input_path,
    ]

    # Music sidechain ducking
    music_url = spec.get("music_url") or spec.get("voice_url")
    if music_url and os.path.exists(music_url):
        cmd += ["-i", music_url]
        af = (
            "[1:a]aformat=fltp,aresample=44100[music];"
            "[0:a][music]sidechaincompress=threshold=0.015:ratio=4:attack=200:release=1000[audio]"
        )
        cmd += ["-filter_complex", af, "-map", "0:v", "-map", "[audio]"]
    else:
        cmd += ["-map", "0:v", "-map", "0:a?"]

    cmd += [
        "-vf", vf,
        "-r", str(fps),
        "-c:v", "libx264", "-preset", "fast", "-crf", "22",
        "-c:a", "aac", "-b:a", "128k",
        "-movflags", "+faststart",
        output_path,
    ]

    proc = await asyncio.create_subprocess_exec(
        *cmd,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    _, stderr = await proc.communicate()

    if proc.returncode != 0:
        raise RuntimeError(f"FFmpeg failed (rc={proc.returncode}): {stderr.decode()[:500]}")


@router.get("/{video_id}/status")
async def get_render_status(video_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(ProjectVideo).where(ProjectVideo.id == video_id))
    video = result.scalar_one_or_none()
    if not video:
        raise HTTPException(status_code=404, detail="Video not found")
    return {
        "status": video.status,
        "preview_url": video.preview_url,
        "render_spec": video.render_spec,
    }
