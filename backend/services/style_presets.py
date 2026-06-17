"""
Visual style presets for b-roll prompt assembly.
Adapted from Board21's nool_style_presets.py for short-form social video.
"""

from __future__ import annotations
from typing import Dict

PRESET_VERSION = 1

_PRESETS: Dict[str, str] = {
    "cinematic": (
        "[STYLE — CINEMATIC]\n"
        "Render as a film-quality frame: motivated directional lighting with deliberate "
        "colour temperature (warm-cool split or single source), visible depth of field "
        "with intentional bokeh, colour-graded to a coherent palette. Every element in "
        "frame is placed — nothing accidental. Reads as a still from a short narrative film."
    ),

    "lifestyle": (
        "[STYLE — LIFESTYLE]\n"
        "Render as an authentic, warm lifestyle moment: soft natural or window light, "
        "real-world imperfections preserved (candid expression, everyday environment). "
        "Colours honest — no heavy saturation or grade. The image should feel like "
        "something that actually happened, not staged."
    ),

    "documentary": (
        "[STYLE — DOCUMENTARY]\n"
        "Render with raw, candid energy: handheld-style framing, available light, "
        "unposed subject caught mid-action or in genuine reaction. Grain and slight "
        "motion blur acceptable. Nothing art-directed — the camera arrived after "
        "the action started."
    ),

    "editorial": (
        "[STYLE — EDITORIAL]\n"
        "Render as a clean editorial image: precise lighting, uncluttered background, "
        "subject is the sole focal point. Colour controlled and intentional — single "
        "accent or monochrome palette. The image reads as designed, not photographed: "
        "every element earns its place."
    ),

    "product": (
        "[STYLE — PRODUCT]\n"
        "Render as a hero product shot: clean white or dark neutral background, "
        "studio-grade lighting that reveals material texture and form, no environment "
        "distractions. Product occupies 60–80% of frame. Surface reflections and "
        "material quality are the priority — no lifestyle context, no hands."
    ),
}


def get_preset(name: str) -> str:
    """Return the style block. Defaults to cinematic."""
    return _PRESETS.get((name or "").strip().lower(), _PRESETS["cinematic"])


def list_presets() -> list:
    return list(_PRESETS.keys())
