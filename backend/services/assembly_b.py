"""
Pipeline B "assemble" render (v2 steps 5-8) — stitch the ordered clip sequence
into one reel: reframe each clip to 9:16, apply the per-cut transition plan via an
ffmpeg xfade chain, and lay a music bed under it. Transition density and SFX are
gated by the archetype's intensity dial.

SFX mixing needs asset files (risers/booms) that aren't shipped, so the sound plan
is computed + stored but only the music bed is mixed (graceful). The visual
transition plan IS applied — that's the verifiable deliverable.
"""

from __future__ import annotations

import asyncio
import logging
import os
from typing import Optional

from services.reframe import reframe_filter
from services.transitions import plan_transitions, summarize as tsummary
from services.sound_design import plan_sound, summarize as ssummary
from services.music_match import select_music
from services.clip_analysis import probe_duration

logger = logging.getLogger(__name__)


def _disk(url_or_path: Optional[str], settings) -> Optional[str]:
    if not url_or_path:
        return None
    # The stored clip_path may already be a real path (absolute or relative to cwd).
    if os.path.exists(url_or_path):
        return url_or_path
    # Otherwise treat it as a /uploads/... URL and resolve under UPLOAD_DIR.
    p = os.path.join(settings.UPLOAD_DIR, url_or_path.replace("/uploads/", "").lstrip("/"))
    return p if os.path.exists(p) else None


async def assemble_render(video, spec: dict, settings, archetype: Optional[str], intensity: float) -> dict:
    from api.render import PLATFORM_SPECS

    sequence = list(video.segments or [])
    if not sequence:
        raise RuntimeError("No assemble sequence to render")

    dims = PLATFORM_SPECS.get(spec.get("platform", "instagram_reels"), PLATFORM_SPECS["instagram_reels"])
    W, H, FPS = dims["width"], dims["height"], dims["fps"]

    # Resolve clip disk paths + durations
    clips: list[dict] = []
    for c in sequence:
        path = _disk(c.get("clip_path") or c.get("clip_url"), settings)
        if not path:
            continue
        dur = float(c.get("duration") or 0) or (probe_duration(path) or 2.0)
        clips.append({**c, "path": path, "dur": max(0.4, dur)})
    if not clips:
        raise RuntimeError("No resolvable clips in the sequence")

    # ── Plans (transitions / music / sound), all intensity-gated ──────────────
    beats = spec.get("beats")
    transitions = plan_transitions(sequence, archetype, intensity, beats)
    music = select_music(archetype, sequence, intensity, beats, upload_dir=settings.UPLOAD_DIR)
    sound = plan_sound(sequence, transitions, archetype, intensity)

    # ── Build the ffmpeg graph ────────────────────────────────────────────────
    inputs: list[str] = []
    for c in clips:
        inputs += ["-i", c["path"]]

    fc: list[str] = []
    rf = reframe_filter(W, H)
    for i, c in enumerate(clips):
        fc.append(f"[{i}:v]{rf},fps={FPS},format=yuv420p[v{i}]")

    # xfade chain across the per-cut transition plan
    if len(clips) == 1:
        video_label = "[v0]"
        total = clips[0]["dur"]
    else:
        prev = "[v0]"
        cum = clips[0]["dur"]
        for i in range(1, len(clips)):
            tdec = transitions[i - 1] if i - 1 < len(transitions) else {"xfade": "fade", "duration": 0.05}
            t = min(float(tdec["duration"]), 0.4 * clips[i - 1]["dur"], 0.4 * clips[i]["dur"], max(0.04, cum - 0.05))
            offset = max(0.0, cum - t)
            out = f"[x{i}]"
            fc.append(f"{prev}[v{i}]xfade=transition={tdec['xfade']}:duration={t:.3f}:offset={offset:.3f}{out}")
            cum = cum + clips[i]["dur"] - t
            prev = out
        video_label = prev
        total = cum

    # Music bed (looped + trimmed to video length) if a library file exists
    music_idx = None
    audio_label = None
    if music.get("file"):
        music_idx = len(clips)
        inputs = inputs + ["-stream_loop", "-1", "-i", music["file"]]
        fc.append(f"[{music_idx}:a]aresample=44100,volume={music['bed_volume']}[aout]")
        audio_label = "[aout]"

    output_dir = os.path.join(settings.UPLOAD_DIR, "renders")
    os.makedirs(output_dir, exist_ok=True)
    out_file = f"render_{video.id}_assemble.mp4"
    out_path = os.path.join(output_dir, out_file)

    cmd = ["ffmpeg", "-y"] + inputs + ["-filter_complex", ";".join(fc), "-map", video_label]
    if audio_label:
        cmd += ["-map", audio_label, "-c:a", "aac", "-b:a", "128k", "-t", f"{total:.3f}"]
    cmd += ["-r", str(FPS), "-c:v", "libx264", "-preset", "fast", "-crf", "22",
            "-pix_fmt", "yuv420p", "-movflags", "+faststart", out_path]

    logger.info("[assembly_b] %d clips, transitions=%s, music=%s, intensity=%.2f",
                len(clips), tsummary(transitions), bool(music.get("file")), intensity)

    proc = await asyncio.create_subprocess_exec(
        *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
    )
    _, stderr = await proc.communicate()
    if proc.returncode != 0:
        raise RuntimeError(f"FFmpeg (assembly_b) failed rc={proc.returncode}: {stderr.decode()[:600]}")

    return {
        "outputs": [f"/uploads/renders/{out_file}"],
        "transitions": transitions,
        "transition_summary": tsummary(transitions),
        "music": music,
        "sound": sound,
        "sound_summary": ssummary(sound),
    }
