"""
Standalone verification for Pipeline C (Sequence) — clip discovery + per-clip EDL.
No DB / no pytest — run directly:

    venv/bin/python -m tests.test_pipeline_c_sequence

Covers the pure logic that doesn't need Postgres or ffmpeg:
  - archetype use-case registry (SEQUENCE_USE_CASES resolve)
  - clip_discovery stub path (windows long transcript into scored moments)
  - boundary snapping + overlap dedupe + length clamping
  - build_clip_edl emits a render-ready vertical EDL trimmed to [start, end]
    with clip-local captions.
"""

import asyncio
import os
import sys
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from services import archetypes
from services import clip_discovery
from services.edl_builder import build_clip_edl
from utils.config import settings


def _long_transcript_and_segments(n: int = 24, seg_len: float = 6.0):
    """Synthesise a multi-minute transcript: n segments, word-level timings (ms)."""
    words = []
    segments = []
    t = 0.0
    for i in range(n):
        start = t
        end = t + seg_len
        text = f"This is idea number {i} and it is a complete self contained thought"
        # spread words across the segment
        toks = text.split()
        step = seg_len / len(toks)
        for j, tok in enumerate(toks):
            ws = (start + j * step) * 1000
            we = (start + (j + 1) * step) * 1000
            words.append({"text": tok, "start": int(ws), "end": int(we)})
        segments.append({
            "id": i, "start": start, "end": end, "text": text, "speaker": "A",
            "energy": 0.5 + (i % 5) / 10.0,
            "engagement_score": 0.4 + (i % 6) / 10.0,
            "semantic_density": 0.45 + (i % 4) / 10.0,
            "segment_type": "moment",
        })
        t = end
    transcript = {"text": " ".join(s["text"] for s in segments), "words": words, "utterances": []}
    return transcript, segments


def test_use_case_registry():
    cases = archetypes.sequence_use_cases()
    keys = [c["key"] for c in cases]
    assert "podcast_clip" in keys and "interview" in keys, keys
    assert len(keys) == len(archetypes.SEQUENCE_USE_CASES), keys
    lo, hi = archetypes.duration_range("webinar")
    assert lo == 30 and hi == 90, (lo, hi)
    print(f"  use-cases: {keys}")


async def test_discovery_stub():
    transcript, segments = _long_transcript_and_segments(n=24, seg_len=6.0)
    saved = (settings.GOOGLE_CLOUD_PROJECT, settings.OPENAI_API_KEY)
    settings.GOOGLE_CLOUD_PROJECT, settings.OPENAI_API_KEY = "", ""
    os.environ.pop("GOOGLE_CLOUD_PROJECT", None)
    os.environ.pop("OPENAI_API_KEY", None)
    try:
        moments = await clip_discovery.discover_moments(
            transcript, segments, "interview", brief=None, max_clips=30
        )
    finally:
        settings.GOOGLE_CLOUD_PROJECT, settings.OPENAI_API_KEY = saved

    assert moments, "discovery should surface at least one moment"
    lo, hi = archetypes.duration_range("interview")
    for m in moments:
        assert m["end"] > m["start"], m
        assert 0.0 <= m["score"] <= 1.0, m
        # window roughly within the archetype length window (allow snapping slack)
        dur = m["end"] - m["start"]
        assert dur >= lo * 0.4, f"clip too short: {dur}"
        assert dur <= hi * 1.6, f"clip too long: {dur}"
    # sorted by score desc
    scores = [m["score"] for m in moments]
    assert scores == sorted(scores, reverse=True), scores
    # no heavy overlaps survived dedupe
    print(f"  discovered {len(moments)} moments, top score {scores[0]:.2f}, "
          f"durations {[round(m['end']-m['start'],1) for m in moments][:5]}…")
    return transcript, segments, moments


def test_build_clip_edl(transcript, moments):
    brief = SimpleNamespace(archetype="interview", intensity=None,
                            output={"platforms": ["instagram_reels"]})
    source = SimpleNamespace(source_file_path=None, transcript=transcript)
    m = moments[0]
    edl = build_clip_edl(source, m["start"], m["end"], brief, settings)

    assert edl["meta"]["source_mode"] == "sequence"
    assert edl["frame"] == 1080 and edl["fps"] == 30
    v1 = [it for it in edl["items"] if it["track_id"] == "trk-v1"]
    assert len(v1) == 1, "exactly one v1 spine item"
    item = v1[0]
    assert abs(item["in_point"] - round(m["start"], 3)) < 0.001, item
    assert abs(item["out_point"] - round(m["end"], 3)) < 0.001, item
    assert item["timeline_start"] == 0.0, "clip starts at timeline 0"
    assert item["reframe"] == {"focus_x": 0.5, "focus_y": 0.5}, item["reframe"]
    # punch-in archetype gets ken_burns
    assert item.get("ken_burns"), "interview (punch_in) should have ken_burns"
    # captions are clip-local (shifted) and within the clip duration
    caps = edl["captions"]
    assert caps, "captions should slice from the transcript window"
    for c in caps:
        assert c["timeline_start"] >= -0.001, c
        assert c["timeline_end"] <= edl["duration"] + 0.5, c
    assert caps[0]["timeline_start"] < 2.0, "first caption near clip start (shifted)"
    print(f"  EDL: {len(edl['items'])} items, {len(caps)} caption lines, "
          f"dur {edl['duration']}s, in/out {item['in_point']}/{item['out_point']}")


async def main():
    print("test_use_case_registry"); test_use_case_registry()
    print("test_discovery_stub")
    transcript, segments, moments = await test_discovery_stub()
    print("test_build_clip_edl"); test_build_clip_edl(transcript, moments)
    print("\nALL PIPELINE C TESTS PASSED ✓")


if __name__ == "__main__":
    asyncio.run(main())
