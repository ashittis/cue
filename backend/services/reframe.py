"""
Auto-reframe (Pipeline B, v2 step 8) — fill a vertical 9:16 frame from any source
aspect without losing the subject.

Proper speaker/subject tracking needs a face/saliency model (cv2/torch, not
installed). We degrade gracefully to a focus-weighted crop: scale to fill the
target, then crop around a focus point (default centre). `focus_x`/`focus_y` are
0..1 fractions, so a caller that DOES have a subject box can pass it in; with no
detector we centre, which is the safe fallback (vs. letterboxing).
"""

from __future__ import annotations


def reframe_filter(width: int, height: int, focus_x: float = 0.5, focus_y: float = 0.5) -> str:
    """Return an ffmpeg video-filter string that reframes any input to width×height
    by filling + cropping around the focus point."""
    fx = max(0.0, min(1.0, focus_x))
    fy = max(0.0, min(1.0, focus_y))
    return (
        f"scale={width}:{height}:force_original_aspect_ratio=increase,"
        f"crop={width}:{height}:(iw-{width})*{fx}:(ih-{height})*{fy},setsar=1"
    )


def letterbox_filter(width: int, height: int) -> str:
    """Non-destructive alternative: fit the whole frame and pad (no crop)."""
    return (
        f"scale={width}:{height}:force_original_aspect_ratio=decrease,"
        f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:black,setsar=1"
    )
