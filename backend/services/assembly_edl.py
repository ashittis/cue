"""
EDL render (Pipeline B v2 editor) — turn the editable EDL into a video with an
ffmpeg graph. This is the render path once an EDL exists (mine, assemble, or
user-edited); legacy assembly_b/_ffmpeg_render only run when edl IS NULL.

The defining feature is INDEPENDENT audio + video:

  - Video base (v1)  : trim+reframe each v1 item, xfade-chain them using the EDL
                       transitions — identical construction to assembly_b, so
                       export quality matches.
  - Video overlays(v2): each insert is reframed and `overlay`-composited onto the
                       base, gated to its window with enable='between(t,a,b)'. This
                       touches the VIDEO chain only, so the audio under it is never
                       cut → an AI cutaway over continuous dialogue makes no pop.
  - Audio (a1)       : built separately by trimming + delaying each a1 item onto
                       the timeline, independent of the video cuts. A continuous
                       dialogue item simply keeps playing under a v2 cutaway.
  - Music (a2)       : library bed (select_music), sidechain-ducked under dialogue.

Graceful: inserts whose source file isn't resolvable (e.g. a not-yet-generated
b-roll) are skipped, not fatal; captions skip on libass-less ffmpeg; no audio →
silent video. proxy=True renders a fast low-res preview (no captions).
"""

from __future__ import annotations

import asyncio
import functools
import logging
import os
import subprocess
from typing import Optional

from services.reframe import reframe_filter
from services.music_match import select_music

logger = logging.getLogger(__name__)

PROXY_W, PROXY_H = 540, 960


_IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif"}


def _is_image(path: str) -> bool:
    """Whether an input file is a still image (b-roll inserts are generated PNGs).
    Stills must be fed with `-loop 1` or ffmpeg decodes a single frame and the
    overlay flashes for one frame instead of spanning its window."""
    return os.path.splitext(path or "")[1].lower() in _IMAGE_EXTS


@functools.lru_cache(maxsize=16)
def _has_filter(name: str) -> bool:
    """Whether this ffmpeg build exposes a given filter (e.g. 'ass' needs libass).
    Cached. Lets caption burning degrade gracefully on minimal ffmpeg builds."""
    try:
        out = subprocess.run(["ffmpeg", "-hide_banner", "-filters"],
                             capture_output=True, text=True, timeout=15).stdout
        for line in out.splitlines():
            toks = line.split()
            if len(toks) >= 2 and toks[1] == name:
                return True
        return False
    except Exception:
        return False


def _disk(url_or_path: Optional[str], settings) -> Optional[str]:
    if not url_or_path:
        return None
    if os.path.exists(url_or_path):
        return url_or_path
    p = os.path.join(settings.UPLOAD_DIR, url_or_path.replace("/uploads/", "").lstrip("/"))
    return p if os.path.exists(p) else None


def _enabled(items: list[dict], track_id: str) -> list[dict]:
    return sorted(
        [i for i in items if i.get("track_id") == track_id and i.get("enabled", True)],
        key=lambda x: float(x.get("timeline_start", 0)),
    )


def _transition_between(transitions: list[dict], from_id: str, to_id: str) -> Optional[dict]:
    for t in transitions:
        if t.get("from_item") == from_id and t.get("to_item") == to_id:
            return t
    return None


# Named colour looks layered on top of the brightness/contrast/saturation grade.
_COLOR_PRESETS = {
    "warm": "eq=saturation=1.1,colorbalance=rs=0.06:gs=0.02:bs=-0.06",
    "cool": "eq=saturation=1.05,colorbalance=rs=-0.06:gs=0.0:bs=0.08",
    "mono": "hue=s=0",
    "punch": "eq=contrast=1.15:saturation=1.25",
}


def _setpts_for(speed: float) -> str:
    """Video PTS filter for a playback speed (1.0 → passthrough)."""
    if abs(speed - 1.0) < 1e-3:
        return "setpts=PTS-STARTPTS"
    return f"setpts=(PTS-STARTPTS)/{speed:.4f}"


def _atempo_chain(speed: float) -> str:
    """Audio tempo chain; atempo only accepts 0.5–2.0, so decompose out-of-range."""
    if abs(speed - 1.0) < 1e-3:
        return ""
    parts: list[str] = []
    s = speed
    while s > 2.0:
        parts.append("atempo=2.0"); s /= 2.0
    while s < 0.5:
        parts.append("atempo=0.5"); s *= 2.0
    parts.append(f"atempo={s:.4f}")
    return ",".join(parts)


def _color_filter(item: dict) -> str:
    """eq grade + optional named preset, or "" when the clip has no grade."""
    cg = item.get("color") or {}
    if not cg:
        return ""
    b = float(cg.get("brightness", 0) or 0)
    c = float(cg.get("contrast", 1) or 1)
    s = float(cg.get("saturation", 1) or 1)
    parts: list[str] = []
    if abs(b) > 1e-3 or abs(c - 1) > 1e-3 or abs(s - 1) > 1e-3:
        parts.append(f"eq=brightness={b:.3f}:contrast={c:.3f}:saturation={s:.3f}")
    preset = cg.get("preset")
    if preset and preset in _COLOR_PRESETS:
        parts.append(_COLOR_PRESETS[preset])
    return ",".join(parts)


def _esc_path(p: str) -> str:
    """Escape a path for use inside an ffmpeg filter value (Windows drive colon)."""
    return p.replace("\\", "/").replace(":", "\\:")


@functools.lru_cache(maxsize=1)
def _font_arg() -> str:
    """A `:fontfile='...'` clause for drawtext, or "" to fall back to fontconfig."""
    for c in (
        "C:/Windows/Fonts/arialbd.ttf", "C:/Windows/Fonts/arial.ttf",
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
        "/System/Library/Fonts/Helvetica.ttc",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ):
        if os.path.exists(c):
            return f":fontfile='{_esc_path(c)}'"
    return ""


def _ken_burns_filter(item: dict, W: int, H: int, length: float, fps: int) -> str:
    """zoompan punch-in across the clip, or "" when no ken_burns is set. The clip is
    already reframed to WxH before this, so we zoom within that frame."""
    kb = item.get("ken_burns")
    if not kb:
        return ""
    frm = float(kb.get("from_scale", 1.0) or 1.0)
    to = float(kb.get("to_scale", 1.0) or 1.0)
    if abs(to - frm) < 1e-3:
        return ""
    frames = max(1, int(length * fps))
    fx = float(kb.get("focus_x", 0.5) or 0.5)
    fy = float(kb.get("focus_y", 0.5) or 0.5)
    # Linear ramp from→to over the clip; pan keeps the focus point centred.
    zexpr = f"{frm}+({to}-{frm})*on/{frames}"
    xexpr = f"(iw-iw/zoom)*{fx:.3f}"
    yexpr = f"(ih-ih/zoom)*{fy:.3f}"
    return (f"zoompan=z='{zexpr}':x='{xexpr}':y='{yexpr}':"
            f"d=1:s={W}x{H}:fps={fps}")


async def render_edl(video, spec: dict, settings, archetype: Optional[str],
                     intensity: float, proxy: bool = False) -> dict:
    from api.render import PLATFORM_SPECS

    edl = video.edl or {}
    items = edl.get("items") or []
    sources = {s["id"]: s for s in edl.get("sources", [])}
    transitions = edl.get("transitions") or []
    tracks = {t["id"]: t for t in edl.get("tracks", [])}

    dims = PLATFORM_SPECS.get(spec.get("platform", "instagram_reels"), PLATFORM_SPECS["instagram_reels"])
    if proxy:
        W, H, FPS = PROXY_W, PROXY_H, min(int(dims["fps"]), 30)
    else:
        W, H, FPS = dims["width"], dims["height"], dims["fps"]

    def src_path(sid: Optional[str]) -> Optional[str]:
        s = sources.get(sid or "")
        if not s:
            return None
        return s.get("path") or _disk(s.get("url"), settings)

    def src_has_audio(sid: Optional[str]) -> bool:
        return bool((sources.get(sid or "") or {}).get("has_audio", True))

    # ── Resolve unique input files (sources may be shared across split items) ──
    input_paths: list[str] = []
    input_idx: dict[str, int] = {}

    def get_input(path: str) -> int:
        if path not in input_idx:
            input_idx[path] = len(input_paths)
            input_paths.append(path)
        return input_idx[path]

    def muted(track_id: str) -> bool:
        return bool((tracks.get(track_id) or {}).get("muted"))

    v1 = [it for it in _enabled(items, "trk-v1") if not muted("trk-v1")]
    v2 = [it for it in _enabled(items, "trk-v2") if not muted("trk-v2")]
    a1 = [it for it in _enabled(items, "trk-a1") if not muted("trk-a1")]

    # Keep only video items whose source resolves on disk.
    v1r = [(it, src_path(it.get("source_id"))) for it in v1]
    v1r = [(it, p) for it, p in v1r if p and os.path.exists(p)]
    if not v1r:
        raise RuntimeError("EDL render: no resolvable v1 video items")

    fc: list[str] = []

    # ── Video base: trim + reframe each v1 item ───────────────────────────────
    base_segs: list[tuple[str, float, dict]] = []  # (label, length, item)
    for k, (it, p) in enumerate(v1r):
        idx = get_input(p)
        in_pt = float(it.get("in_point", 0) or 0)
        out_pt = float(it.get("out_point", in_pt) or in_pt)
        speed = float(it.get("speed", 1) or 1)
        length = max(0.1, (out_pt - in_pt) / speed)  # played length after speed
        rf = it.get("reframe") or {}
        rfk = reframe_filter(W, H, float(rf.get("focus_x", 0.5)), float(rf.get("focus_y", 0.5)))
        chain = [f"[{idx}:v]trim={in_pt:.3f}:{out_pt:.3f}", _setpts_for(speed)]
        chain.append(rfk)
        kbf = _ken_burns_filter(it, W, H, length, FPS)
        if kbf:
            chain.append(kbf)
        cgf = _color_filter(it)
        if cgf:
            chain.append(cgf)
        chain.append(f"fps={FPS},format=yuv420p[v{k}]")
        fc.append(",".join(chain))
        base_segs.append((f"[v{k}]", length, it))

    # ── xfade chain across the base (mirrors assembly_b), tracking rendered pos ─
    rendered_start: dict[str, float] = {}  # item id → start on the rendered base timeline
    if len(base_segs) == 1:
        video_base, total = base_segs[0][0], base_segs[0][1]
        rendered_start[base_segs[0][2]["id"]] = 0.0
    else:
        prev_label = base_segs[0][0]
        rendered_start[base_segs[0][2]["id"]] = 0.0
        cum = base_segs[0][1]
        for k in range(1, len(base_segs)):
            lbl, length, it = base_segs[k]
            prev_it = base_segs[k - 1][2]
            td = _transition_between(transitions, prev_it["id"], it["id"])
            xfade = (td or {}).get("xfade", "fade")
            tdur = float((td or {}).get("duration", 0.05))
            t = min(tdur, 0.4 * base_segs[k - 1][1], 0.4 * length, max(0.04, cum - 0.05))
            offset = max(0.0, cum - t)
            rendered_start[it["id"]] = offset
            out = f"[x{k}]"
            fc.append(f"{prev_label}{lbl}xfade=transition={xfade}:duration={t:.3f}:offset={offset:.3f}{out}")
            cum = cum + length - t
            prev_label = out
        video_base, total = prev_label, cum

    def to_rendered(tl: float) -> float:
        """Map an EDL timeline time to the rendered (xfade-shortened) base time."""
        for it, _p in v1r:
            ts = float(it.get("timeline_start", 0) or 0)
            te = float(it.get("timeline_end", ts) or ts)
            if ts <= tl <= te or it is v1r[-1][0]:
                return rendered_start.get(it["id"], 0.0) + max(0.0, tl - ts)
        return tl

    # ── Video overlays: v2 inserts composited onto the base (L-cut) ───────────
    vlabel = video_base
    for j, it in enumerate(v2):
        p = src_path(it.get("source_id"))
        if not p or not os.path.exists(p):
            logger.info("[assembly_edl] skipping unrenderable insert %s (no source file)", it.get("id"))
            continue
        idx = get_input(p)
        in_pt = float(it.get("in_point", 0) or 0)
        out_pt = float(it.get("out_point", in_pt) or in_pt)
        speed = float(it.get("speed", 1) or 1)
        start = to_rendered(float(it.get("timeline_start", 0) or 0))
        end = start + max(0.3, (out_pt - in_pt) / speed)
        rf = it.get("reframe") or {}
        rfk = reframe_filter(W, H, float(rf.get("focus_x", 0.5)), float(rf.get("focus_y", 0.5)))
        # Shift the insert's PTS so its frames land in the [start,end] window — without
        # this the overlay plays aligned to base t=0 and is already at EOF by `start`.
        spd = "" if abs(speed - 1.0) < 1e-3 else f"/{speed:.4f}"
        chain = [f"[{idx}:v]trim={in_pt:.3f}:{out_pt:.3f}",
                 f"setpts=(PTS-STARTPTS){spd}+{start:.3f}/TB", rfk]
        cgf = _color_filter(it)
        if cgf:
            chain.append(cgf)
        chain.append(f"fps={FPS},format=yuv420p[ins{j}]")
        fc.append(",".join(chain))
        out = f"[ov{j}]"
        fc.append(f"{vlabel}[ins{j}]overlay=enable='between(t,{start:.3f},{end:.3f})':eof_action=pass{out}")
        vlabel = out
    video_out = vlabel

    # ── Audio: dialogue bed from a1 items, independent of the video cuts ───────
    # Linked audio is placed at its video sibling's rendered position so A/V stay
    # in sync through the xfade chain; unlinked/continuous audio uses its timeline.
    lg_rendered = {it.get("link_group_id"): rendered_start[it["id"]]
                   for it, _p in v1r if it.get("link_group_id")}

    def audio_place(it: dict) -> float:
        lg = it.get("link_group_id")
        if it.get("link_state") == "linked" and lg in lg_rendered:
            return lg_rendered[lg]
        return to_rendered(float(it.get("timeline_start", 0) or 0))

    a1r = [(it, src_path(it.get("source_id"))) for it in a1]
    a1r = [(it, p) for it, p in a1r if p and os.path.exists(p) and src_has_audio(it.get("source_id"))]

    dlg_label: Optional[str] = None
    if a1r:
        alabels: list[str] = []
        for m, (it, p) in enumerate(a1r):
            idx = get_input(p)
            in_pt = float(it.get("in_point", 0) or 0)
            out_pt = float(it.get("out_point", in_pt) or in_pt)
            speed = float(it.get("speed", 1) or 1)
            play_len = max(0.05, (out_pt - in_pt) / speed)
            delay_ms = int(max(0.0, audio_place(it)) * 1000)
            chain = [f"[{idx}:a]atrim={in_pt:.3f}:{out_pt:.3f}", "asetpts=PTS-STARTPTS"]
            tempo = _atempo_chain(speed)
            if tempo:
                chain.append(tempo)
            vol = float(it.get("volume", 1) or 1)
            if abs(vol - 1.0) > 1e-3:
                chain.append(f"volume={vol:.3f}")
            fi = float(it.get("fade_in", 0) or 0)
            if fi > 0:
                chain.append(f"afade=t=in:st=0:d={fi:.3f}")
            fo = float(it.get("fade_out", 0) or 0)
            if fo > 0:
                chain.append(f"afade=t=out:st={max(0.0, play_len - fo):.3f}:d={fo:.3f}")
            chain.append(f"adelay={delay_ms}|{delay_ms}[da{m}]")
            fc.append(",".join(chain))
            alabels.append(f"[da{m}]")
        if len(alabels) == 1:
            fc.append(f"{alabels[0]}aresample=44100[dlg]")
        else:
            fc.append("".join(alabels) +
                      f"amix=inputs={len(alabels)}:dropout_transition=0:normalize=0,aresample=44100[dlg]")
        dlg_label = "[dlg]"

    # ── Build the input list (now that all item inputs are known) ─────────────
    inputs: list[str] = []
    for p in input_paths:
        # Still-image inserts (generated b-roll PNGs) must loop, or ffmpeg decodes a
        # single frame and the overlay flashes for one frame instead of spanning its
        # window. The `trim` filter bounds the looped stream to the item length.
        if _is_image(p):
            inputs += ["-loop", "1", "-i", p]
        else:
            inputs += ["-i", p]

    # Music bed (looped) is a special appended input so -stream_loop applies.
    music = select_music(archetype, [], intensity, edl.get("meta", {}).get("beats"),
                         upload_dir=settings.UPLOAD_DIR)
    music_input_index: Optional[int] = None
    if not proxy and music.get("file") and os.path.exists(music["file"]):
        music_input_index = len(input_paths)
        inputs += ["-stream_loop", "-1", "-i", music["file"]]

    # ── Mix audio: dialogue + ducked music ────────────────────────────────────
    audio_out: Optional[str] = None
    if music_input_index is not None and dlg_label:
        bed = music.get("bed_volume", 0.18)
        fc.append(f"{dlg_label}asplit=2[dlgmix][dlgsc]")
        fc.append(f"[{music_input_index}:a]aresample=44100,volume={bed}[mraw]")
        fc.append("[mraw][dlgsc]sidechaincompress=threshold=0.02:ratio=6:attack=200:release=1000[mduck]")
        fc.append("[dlgmix][mduck]amix=inputs=2:dropout_transition=0:normalize=0[aout]")
        audio_out = "[aout]"
    elif music_input_index is not None:
        bed = music.get("bed_volume", 0.18)
        fc.append(f"[{music_input_index}:a]aresample=44100,volume={bed}[aout]")
        audio_out = "[aout]"
    elif dlg_label:
        audio_out = dlg_label

    # ── Captions (full render only; skip cleanly if libass is unavailable) ────
    final_video = video_out
    caption_style = spec.get("caption_style", "karaoke")
    if not proxy and caption_style in ("karaoke", "block") and _has_filter("ass"):
        ass_path = _write_captions(edl, video, settings, caption_style)
        if ass_path:
            safe = ass_path.replace("\\", "/").replace(":", "\\:")
            fc.append(f"{video_out}ass={safe}[vcap]")
            final_video = "[vcap]"
    elif not proxy and caption_style in ("karaoke", "block"):
        logger.info("[assembly_edl] captions skipped — ffmpeg build lacks the 'ass' filter (no libass)")

    # ── Text overlays (manual titles; applied to proxy + full so preview matches) ─
    overlays = edl.get("overlays") or []
    if overlays and _has_filter("drawtext"):
        font = _font_arg()
        out_dir2 = os.path.join(settings.UPLOAD_DIR, "renders")
        os.makedirs(out_dir2, exist_ok=True)
        for i, ov in enumerate(overlays):
            text = (ov.get("text") or "").strip()
            if not text:
                continue
            # textfile= sidesteps all drawtext text-escaping headaches.
            tf = os.path.join(out_dir2, f"ovl_{video.id}_{i}.txt")
            try:
                with open(tf, "w", encoding="utf-8") as f:
                    f.write(text)
            except Exception:
                continue
            size = max(8, int(float(ov.get("size", 64) or 64) * W / 1080))
            x = float(ov.get("x", 0.5) or 0.5)
            y = float(ov.get("y", 0.5) or 0.5)
            start = to_rendered(float(ov.get("timeline_start", 0) or 0))
            end = to_rendered(float(ov.get("timeline_end", 0) or 0))
            color = ov.get("color") or "#ffffff"
            box = ":box=1:boxcolor=black@0.5:boxborderw=14" if ov.get("bg") else ""
            d = (f"drawtext=textfile='{_esc_path(tf)}'{font}:fontsize={size}:fontcolor={color}:"
                 f"x=(w*{x:.3f}-tw/2):y=(h*{y:.3f}-th/2){box}:"
                 f"enable='between(t,{start:.3f},{end:.3f})'")
            out = f"[ovl{i}]"
            fc.append(f"{final_video}{d}{out}")
            final_video = out

    # ── Run ffmpeg ────────────────────────────────────────────────────────────
    output_dir = os.path.join(settings.UPLOAD_DIR, "renders")
    os.makedirs(output_dir, exist_ok=True)
    out_file = f"render_{video.id}_edl{'_proxy' if proxy else ''}.mp4"
    out_path = os.path.join(output_dir, out_file)

    cmd = ["ffmpeg", "-y"] + inputs + ["-filter_complex", ";".join(fc), "-map", final_video]
    if audio_out:
        cmd += ["-map", audio_out, "-c:a", "aac", "-b:a", "128k"]
    cmd += [
        "-t", f"{max(0.4, total):.3f}", "-r", str(FPS),
        "-c:v", "libx264", "-preset", "ultrafast" if proxy else "fast",
        "-crf", "30" if proxy else "22",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart", out_path,
    ]

    logger.info("[assembly_edl] %s render: %d v1, %d v2 inserts, %d a1, music=%s, proxy=%s",
                edl.get("meta", {}).get("source_mode"), len(v1r), len(v2), len(a1r),
                music_input_index is not None, proxy)

    proc = await asyncio.create_subprocess_exec(
        *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
    )
    _, stderr = await proc.communicate()
    if proc.returncode != 0:
        raise RuntimeError(f"FFmpeg (assembly_edl) failed rc={proc.returncode}: {stderr.decode()[:600]}")

    return {
        "outputs": [f"/uploads/renders/{out_file}"],
        "proxy": proxy,
        "music": music,
        "total_duration": round(total, 3),
        "inserts_rendered": sum(1 for it in v2 if (src_path(it.get("source_id")) or "") and os.path.exists(src_path(it.get("source_id")) or "")),
    }


def _write_captions(edl: dict, video, settings, caption_style: str) -> Optional[str]:
    """Flatten the EDL caption words and write an .ass file. Returns path or None."""
    from services.ass_captions import generate_ass

    cap_words: list[dict] = []
    for c in edl.get("captions", []):
        for w in c.get("words", []):
            cap_words.append({"text": w.get("text", ""), "start": w.get("start", 0), "end": w.get("end", 0)})
    if not cap_words:
        return None
    output_dir = os.path.join(settings.UPLOAD_DIR, "renders")
    os.makedirs(output_dir, exist_ok=True)
    ass_path = os.path.join(output_dir, f"edl_captions_{video.id}.ass")
    try:
        return generate_ass(cap_words, caption_style=caption_style, output_path=ass_path)
    except Exception as e:
        logger.info("[assembly_edl] caption generation skipped: %s", e)
        return None
