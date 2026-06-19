"""
AI disclosure & watermark (v2 locale caution) — a post-render pass applied per the
brief's brand kit.

  - ai_disclosure   embeds an invisible metadata watermark (ffmpeg -metadata),
                    robust and non-destructive (no re-encode, -c copy);
  - watermark       burns a small visible corner badge via drawbox (needs no font,
                    so it works on builds without libfreetype).

Several platforms/jurisdictions already require AI-content labelling, and brands
will ask — so this is opt-in per project and applied to the final file. Graceful:
if the pass fails, the original render is kept.
"""

from __future__ import annotations

import asyncio
import logging
import os
from typing import Optional

logger = logging.getLogger(__name__)


async def apply_disclosure(disk_path: str, brand: Optional[dict]) -> Optional[str]:
    """Apply disclosure/watermark to a rendered file. Returns the new path, or
    None when nothing was applied (caller keeps the original)."""
    brand = brand or {}
    ai = bool(brand.get("ai_disclosure"))
    wm = bool(brand.get("watermark"))
    if not ai and not wm:
        return None
    if not disk_path or not os.path.exists(disk_path):
        return None

    out_path = (disk_path[:-4] if disk_path.endswith(".mp4") else disk_path) + "_disc.mp4"
    cmd = ["ffmpeg", "-y", "-i", disk_path]

    if wm:
        # Semi-transparent brand-blue badge, bottom-right safe zone. drawbox needs
        # no font, unlike drawtext — works on minimal ffmpeg builds.
        vf = "drawbox=x=iw-300:y=ih-96:w=280:h=64:color=0x4D7CFE@0.55:t=fill"
        cmd += ["-vf", vf, "-c:v", "libx264", "-preset", "fast", "-crf", "22",
                "-pix_fmt", "yuv420p", "-c:a", "copy"]
    else:
        cmd += ["-c", "copy"]

    if ai:
        cmd += ["-metadata", "comment=AI-generated with Cue", "-metadata", "ai_generated=true"]

    cmd += ["-movflags", "+faststart", out_path]

    try:
        proc = await asyncio.create_subprocess_exec(
            *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
        )
        _, stderr = await proc.communicate()
        if proc.returncode != 0:
            logger.warning("[disclosure] failed: %s", stderr.decode()[:300])
            return None
    except Exception as e:
        logger.warning("[disclosure] error: %s", e)
        return None

    return out_path
