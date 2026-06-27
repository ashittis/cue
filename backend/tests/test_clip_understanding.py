"""
Standalone verification for Gemini video understanding (clip_understanding +
gemini_media). No DB / no pytest / no GCP project — run directly:

    venv/bin/python -m tests.test_clip_understanding

Covers the offline ladder and the pure normalisers (the parts that don't call
Gemini): every entry point degrades to a stub / None instead of raising when
video analysis is unavailable, and Gemini's loose JSON is coerced into the shapes
the rest of the app expects.
"""

import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Force the disabled path regardless of the dev environment.
os.environ["GOOGLE_CLOUD_PROJECT"] = ""

from services import clip_understanding as cu
from services import gemini_media
from utils.config import settings

# Settings are read live in the hot paths; pin the gate off for the test run.
settings.GOOGLE_CLOUD_PROJECT = ""


def _check(name: str, cond: bool):
    print(f"  {'✓' if cond else '✗'} {name}")
    assert cond, name


def test_transcribe_stub():
    transcript, segments = asyncio.run(cu.transcribe("/uploads/missing.mp4"))
    _check("transcribe returns a transcript dict", isinstance(transcript, dict) and "text" in transcript)
    _check("transcribe returns non-empty stub segments", bool(segments))
    _check("stub segments carry timestamps", all("start" in s and "end" in s for s in segments))


def test_source_analysis_disabled():
    out = asyncio.run(cu.analyse_source_video("/uploads/missing.mp4", "brand_marketing", None))
    _check("analyse_source_video returns None when disabled", out is None)


def test_clip_analysis_disabled():
    out = asyncio.run(cu.analyse_clip_window("/uploads/missing.mp4", 0.0, 12.0, "brand_marketing", None))
    _check("analyse_clip_window returns None when disabled", out is None)


def test_segment_coercion():
    raw = [
        {"start": 0, "end": 3, "text": "hi", "speaker": "A", "energy": 2.0, "visual": "x" * 500},
        {"start": 5, "end": 5},        # zero-length → dropped
        "not a dict",                  # junk → dropped
        {"start": "bad", "end": 1},    # unparseable → dropped
    ]
    segs = cu._coerce_segments(raw)
    _check("coerce keeps only the valid segment", len(segs) == 1)
    _check("energy is clamped to 0..1", segs[0]["energy"] == 1.0)
    _check("visual is truncated", len(segs[0]["visual"]) <= 240)


def test_storyboard_coercion():
    raw = [
        {"beat": "HOOK", "text": "open", "visual": "face", "duration": 99},
        {"beat": "weird-beat", "text": "body line", "visual": "", "duration": "4"},
        {"text": "", "visual": ""},    # empty → dropped
    ]
    sb = cu._coerce_storyboard(raw, "brand_marketing")
    _check("storyboard drops empty beats", len(sb) == 2)
    _check("duration is capped at 8s", all(1 <= b["duration"] <= 8 for b in sb))
    _check("visual falls back to text when missing", sb[1]["visual"] == "body line")
    _check("every beat has the 4 required keys",
           all({"beat", "text", "visual", "duration"} <= set(b) for b in sb))


def test_video_json_disabled_and_missing():
    # Disabled gate → None without touching disk.
    out = asyncio.run(gemini_media.analyse_video_json("/uploads/missing.mp4", "prompt"))
    _check("analyse_video_json returns None when disabled", out is None)
    # build_video_ref on a missing file → None (never raises).
    settings.CLIP_VIDEO_ANALYSIS = True
    settings.GOOGLE_CLOUD_PROJECT = "fake-project"
    ref = asyncio.run(gemini_media.build_video_ref("/uploads/definitely-missing.mp4"))
    _check("build_video_ref returns None for a missing file", ref is None)
    settings.GOOGLE_CLOUD_PROJECT = ""


def main():
    print("clip_understanding offline ladder + coercion")
    test_transcribe_stub()
    test_source_analysis_disabled()
    test_clip_analysis_disabled()
    test_segment_coercion()
    test_storyboard_coercion()
    test_video_json_disabled_and_missing()
    print("ALL PASSED")


if __name__ == "__main__":
    main()
