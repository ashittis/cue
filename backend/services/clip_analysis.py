"""
Per-clip visual analysis (Pipeline B, v2 step 1) using ffmpeg ONLY.

No torch / CLIP / Pillow / numpy — those aren't installed and would block the
event loop. Instead we shell out to ffmpeg to pull tiny raw frames and compute,
in pure Python:
  - a 64-bit perceptual aHash (8x8 gray) for visual-similarity / match-cut checks,
  - a coarse colour signature (4x4 RGB) for tonal similarity,
  - a motion score (mean frame-to-frame difference over sampled frames),
  - brightness and duration.

All ffmpeg work runs in a thread (run_in_executor) with a stub fallback, matching
the optional/executor pattern already used for beat detection.
"""

from __future__ import annotations

import asyncio
import logging
import subprocess
from typing import Optional

logger = logging.getLogger(__name__)


def probe_duration(path: str) -> Optional[float]:
    try:
        out = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "default=nw=1:nk=1", path],
            capture_output=True, text=True, timeout=15,
        ).stdout.strip()
        return float(out) if out else None
    except Exception:
        return None


def probe_has_audio(path: str) -> bool:
    """True if the media has at least one audio stream. Used by the EDL builder to
    decide whether an insert needs L-cut protection (don't cut audio that exists).
    Graceful default True on probe failure — assume audio is present so we err on
    the side of preserving it rather than silently dropping dialogue."""
    try:
        out = subprocess.run(
            ["ffprobe", "-v", "error", "-select_streams", "a",
             "-show_entries", "stream=index", "-of", "csv=p=0", path],
            capture_output=True, text=True, timeout=15,
        ).stdout.strip()
        return bool(out)
    except Exception:
        return True


def _gray_frame(path: str, at: float, size: int = 8) -> Optional[bytes]:
    """Extract one size×size grayscale frame at timestamp `at` as raw bytes."""
    try:
        out = subprocess.run(
            ["ffmpeg", "-v", "error", "-ss", f"{max(0.0, at):.3f}", "-i", path,
             "-vf", f"scale={size}:{size},format=gray", "-frames:v", "1", "-f", "rawvideo", "-"],
            capture_output=True, timeout=20,
        ).stdout
        return out if len(out) >= size * size else None
    except Exception:
        return None


def _rgb_sig(path: str, at: float, size: int = 4) -> Optional[list[int]]:
    try:
        out = subprocess.run(
            ["ffmpeg", "-v", "error", "-ss", f"{max(0.0, at):.3f}", "-i", path,
             "-vf", f"scale={size}:{size},format=rgb24", "-frames:v", "1", "-f", "rawvideo", "-"],
            capture_output=True, timeout=20,
        ).stdout
        return list(out[: size * size * 3]) if len(out) >= size * size * 3 else None
    except Exception:
        return None


def _ahash(gray: bytes) -> int:
    """64-bit average hash from 64 grayscale bytes."""
    n = len(gray)
    mean = sum(gray) / n
    bits = 0
    for i in range(n):
        bits = (bits << 1) | (1 if gray[i] > mean else 0)
    return bits


def hamming(a: int, b: int) -> int:
    return bin((a ^ b) & ((1 << 64) - 1)).count("1")


def similarity(a: Optional[int], b: Optional[int]) -> float:
    """1.0 = identical, 0.0 = opposite. Unknown hashes → 0.5 (neutral)."""
    if a is None or b is None:
        return 0.5
    return 1.0 - hamming(a, b) / 64.0


def color_distance(c1: Optional[list], c2: Optional[list]) -> float:
    """Mean per-channel distance between two RGB signatures, normalised 0..1."""
    if not c1 or not c2:
        return 0.5
    n = min(len(c1), len(c2))
    return sum(abs(c1[i] - c2[i]) for i in range(n)) / n / 255.0


def clip_similarity(a: dict, b: dict) -> float:
    """Combined structural (aHash) + tonal (colour) similarity. Uniform frames
    have a degenerate aHash, so colour carries the signal there; textured frames
    rely on aHash. 1.0 = identical, 0.0 = very different."""
    s_struct = similarity(a.get("ahash"), b.get("ahash"))
    s_color = 1.0 - color_distance(a.get("color"), b.get("color"))
    return round(0.5 * s_struct + 0.5 * s_color, 3)


def _mean_abs_diff(a: bytes, b: bytes) -> float:
    n = min(len(a), len(b))
    if not n:
        return 0.0
    return sum(abs(a[i] - b[i]) for i in range(n)) / n / 255.0


def analyze_clip_sync(path: str) -> dict:
    """Synchronous ffmpeg-based analysis of one clip/image. Stub-safe."""
    dur = probe_duration(path) or 0.0
    # Sample frames across the clip (still images → single frame at 0)
    fracs = [0.15, 0.45, 0.75] if dur > 0.5 else [0.0]
    times = [f * dur for f in fracs]
    grays = [g for g in (_gray_frame(path, t) for t in times) if g]

    if not grays:
        return {"duration": round(dur, 3), "ahash": None, "motion": 0.0,
                "brightness": 0.5, "color": None, "_stub": True}

    mid = grays[len(grays) // 2]
    ahash = _ahash(mid)
    brightness = round(sum(mid) / len(mid) / 255.0, 3)
    motion = 0.0
    if len(grays) > 1:
        diffs = [_mean_abs_diff(grays[i], grays[i + 1]) for i in range(len(grays) - 1)]
        motion = round(sum(diffs) / len(diffs), 3)
    color = _rgb_sig(path, times[len(times) // 2])

    return {"duration": round(dur, 3), "ahash": ahash, "motion": motion,
            "brightness": brightness, "color": color}


async def analyze_clip(path: str) -> dict:
    """Async wrapper — runs the ffmpeg work off the event loop."""
    loop = asyncio.get_event_loop()
    try:
        return await loop.run_in_executor(None, analyze_clip_sync, path)
    except Exception as e:
        logger.warning("[clip_analysis] failed for %s: %s", path, e)
        return {"duration": 0.0, "ahash": None, "motion": 0.0, "brightness": 0.5, "color": None, "_stub": True}
