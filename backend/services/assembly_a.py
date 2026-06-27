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
    """Map an uploads URL to an on-disk path. Accepts relative ("/uploads/..")
    and absolute ("http://host/uploads/..") forms — the frontend sends the latter
    for voice_url, which the naive replace() mangled into a missing path."""
    if not url:
        return None
    idx = url.find("/uploads/")
    rel = url[idx + len("/uploads/"):] if idx != -1 else url.lstrip("/")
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


# Ken Burns motion presets, cycled by beat index so consecutive shots move
# differently (a fixed push everywhere is what makes a slideshow feel static).
_KB_PRESETS = ["push_in", "pan_right", "pull_out", "pan_left", "tilt_up"]


def _ken_burns(preset: str, frames: int, W: int, H: int, FPS: int) -> str:
    """zoompan expression for one beat. Uses the output frame index `on` so motion
    is a deterministic linear move (no dependence on prior-frame zoom)."""
    d = max(1, frames)
    den = max(d - 1, 1)
    cx, cy = "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"
    if preset == "pull_out":
        z, x, y = "if(lte(on,1),1.18,max(1.18-0.0016*on,1.0))", cx, cy
    elif preset == "pan_right":
        z, x, y = "1.12", f"(iw-iw/zoom)*on/{den}", cy
    elif preset == "pan_left":
        z, x, y = "1.12", f"(iw-iw/zoom)*(1-on/{den})", cy
    elif preset == "tilt_up":
        z, x, y = "1.12", cx, f"(ih-ih/zoom)*(1-on/{den})"
    else:  # push_in (default)
        z, x, y = "min(1.001+0.0016*on,1.18)", cx, cy
    return f"zoompan=z='{z}':d={d}:x='{x}':y='{y}':s={W}x{H}:fps={FPS}"


def _transition_style(intensity: float):
    """(per-cut xfade-name fn, base duration) chosen by archetype intensity so the
    clip isn't the same wipe everywhere. Energetic → alternating slides (visible
    movement between shots); calm → gentle dissolve/fade."""
    if intensity >= 0.6:
        return (lambda i: "slideleft" if i % 2 == 0 else "slideright"), 0.30
    if intensity >= 0.3:
        return (lambda i: "dissolve"), 0.45
    return (lambda i: "fade"), 0.45


def _beat_starts(clip_durs: list[float], has_xfade: bool, xfade_T: float, n: int) -> list[float]:
    """Visual start offset of each beat on the final timeline. Mirrors the xfade-chain
    math below so per-beat dialogue audio can be delayed to where its beat appears.
    Hard-cut / single-beat → sequential; xfade → each beat starts where it blends in."""
    if n <= 1 or not has_xfade:
        starts, acc = [], 0.0
        for i in range(n):
            starts.append(acc)
            acc += clip_durs[i]
        return starts
    starts = [0.0]
    cum = clip_durs[0]
    for i in range(1, n):
        tdur = min(xfade_T, 0.4 * clip_durs[i - 1], 0.4 * clip_durs[i], max(0.04, cum - 0.05))
        starts.append(max(0.0, cum - tdur))
        cum = cum + clip_durs[i] - tdur
    return starts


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

    # Dialogue (hybrid) audio: speaker beats are voiced by their Veo clip's native
    # audio; narration beats by per-beat TTS (beat_voice_urls). Falls back to the
    # standard single-voiceover path when neither is present.
    rs_all = video.render_spec or {}
    delivery_mode = spec.get("delivery_mode") or rs_all.get("delivery_mode") or "voiceover"
    clip_has_dialogue = rs_all.get("clip_has_dialogue") or []
    beat_voice_urls = rs_all.get("beat_voice_urls") or []
    dialogue_mode = delivery_mode == "dialogue" and (any(clip_has_dialogue) or any(beat_voice_urls))

    # Motion: dynamic Ken Burns per beat + xfade transitions between beats, tuned
    # by the archetype's intensity. Falls back to hard cuts if ffmpeg lacks xfade.
    intensity = archetypes.resolve_intensity(archetype, None)
    xfade_name, xfade_T = _transition_style(intensity)
    has_xfade = _ffmpeg_has_filter("xfade")

    output_dir = os.path.join(settings.UPLOAD_DIR, "renders")
    os.makedirs(output_dir, exist_ok=True)

    # ── Resolve audio first so we can sync beat durations to the voiceover ────
    # In dialogue mode there's no single voiceover blob — audio is assembled per beat
    # below, and beat durations keep their (≤8s) script values.
    voice_path = None if dialogue_mode else _to_disk(spec.get("voice_url"), settings)
    music_path = _to_disk(spec.get("music_url"), settings)
    if not music_path:
        fname = archetypes.resolve_music_filename(archetypes.get_archetype(archetype).get("music_register"))
        if fname:
            cand = os.path.join(settings.UPLOAD_DIR, "music", fname)
            music_path = cand if os.path.exists(cand) else None

    base_durs = [float(b.get("duration") or 4) or 4.0 for b in storyboard]
    # Scale beat durations so the visuals run exactly as long as the voiceover
    # (avoids a frozen last frame or trailing silence when they don't match).
    # xfade overlaps shrink the total by Σ overlaps, so add them back into the
    # target — otherwise the video ends before the voiceover.
    vdur = _probe_duration(voice_path) if voice_path else None
    if vdur and sum(base_durs) > 0:
        overlap_total = (xfade_T * max(0, len(storyboard) - 1)) if (has_xfade and len(storyboard) > 1) else 0.0
        scale = (vdur + overlap_total) / sum(base_durs)
        durs = [max(0.8, d * scale) for d in base_durs]
    else:
        durs = base_durs

    # Optional per-beat animated clips (Veo image-to-video). Empty unless the
    # storyboard-clips step ran; when present they replace Ken Burns on the still.
    clips = spec.get("storyboard_clips") or (video.render_spec or {}).get("storyboard_clips") or []
    _VIDEO_EXT = (".mp4", ".mov", ".webm", ".m4v")

    # ── Resolve per-beat (clip-or-image-or-slate, duration, text) and timeline ──
    inputs: list[list[str]] = []   # ffmpeg input arg groups
    vfilters: list[str] = []       # per-input video filter producing [v{i}]
    blocks: list[dict] = []        # caption blocks (beat text over its window)
    clip_durs: list[float] = []    # actual output length per beat (for xfade math)
    beat_is_clip: list[bool] = []  # beat input is a video clip (has an [i:a] stream)
    t = 0.0
    for i, beat in enumerate(storyboard):
        dur = durs[i]
        frames = max(1, round(dur * FPS))
        clip = _to_disk(clips[i] if i < len(clips) else None, settings)
        img = _to_disk(images[i] if i < len(images) else None, settings)
        if clip and clip.lower().endswith(_VIDEO_EXT):
            # Animated beat (Veo). Veo returns a fixed 4/6/8s bucket that won't equal
            # the VO-synced beat slot, so fit it: trim if longer, freeze-pad the last
            # frame if shorter. Keeps each beat exactly `dur` so the timeline math holds.
            inputs.append(["-i", clip])
            clen = _probe_duration(clip)
            base = (f"[{i}:v]scale={W}:{H}:force_original_aspect_ratio=increase,"
                    f"crop={W}:{H},setsar=1,fps={FPS},setpts=PTS-STARTPTS")
            if clen is not None and clen < dur - 0.05:
                vfilters.append(f"{base},tpad=stop_mode=clone:stop_duration={dur - clen:.3f}[v{i}]")
            else:
                vfilters.append(f"{base},trim=duration={dur:.3f},setpts=PTS-STARTPTS[v{i}]")
            clip_durs.append(dur)
            beat_is_clip.append(True)
        elif img:
            # Single image frame (NOT -loop): zoompan's d controls the clip length.
            # With -loop, each looped frame is multiplied by d → runaway duration.
            preset = _KB_PRESETS[i % len(_KB_PRESETS)]
            inputs.append(["-i", img])
            vfilters.append(
                f"[{i}:v]scale={W}:{H}:force_original_aspect_ratio=increase,"
                f"crop={W}:{H},setsar=1,{_ken_burns(preset, frames, W, H, FPS)}[v{i}]"
            )
            clip_durs.append(frames / FPS)
            beat_is_clip.append(False)
        else:
            inputs.append(["-f", "lavfi", "-t", f"{dur}", "-i", f"color=c={_BG}:s={W}x{H}:r={FPS}"])
            vfilters.append(f"[{i}:v]setsar=1[v{i}]")
            clip_durs.append(dur)
            beat_is_clip.append(False)
        blocks.append({"text": beat.get("text") or beat.get("beat") or "", "start": t, "end": t + dur})
        t += dur

    n_beats = len(storyboard)

    # ── Audio inputs appended after the beats (so beat indices 0..n-1 stay stable) ─
    voice_idx = music_idx = None
    narration_idx: dict[int, int] = {}  # beat index → ffmpeg input index (dialogue mode)
    if dialogue_mode:
        # One TTS input per narration beat that isn't already voiced by its clip.
        for i in range(n_beats):
            url = beat_voice_urls[i] if i < len(beat_voice_urls) else None
            voiced_by_clip = i < len(clip_has_dialogue) and clip_has_dialogue[i] and beat_is_clip[i]
            p = _to_disk(url, settings) if (url and not voiced_by_clip) else None
            if p:
                narration_idx[i] = len(inputs)
                inputs.append(["-i", p])
    elif voice_path:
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

    # ── Assemble filter_complex: xfade chain (or hard-cut concat fallback) ─────
    fc_parts = list(vfilters)
    if n_beats == 1:
        video_label = "[v0]"
    elif has_xfade:
        # Overlap each beat into the next with a transition (parallel to assembly_b).
        prev = "[v0]"
        cum = clip_durs[0]
        for i in range(1, n_beats):
            tdur = min(xfade_T, 0.4 * clip_durs[i - 1], 0.4 * clip_durs[i], max(0.04, cum - 0.05))
            offset = max(0.0, cum - tdur)
            out = f"[x{i}]"
            fc_parts.append(
                f"{prev}[v{i}]xfade=transition={xfade_name(i - 1)}:duration={tdur:.3f}:offset={offset:.3f}{out}"
            )
            cum = cum + clip_durs[i] - tdur
            prev = out
        video_label = prev
    else:
        logger.warning("[assembly_a] ffmpeg lacks 'xfade' — using hard cuts")
        concat_inputs = "".join(f"[v{i}]" for i in range(n_beats))
        fc_parts.append(f"{concat_inputs}concat=n={n_beats}:v=1:a=0[vcat]")
        video_label = "[vcat]"

    if ass_path and os.path.exists(ass_path):
        safe_ass = ass_path.replace("\\", "/").replace(":", "\\:")
        fc_parts.append(f"{video_label}ass={safe_ass}[vout]")
        video_label = "[vout]"

    audio_label = None
    if dialogue_mode:
        # Place each beat's audio at its visual start: clip-native dialogue for speaker
        # beats, per-beat TTS for narration beats. Each segment is fit to its beat length
        # and delayed to the beat's offset, then mixed; music sits under everything.
        starts = _beat_starts(clip_durs, has_xfade, xfade_T, n_beats)
        total_dur = (starts[-1] + clip_durs[-1]) if n_beats else 0.0
        seg_labels: list[str] = []
        for i in range(n_beats):
            if i < len(clip_has_dialogue) and clip_has_dialogue[i] and beat_is_clip[i]:
                src = f"[{i}:a]"
            elif i in narration_idx:
                src = f"[{narration_idx[i]}:a]"
            else:
                continue
            d = clip_durs[i]
            delay_ms = int(round(starts[i] * 1000))
            lbl = f"[ba{i}]"
            fc_parts.append(
                f"{src}aresample=44100,atrim=0:{d:.3f},asetpts=PTS-STARTPTS,"
                f"apad=whole_dur={d:.3f},adelay={delay_ms}:all=1{lbl}"
            )
            seg_labels.append(lbl)

        if seg_labels:
            mix = "".join(seg_labels)
            n_mix = len(seg_labels)
            if music_idx is not None:
                fc_parts.append(
                    f"[{music_idx}:a]aresample=44100,volume=0.22,atrim=0:{total_dur:.3f}[ma]")
                mix += "[ma]"
                n_mix += 1
            fc_parts.append(f"{mix}amix=inputs={n_mix}:duration=longest:dropout_transition=0[aout]")
            audio_label = "[aout]"
        elif music_idx is not None:
            fc_parts.append(f"[{music_idx}:a]aresample=44100,volume=0.6,atrim=0:{total_dur:.3f}[aout]")
            audio_label = "[aout]"
    elif voice_idx is not None and music_idx is not None:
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

    # Unique per render so re-renders don't overwrite earlier generations (they're
    # kept in render history). preview_url still tracks the latest.
    import uuid as _uuid
    out_file = f"render_{video.id}_{platform}_{_uuid.uuid4().hex[:8]}.mp4"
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

    logger.info("[assembly_a] %d beats, mode=%s voice=%s music=%s captions=%s → %s",
                n_beats, ("dialogue" if dialogue_mode else "voiceover"),
                bool(voice_path) or bool(narration_idx), bool(music_path), bool(ass_path), out_file)

    proc = await asyncio.create_subprocess_exec(
        *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
    )
    _, stderr = await proc.communicate()
    if proc.returncode != 0:
        raise RuntimeError(f"FFmpeg (assembly_a) failed rc={proc.returncode}: {stderr.decode()[:600]}")

    return [f"/uploads/renders/{out_file}"]
