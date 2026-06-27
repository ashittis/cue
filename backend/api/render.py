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
    proxy: bool = False  # EDL editor — fast low-res "draft" export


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

    # Merge (not overwrite) so Pipeline A's stored script/storyboard_images survive.
    video.render_spec = {**(video.render_spec or {}), **spec}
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
        if not video:
            return

        rs = video.render_spec or {}
        from models.project import CreativeBrief
        brief = (await db.execute(
            select(CreativeBrief).where(CreativeBrief.project_id == video.project_id)
        )).scalar_one_or_none()
        brand = (brief.brand if brief else None) or {}

        try:
            # Cinematic generate path — build the EDL once from the locked shot plan,
            # then fall through to the standard EDL render below. Gated strictly on the
            # brief's source_mode so the legacy generate path (assemble_from_storyboard)
            # is never affected. Must precede the source_file_path / sequence checks.
            if (brief and brief.source_mode == "cinematic" and not video.edl
                    and (rs.get("cinematic") or {}).get("scenes")):
                from services.cinematic_edl import build_cinematic_edl
                from sqlalchemy.orm.attributes import flag_modified
                video.edl = await asyncio.to_thread(build_cinematic_edl, video, rs, brief, settings)
                video.edl_version = 0
                video.edl_origin = "auto"
                flag_modified(video, "edl")

            if video.edl:
                # Pipeline B editor — the EDL is the source of truth once it exists
                # (mine, assemble, or user-edited). Renders the multi-track timeline
                # with independent audio/video via the xfade chain + v2 overlays.
                from services import archetypes
                from services.assembly_edl import render_edl
                archetype = brief.archetype if brief else None
                intensity = archetypes.resolve_intensity(archetype, brief.intensity if brief else None)
                # spec.proxy=true → fast low-res "draft" export (still a real download).
                draft = bool(spec.get("proxy"))
                result = await render_edl(video, {**rs, **spec}, settings, archetype, intensity, proxy=draft)
                outputs = result["outputs"]
                video.render_spec = {**rs, **spec, "edl_render": True,
                                     "music": result.get("music"), "intensity_used": intensity}
                from sqlalchemy.orm.attributes import flag_modified
                flag_modified(video, "render_spec")
            elif video.source_file_path:
                # Pipeline B (mine) — edit the uploaded footage
                outputs = await _ffmpeg_render(video, spec, settings)
            elif rs.get("sequence"):
                # Pipeline B (assemble) — stitch the ordered clip sequence with
                # transitions + music, gated by the archetype's intensity dial.
                from services import archetypes
                from services.assembly_b import assemble_render
                archetype = brief.archetype if brief else None
                intensity = archetypes.resolve_intensity(archetype, brief.intensity if brief else None)
                result = await assemble_render(video, spec, settings, archetype, intensity)
                outputs = result["outputs"]
                video.render_spec = {
                    **rs, **spec,
                    "transitions": result["transitions"],
                    "transition_summary": result["transition_summary"],
                    "music": result["music"],
                    "sound": result["sound"],
                    "sound_summary": result["sound_summary"],
                    "intensity_used": intensity,
                }
                from sqlalchemy.orm.attributes import flag_modified
                flag_modified(video, "render_spec")
            else:
                # Pipeline A — assemble the generated storyboard stills into a video
                from services.assembly_a import assemble_from_storyboard
                outputs = await assemble_from_storyboard(video, spec, settings)

            # Disclosure / watermark post-pass (opt-in via the brand kit)
            if outputs and (brand.get("ai_disclosure") or brand.get("watermark")):
                from services.disclosure import apply_disclosure
                disclosed: List[str] = []
                for url in outputs:
                    disk = os.path.join(settings.UPLOAD_DIR, url.replace("/uploads/", "").lstrip("/"))
                    new_path = await apply_disclosure(disk, brand)
                    disclosed.append(f"/uploads/renders/{os.path.basename(new_path)}" if new_path else url)
                outputs = disclosed

            video.preview_url = outputs[0] if outputs else None
            video.status = "ready"
            # Append to render history so previous generations stay browsable.
            from models.project import RenderGeneration
            db.add(RenderGeneration(
                video_id=video.id, project_id=video.project_id,
                platform=spec.get("platform"), caption_style=spec.get("caption_style"),
                output_url=video.preview_url, status="ready",
            ))
        except Exception as e:
            import logging
            logging.getLogger(__name__).warning("[render] Failed: %s", e)
            video.status = "error"
            from models.project import RenderGeneration
            db.add(RenderGeneration(
                video_id=video.id, project_id=video.project_id,
                platform=spec.get("platform"), caption_style=spec.get("caption_style"),
                output_url=None, status="error", error_message=str(e)[:500],
            ))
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


@router.get("/project/{project_id}/generations")
async def list_project_generations(project_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    """All render generations across the project's videos, newest first — backs the
    Bible → Generations gallery."""
    from models.project import RenderGeneration
    result = await db.execute(
        select(RenderGeneration)
        .where(RenderGeneration.project_id == project_id)
        .order_by(RenderGeneration.created_at.desc())
    )
    return [
        {
            "id": str(g.id),
            "video_id": str(g.video_id),
            "platform": g.platform,
            "caption_style": g.caption_style,
            "output_url": g.output_url,
            "status": g.status,
            "error_message": g.error_message,
            "created_at": g.created_at.isoformat() if g.created_at else None,
        }
        for g in result.scalars().all()
    ]


@router.delete("/generation/{generation_id}")
async def delete_generation(generation_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    """Delete a single render generation from the Bible → Generations history, and
    best-effort remove its rendered file from disk."""
    from models.project import RenderGeneration
    from utils.config import settings

    g = (await db.execute(
        select(RenderGeneration).where(RenderGeneration.id == generation_id)
    )).scalar_one_or_none()
    if not g:
        raise HTTPException(status_code=404, detail="Generation not found")

    url = g.output_url
    if url and url.startswith("/uploads/"):
        path = os.path.join(settings.UPLOAD_DIR, url[len("/uploads/"):])
        try:
            if os.path.exists(path):
                os.remove(path)
        except OSError:
            pass  # history row still goes; a leftover file is harmless

    await db.delete(g)
    await db.commit()
    return {"ok": True}
