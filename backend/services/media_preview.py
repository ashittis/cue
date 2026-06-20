"""
Timeline visual aids for the Pipeline B editor — thumbnail filmstrips + audio
waveform peaks, extracted with ffmpeg/ffprobe only (same dependency-free policy as
clip_analysis.py). Results are cached to disk so they're computed once per source.

  - Filmstrip : a single horizontal JPEG sprite of evenly-spaced frames. The
                frontend slices it by column, offset by a clip's in_point, so a
                trimmed clip shows the frames it actually contains.
  - Waveform  : a JSON array of normalized peaks (0..1). The frontend draws them to
                a <canvas>, windowed to a clip's in/out points.

Both are best-effort: any ffmpeg failure returns a graceful empty result rather
than raising, so the timeline still renders solid blocks if extraction fails.
"""

from __future__ import annotations

import json
import logging
import os
import subprocess
from typing import Optional

logger = logging.getLogger(__name__)

STRIP_HEIGHT = 80          # px tall sprite (frontend scales width as needed)
STRIP_FPS = 1.0            # one frame per second of source
STRIP_MAX_FRAMES = 240     # cap so very long sources don't make a huge sprite
WAVE_PEAKS_PER_SEC = 20    # resolution of the waveform
WAVE_MAX_PEAKS = 6000


def _ensure_dir(path: str) -> None:
    os.makedirs(path, exist_ok=True)


def build_filmstrip(src_path: str, out_path: str, duration: Optional[float]) -> Optional[dict]:
    """Extract a horizontal sprite of ~1 frame/sec. Returns metadata or None."""
    if not src_path or not os.path.exists(src_path):
        return None
    if os.path.exists(out_path):
        # Already cached — recover frame count from the stored sidecar if present.
        meta_path = out_path + ".json"
        if os.path.exists(meta_path):
            try:
                with open(meta_path) as f:
                    return json.load(f)
            except Exception:
                pass

    dur = duration or 0.0
    # Number of frames: 1/sec, capped. tile=Nx1 packs them into one row.
    frames = max(1, min(STRIP_MAX_FRAMES, int(dur * STRIP_FPS) or 1))
    try:
        _ensure_dir(os.path.dirname(out_path))
        # fps filter samples evenly; tile assembles a single Nx1 strip.
        vf = f"fps={STRIP_FPS},scale=-1:{STRIP_HEIGHT},tile={frames}x1"
        proc = subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-i", src_path, "-vf", vf,
             "-frames:v", "1", "-q:v", "4", out_path],
            capture_output=True, text=True, timeout=120,
        )
        if proc.returncode != 0 or not os.path.exists(out_path):
            logger.info("[media_preview] filmstrip failed: %s", proc.stderr[:300])
            return None
        meta = {"frames": frames, "interval": 1.0 / STRIP_FPS, "height": STRIP_HEIGHT,
                "duration": round(dur, 3)}
        try:
            with open(out_path + ".json", "w") as f:
                json.dump(meta, f)
        except Exception:
            pass
        return meta
    except Exception as e:
        logger.info("[media_preview] filmstrip error: %s", e)
        return None


def build_waveform(src_path: str, out_path: str, duration: Optional[float]) -> Optional[dict]:
    """Extract normalized peak data as JSON. Returns {peaks:[...]} or None."""
    if not src_path or not os.path.exists(src_path):
        return None
    if os.path.exists(out_path):
        try:
            with open(out_path) as f:
                return json.load(f)
        except Exception:
            pass

    dur = duration or 0.0
    target_peaks = max(1, min(WAVE_MAX_PEAKS, int(dur * WAVE_PEAKS_PER_SEC) or 1))
    try:
        _ensure_dir(os.path.dirname(out_path))
        # Decode to mono 8kHz signed-16 PCM and downsample to target_peaks buckets.
        proc = subprocess.run(
            ["ffmpeg", "-v", "error", "-i", src_path,
             "-ac", "1", "-ar", "8000", "-f", "s16le", "-"],
            capture_output=True, timeout=120,
        )
        raw = proc.stdout
        if not raw:
            # No audio stream (or decode failed) → empty waveform, cached as such.
            data = {"peaks": [], "duration": round(dur, 3)}
            with open(out_path, "w") as f:
                json.dump(data, f)
            return data

        sample_count = len(raw) // 2
        bucket = max(1, sample_count // target_peaks)
        peaks: list[float] = []
        # Walk the PCM in buckets, taking the max abs amplitude per bucket.
        import struct
        for i in range(0, sample_count, bucket):
            chunk = raw[i * 2:(i + bucket) * 2]
            if not chunk:
                break
            vals = struct.unpack(f"<{len(chunk) // 2}h", chunk[: (len(chunk) // 2) * 2])
            peak = max((abs(v) for v in vals), default=0) / 32768.0
            peaks.append(round(peak, 3))
            if len(peaks) >= target_peaks:
                break

        data = {"peaks": peaks, "duration": round(dur, 3)}
        with open(out_path, "w") as f:
            json.dump(data, f)
        return data
    except Exception as e:
        logger.info("[media_preview] waveform error: %s", e)
        return None
