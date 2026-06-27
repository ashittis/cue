"""
Standalone verification for the cinematic pipeline (Narrative → Scene → Shot → EDL).
No DB / no pytest — run directly:

    venv/bin/python -m tests.test_cinematic_pipeline

Covers the pure logic that doesn't need Postgres or API creds: narrative stub,
scene grouping + shot decomposition, the hybrid-timing helpers (even word timings),
and the cinematic EDL builder's audio/transition/caption branches + the
no-shot_plan fallback.
"""

import asyncio
import os
import sys
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from services import narrative_agent, scene_planner, cinematic_edl
from services.scene_planner import flatten_shots
from api.voice import even_word_timings, _char_alignment_to_words
from utils.config import settings


def _brief(**kw):
    base = dict(archetype="story", intensity=None, audience={"region": "South India"},
                casting={}, message={"core_message": "chase your dream"},
                tone={"emotional_register": "intimate"}, output={"platforms": ["instagram_reels"]})
    base.update(kw)
    return SimpleNamespace(**base)


def _force_stub():
    # No providers → deterministic stub paths everywhere.
    settings.GOOGLE_CLOUD_PROJECT = ""
    settings.OPENAI_API_KEY = ""
    settings.ELEVENLABS_API_KEY = ""


STORYBOARD = [
    {"beat": "hook", "text": "I almost gave up.", "visual": "boy at station", "duration": 4},
    {"beat": "escalation", "text": "Every door slammed.", "visual": "city streets", "duration": 6},
    {"beat": "payoff", "text": "Then it changed.", "visual": "sunrise", "duration": 5},
]
CAST = [
    {"index": 0, "characters": ["Boy"], "location": "Station", "speaker": None},
    {"index": 1, "characters": ["Boy"], "location": "Station", "speaker": None},  # same scene as 0
    {"index": 2, "characters": ["Boy"], "location": "Hilltop", "speaker": None},
]


def test_narrative_stub():
    _force_stub()
    out = asyncio.run(narrative_agent.expand_narrative("chase your dream", _brief(), "story", 45))
    assert out["archetype"] == "story" and out["structure"] and out["target_duration"] == 45
    assert out["emotional_arc"] and out["genre"]
    print("✓ narrative stub: archetype-shaped spec with arc + structure")


def test_scene_grouping_and_shots():
    _force_stub()
    cine = asyncio.run(scene_planner.plan_scenes(STORYBOARD, CAST, {"genre": "drama"}, _brief(), "story"))
    # Beats 0+1 share Station + Boy → one scene; beat 2 (Hilltop) → its own.
    assert len(cine["scenes"]) == 2, f"expected 2 scenes, got {len(cine['scenes'])}"
    shots = flatten_shots(cine)
    assert len(shots) >= 3
    assert all(s["shot_type"] in {"wide", "medium", "close", "reaction", "insert"} for s in shots)
    assert all(s["index"] == i for i, s in enumerate(shots)), "shot indices must be global + ordered"
    assert cine["timing_status"] == "estimated"
    print(f"✓ scene grouping: {len(cine['scenes'])} scenes, {len(shots)} shots, global indices")


def test_timing_helpers():
    words = even_word_timings("one two three four", 4.0)
    assert len(words) == 4 and words[0]["start"] == 0.0 and abs(words[-1]["end"] - 4.0) < 1e-6
    # Char alignment → words on whitespace boundaries.
    chars = list("hi  yo")
    starts = [0.0, 0.1, 0.2, 0.3, 0.4, 0.5]
    ends = [0.1, 0.2, 0.3, 0.4, 0.5, 0.6]
    w = _char_alignment_to_words(chars, starts, ends)
    assert [x["text"] for x in w] == ["hi", "yo"]
    print("✓ timing helpers: even distribution + char→word alignment")


def test_cinematic_edl_branches():
    _force_stub()
    sp = [
        {"shot_id": "s0", "scene_id": "sc-0", "timeline_start": 0, "timeline_end": 4,
         "clip_url": "/uploads/c0.mp4", "keyframe_a": "/uploads/a.png", "voice_url": None,
         "has_dialogue": True, "transition_in": "cut",
         "word_timings": [{"text": "Hello", "start": 0, "end": 1}]},
        {"shot_id": "s1", "scene_id": "sc-1", "timeline_start": 4, "timeline_end": 7,
         "clip_url": None, "keyframe_a": "/uploads/b.png", "voice_url": "/uploads/v1.mp3",
         "has_dialogue": False, "transition_in": "xfade", "word_timings": []},
        {"shot_id": "s2", "scene_id": "sc-1", "timeline_start": 7, "timeline_end": 9,
         "clip_url": None, "keyframe_a": "/uploads/c.png", "voice_url": None,
         "has_dialogue": False, "transition_in": "cut", "word_timings": []},
    ]
    cine = {"version": 1, "timing_status": "locked",
            "scenes": [{"id": "sc-0", "index": 0, "shots": []}], "shot_plan": sp}
    edl = cinematic_edl.build_cinematic_edl(SimpleNamespace(edl=None), {"cinematic": cine}, _brief(), settings)

    v1 = [i for i in edl["items"] if i["track_id"] == "trk-v1"]
    a1 = [i for i in edl["items"] if i["track_id"] == "trk-a1"]
    assert len(v1) == 3 and len(a1) == 2, "3 video items; 2 audio (dialogue clip + narration mp3)"
    assert "ken_burns" not in v1[0] and "ken_burns" in v1[1], "stills get Ken Burns, clips don't"
    assert len(edl["transitions"]) == 1 and edl["transitions"][0]["xfade"] == "fade", "only xfade → dissolve"
    assert edl["transitions"][0]["from_item"] == v1[0]["id"] and edl["transitions"][0]["to_item"] == v1[1]["id"]
    assert edl["captions"] and edl["captions"][0]["words"][0]["text"] == "Hello"
    assert edl["meta"]["source_mode"] == "cinematic"
    assert [t["id"] for t in edl["tracks"]] == ["trk-v2", "trk-v1", "trk-a1", "trk-a2"]
    print("✓ cinematic EDL: dialogue/narration/silent + transition + captions + tracks")


def test_edl_fallback_without_shot_plan():
    _force_stub()
    # lock-timing skipped → no shot_plan; builder derives from scene est_duration.
    cine = asyncio.run(scene_planner.plan_scenes(STORYBOARD, CAST, None, _brief(), "story"))
    for s in flatten_shots(cine):
        s["keyframe_a"] = "/uploads/x.png"  # give each shot a renderable still
    cine["shot_plan"] = []
    edl = cinematic_edl.build_cinematic_edl(SimpleNamespace(edl=None), {"cinematic": cine}, _brief(), settings)
    v1 = [i for i in edl["items"] if i["track_id"] == "trk-v1"]
    assert len(v1) == len(flatten_shots(cine)) and edl["duration"] > 0
    print(f"✓ EDL fallback (no shot_plan): {len(v1)} items from est_duration, dur {edl['duration']}s")


if __name__ == "__main__":
    test_narrative_stub()
    test_scene_grouping_and_shots()
    test_timing_helpers()
    test_cinematic_edl_branches()
    test_edl_fallback_without_shot_plan()
    print("\nALL CINEMATIC PIPELINE TESTS PASSED ✓")
