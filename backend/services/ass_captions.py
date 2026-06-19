"""
ASS subtitle generation for karaoke-style captions.
Converts word-level transcript timestamps to .ass files with \\k karaoke tags.
"""

import os
import logging
from typing import Optional

logger = logging.getLogger(__name__)

_ASS_HEADER = """\
[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 1
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Karaoke,Arial Black,80,&H00FFFFFF,&H0000D4A8,&H00000000,&HAA000000,-1,0,0,0,100,100,0,0,1,4,2,2,80,80,200,1
Style: Block,Arial Black,76,&H00FFFFFF,&H00FFFFFF,&H00000000,&HAA000000,-1,0,0,0,100,100,0,0,1,4,2,2,80,80,200,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""

# Max words per caption line (for line wrapping)
_MAX_WORDS_PER_LINE = 5


def _ts(seconds: float) -> str:
    """Format seconds as ASS timestamp: H:MM:SS.cs"""
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = seconds % 60
    cs = round((s % 1) * 100)
    return f"{h}:{m:02d}:{int(s):02d}.{cs:02d}"


def _centiseconds(duration: float) -> int:
    return max(1, round(duration * 100))


def generate_ass(
    words: list,
    caption_style: str = "karaoke",
    output_path: Optional[str] = None,
    words_per_line: int = _MAX_WORDS_PER_LINE,
) -> str:
    """
    Generate an .ass caption file from word-level transcript data.

    Args:
        words: List of dicts with keys: text, start, end (in seconds)
        caption_style: "karaoke" (word highlight) | "block" (full line)
        output_path: Where to save the .ass file (required)
        words_per_line: caption density — words per wrapped line (archetype-driven)

    Returns:
        Path to the generated .ass file.
    """
    if not words:
        raise ValueError("No words provided")
    if not output_path:
        raise ValueError("output_path required")

    wpl = max(1, int(words_per_line))
    style_name = "Karaoke" if caption_style == "karaoke" else "Block"
    lines = [_ASS_HEADER]

    chunks = [words[i:i + wpl] for i in range(0, len(words), wpl)]

    if caption_style == "karaoke":
        for chunk in chunks:
            if not chunk:
                continue
            line_start = chunk[0].get("start", 0)
            line_end = chunk[-1].get("end", line_start + 1)
            text_parts = []
            for w in chunk:
                dur_cs = _centiseconds(w.get("end", 0) - w.get("start", 0))
                word_text = (w.get("text") or "").strip()
                text_parts.append(f"{{\\k{dur_cs}}}{word_text}")
            text = " ".join(text_parts)
            dialogue = (
                f"Dialogue: 0,{_ts(line_start)},{_ts(line_end)},"
                f"{style_name},,0,0,0,,{text}"
            )
            lines.append(dialogue)

    else:
        # Block style: whole line appears at once, no karaoke tags
        for chunk in chunks:
            if not chunk:
                continue
            line_start = chunk[0].get("start", 0)
            line_end = chunk[-1].get("end", line_start + 1)
            text = " ".join((w.get("text") or "").strip() for w in chunk)
            dialogue = (
                f"Dialogue: 0,{_ts(line_start)},{_ts(line_end)},"
                f"{style_name},,0,0,0,,{text}"
            )
            lines.append(dialogue)

    content = "\n".join(lines)
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    with open(output_path, "w", encoding="utf-8-sig") as f:
        f.write(content)

    logger.info("[ass_captions] Generated %s: %d lines", output_path, len(lines) - 1)
    return output_path


def generate_ass_blocks(
    blocks: list,
    output_path: str,
    words_per_line: int = 6,
) -> str:
    """Block captions for Pipeline A (no word-level transcript): each block is a
    storyboard beat shown for its [start, end] window. blocks: [{text, start, end}].
    Used when there are no word timings to drive karaoke."""
    if not blocks:
        raise ValueError("No blocks provided")
    if not output_path:
        raise ValueError("output_path required")

    wpl = max(1, int(words_per_line))
    lines = [_ASS_HEADER]
    for b in blocks:
        text = (b.get("text") or "").strip()
        if not text:
            continue
        start = float(b.get("start", 0))
        end = float(b.get("end", start + 1))
        words = text.split()
        wrapped = "\\N".join(
            " ".join(words[i:i + wpl]) for i in range(0, len(words), wpl)
        )
        lines.append(f"Dialogue: 0,{_ts(start)},{_ts(end)},Block,,0,0,0,,{wrapped}")

    content = "\n".join(lines)
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    with open(output_path, "w", encoding="utf-8-sig") as f:
        f.write(content)
    logger.info("[ass_captions] Generated blocks %s: %d lines", output_path, len(lines) - 1)
    return output_path


def words_from_transcript(transcript: dict) -> list:
    """Extract word dicts from an AssemblyAI-style transcript."""
    words = transcript.get("words") or []
    return [
        {
            "text": w.get("text", ""),
            "start": w.get("start", 0) / 1000,
            "end": w.get("end", 0) / 1000,
        }
        for w in words
        if w.get("text")
    ]
