"""
Pipeline A assembly (v2 step 8) — stitch storyboard stills into a watchable video.

Pipeline A generates storyboard images + a TTS voiceover but had NO assembly step,
so render.py silently no-op'd (it early-returned with no source_file_path). This
module fixes that: it loops each still for its beat duration, applies a Ken Burns
push (the same zoompan idea as render.py), concatenates the beats, overlays block
captions (Pipeline A has no word-level transcript), and muxes the voiceover with
ducked music — cut to the archetype's pacing.

Missing images fall back to clean colour slates so a video is always produced
(the block captions still show each beat's line over the slate).
"""

from __future__ import annotations

import asyncio
import logging
import os
from typing import Optional

from services import archetypes

logger = logging.getLogger(__name__)

_BG = "0x0A0A0F"  # base slate colour (matches the app's near-black)

_FILTER_CACHE: dict[str, bool] = {}


def _ffmpeg_has_filter(name: str) -> bool:
    """Whether this ffmpeg build exposes a given filter (e.g. 'ass' needs libass).
    Cached. Lets caption burn-in degrade gracefully on builds without libass."""
    if name in _FILTER_CACHE:
        return _FILTER_CACHE[name]
    ok = False
    try:
        import subprocess
        out = subprocess.run(["ffmpeg", "-hide_banner", "-filters"],
                             capture_output=True, text=True, timeout=10).stdout
        ok = any(len(p) >= 2 and p.split()[1] == name for p in out.splitlines() if len(p.split()) >= 2)
    except Exception:
        ok = False
    _FILTER_CACHE[name] = ok
    return ok


def _to_disk(url: Optional[str], settings) -> Optional[str]:
    """Map an /uploads/... URL to an on-disk path."""
    if not url:
        return None
    rel = url.replace("/uploads/", "")
    path = os.path.join(settings.UPLOAD_DIR, rel)
    return path if os.path.exists(path) else None


def _probe_duration(path: str) -> Optional[float]:
    """Media duration in seconds via ffprobe, or None."""
    try:
        import subprocess
        out = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "default=nw=1:nk=1", path],
            capture_output=True, text=True, timeout=15,
        ).stdout.strip()
        return float(out) if out else None
    except Exception:
        return None


def _beats_and_images(video) -> tuple[list[dict], list[Optional[str]]]:
    spec = video.render_spec or {}
    script = spec.get("script") or {}
    storyboard = script.get("storyboard") or []
    images = spec.get("storyboard_images") or []
    return storyboard, images


async def assemble_from_storyboard(video, spec: dict, settings) -> list[str]:
    """Build a single 9:16 (or platform-dims) video from the storyboard. Returns
    a list with the one output URL."""
    from api.render import PLATFORM_SPECS  # reuse the platform dimension table

    storyboard, images = _beats_and_images(video)
    if not storyboard:
        raise RuntimeError("Pipeline A video has no storyboard to assemble")

    platform = spec.get("platform", "instagram_reels")
    dims = PLATFORM_SPECS.get(platform, PLATFORM_SPECS["instagram_reels"])
    W, H, FPS = dims["width"], dims["height"], dims["fps"]

    archetype = spec.get("script_archetype") or (video.render_spec or {}).get("script_archetype")
    caption_style = spec.get("caption_style", "block")

    output_dir = os.path.join(settings.UPLOAD_DIR, "renders")
    os.makedirs(output_dir, exist_ok=True)

    # ── Resolve audio first so we can sync beat durations to the voiceover ────
    voice_path = _to_disk(spec.get("voice_url"), settings)
    music_path = _to_disk(spec.get("music_url"), settings)
    if not music_path:
        fname = archetypes.resolve_music_filename(archetypes.get_archetype(archetype).get("music_register"))
        if fname:
            cand = os.path.join(settings.UPLOAD_DIR, "music", fname)
            music_path = cand if os.path.exists(cand) else None

    base_durs = [float(b.get("duration") or 4) or 4.0 for b in storyboard]
    # Scale beat durations so the visuals run exactly as long as the voiceover
    # (avoids a frozen last frame or trailing silence when they don't match).
    vdur = _probe_duration(voice_path) if voice_path else None
    if vdur and sum(base_durs) > 0:
        scale = vdur / sum(base_durs)
        durs = [max(0.8, d * scale) for d in base_durs]
    else:
        durs = base_durs

    # ── Resolve per-beat (image-or-slate, duration, text) and timeline ────────
    inputs: list[list[str]] = []   # ffmpeg input arg groups
    vfilters: list[str] = []       # per-input video filter producing [v{i}]
    blocks: list[dict] = []        # caption blocks (beat text over its window)
    t = 0.0
    for i, beat in enumerate(storyboard):
        dur = durs[i]
        frames = max(1, round(dur * FPS))
        img = _to_disk(images[i] if i < len(images) else None, settings)
        if img:
            # Single image frame (NOT -loop): zoompan's d controls the clip length.
            # With -loop, each looped frame is multiplied by d → runaway duration.
            inputs.append(["-i", img])
            vfilters.append(
                f"[{i}:v]scale={W}:{H}:force_original_aspect_ratio=increase,"
                f"crop={W}:{H},setsar=1,"
                f"zoompan=z='min(zoom+0.0012,1.16)':d={frames}:"
                f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s={W}x{H}:fps={FPS}[v{i}]"
            )
        else:
            inputs.append(["-f", "lavfi", "-t", f"{dur}", "-i", f"color=c={_BG}:s={W}x{H}:r={FPS}"])
            vfilters.append(f"[{i}:v]setsar=1[v{i}]")
        blocks.append({"text": beat.get("text") or beat.get("beat") or "", "start": t, "end": t + dur})
        t += dur

    n_beats = len(storyboard)

    # ── Audio inputs appended after the beats (so indices follow) ─────────────
    voice_idx = music_idx = None
    if voice_path:
        voice_idx = len(inputs)
        inputs.append(["-i", voice_path])
    if music_path:
        music_idx = len(inputs)
        inputs.append(["-i", music_path])

    # ── Captions (block — Pipeline A has no word timings) ─────────────────────
    # Burn-in needs the `ass` filter (libass); skip gracefully where unavailable.
    ass_path = None
    if caption_style in ("karaoke", "block") and _ffmpeg_has_filter("ass"):
        from services.ass_captions import generate_ass_blocks
        _, wpl = archetypes.resolve_caption(archetype)
        ass_path = os.path.join(output_dir, f"captions_a_{video.id}.ass")
        try:
            generate_ass_blocks(blocks, ass_path, words_per_line=wpl)
        except Exception as e:
            logger.warning("[assembly_a] caption gen failed: %s", e)
            ass_path = None
    elif caption_style in ("karaoke", "block"):
        logger.warning("[assembly_a] ffmpeg has no 'ass' filter (libass) — rendering without burned captions")

    # ── Assemble filter_complex ───────────────────────────────────────────────
    fc_parts = list(vfilters)
    concat_inputs = "".join(f"[v{i}]" for i in range(n_beats))
    fc_parts.append(f"{concat_inputs}concat=n={n_beats}:v=1:a=0[vcat]")

    video_label = "[vcat]"
    if ass_path and os.path.exists(ass_path):
        safe_ass = ass_path.replace("\\", "/").replace(":", "\\:")
        fc_parts.append(f"[vcat]ass={safe_ass}[vout]")
        video_label = "[vout]"

    audio_label = None
    if voice_idx is not None and music_idx is not None:
        fc_parts.append(
            f"[{voice_idx}:a]aresample=44100[va];"
            f"[{music_idx}:a]aresample=44100,volume=0.22[ma];"
            f"[va][ma]amix=inputs=2:duration=first:dropout_transition=0[aout]"
        )
        audio_label = "[aout]"
    elif voice_idx is not None:
        fc_parts.append(f"[{voice_idx}:a]aresample=44100[aout]")
        audio_label = "[aout]"
    elif music_idx is not None:
        fc_parts.append(f"[{music_idx}:a]aresample=44100,volume=0.6[aout]")
        audio_label = "[aout]"

    filter_complex = ";".join(fc_parts)

    out_file = f"render_{video.id}_{platform}.mp4"
    out_path = os.path.join(output_dir, out_file)

    cmd = ["ffmpeg", "-y"]
    for grp in inputs:
        cmd += grp
    cmd += ["-filter_complex", filter_complex, "-map", video_label]
    if audio_label:
        cmd += ["-map", audio_label, "-c:a", "aac", "-b:a", "128k"]
    cmd += [
        "-r", str(FPS),
        "-c:v", "libx264", "-preset", "fast", "-crf", "22",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart",
        out_path,
    ]

    logger.info("[assembly_a] %d beats, voice=%s music=%s captions=%s → %s",
                n_beats, bool(voice_path), bool(music_path), bool(ass_path), out_file)

    proc = await asyncio.create_subprocess_exec(
        *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
    )
    _, stderr = await proc.communicate()
    if proc.returncode != 0:
        raise RuntimeError(f"FFmpeg (assembly_a) failed rc={proc.returncode}: {stderr.decode()[:600]}")

    return [f"/uploads/renders/{out_file}"]
