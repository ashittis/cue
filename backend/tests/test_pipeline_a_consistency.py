"""
Standalone verification for the Pipeline A Character & Prop Bible + consistency
wiring. No DB / no pytest — run directly:

    venv/bin/python -m tests.test_pipeline_a_consistency

Covers the pure logic that doesn't need Postgres: stub cast extraction, composer
scoping (explicit [VISIBLE:] + Face Authority), the off-by-default reference line,
entity dedupe, and stub-mode image generation.
"""

import asyncio
import os
import sys
from types import SimpleNamespace

# Run from backend/ regardless of cwd.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from services import cast_extractor
from services.broll_prompt_composer import compose_broll_prompt
from services.bible_ref_builder import ref_map_from_names
from services.broll_generator import generate_broll_for_opportunity, STUB_IMAGE
from utils.config import settings


def _fake_photo(path, primary=False):
    return SimpleNamespace(storage_path=path, is_primary=primary)


def _fake_bible(characters=(), locations=(), props=()):
    return SimpleNamespace(
        style_preset="lifestyle", palette_intent=None, mood=None, tone=None, avoid=None,
        characters=list(characters), locations=list(locations), props=list(props),
    )


def _fake_char(name, profile=None, description="", photos=()):
    return SimpleNamespace(name=name, profile=profile or {}, description=description,
                           photos=list(photos))


async def test_stub_extraction():
    storyboard = [
        {"beat": "hook", "text": "Maya wakes up tired", "visual": "Maya in bedroom"},
        {"beat": "problem", "text": "Maya tries coffee", "visual": "Maya at kitchen counter"},
        {"beat": "cta", "text": "Follow for more", "visual": "Profile to camera"},
    ]
    # Force the offline stub (don't hit any provider) for a deterministic check.
    saved = (settings.GOOGLE_CLOUD_PROJECT, settings.OPENAI_API_KEY)
    settings.GOOGLE_CLOUD_PROJECT, settings.OPENAI_API_KEY = "", ""
    try:
        res = await cast_extractor.extract_entities(storyboard, brief=None, archetype="brand_marketing")
    finally:
        settings.GOOGLE_CLOUD_PROJECT, settings.OPENAI_API_KEY = saved
    names = [c["name"] for c in res["characters"]]
    assert "Maya" in names, f"expected Maya as recurring character, got {names}"
    assert len(res["beats"]) == 3, "per-beat map should cover every beat"
    b0 = next(b for b in res["beats"] if b["index"] == 0)
    assert "Maya" in b0["characters"], "Maya should be visible in beat 0"
    assert res["beats"][2]["characters"] == [], "beat 2 has no recurring character"
    print("✓ stub extraction: recurring character + per-beat map")


async def test_composer_explicit_scope_and_off_mode():
    settings.REFERENCE_IMAGE_MODE = "off"
    char = _fake_char("Maya", profile={"hair": "long black", "skin_tone": "brown"},
                      photos=[_fake_photo("/uploads/x.png", primary=True)])
    bible = _fake_bible(characters=[char])
    seg = {"text": "Maya wakes up", "type": "hook"}
    opp = {"description": "bedroom morning", "suggested_prompt": "bedroom morning"}

    prompt, refs = await compose_broll_prompt(
        seg, opp, bible, brief=None, visible_characters=["Maya"], visible_locations=[])
    assert prompt.startswith("[VISIBLE: Maya]"), "explicit scope should drive the VISIBLE tag"
    assert "[FACE AUTHORITY — Maya" in prompt, "Face Authority block missing"
    assert "Reference photo attached" not in prompt, "must not claim a photo when mode is off"
    assert refs == [], f"no refs should be passed when mode is off, got {refs}"
    print("✓ composer: explicit [VISIBLE:] + Face Authority, no false photo claim (mode off)")


async def test_composer_ref_mode_on():
    settings.REFERENCE_IMAGE_MODE = "openai_edit"
    try:
        char = _fake_char("Maya", photos=[_fake_photo("/uploads/x.png", primary=True)])
        bible = _fake_bible(characters=[char])
        seg = {"text": "Maya", "type": "hook"}
        opp = {"description": "scene", "suggested_prompt": "scene"}
        prompt, refs = await compose_broll_prompt(
            seg, opp, bible, brief=None, visible_characters=["Maya"], visible_locations=[])
        assert refs == ["/uploads/x.png"], f"ref should be attached when mode on, got {refs}"
        assert "Reference photo attached" in prompt
    finally:
        settings.REFERENCE_IMAGE_MODE = "off"
    print("✓ composer: reference attached + photo claim when mode on")


def test_ref_map_includes_photoless_character():
    char = _fake_char("Ravi", photos=[])  # no photo yet
    bible = _fake_bible(characters=[char])
    m = ref_map_from_names(bible, ["Ravi"])
    assert "Ravi" in m and m["Ravi"] == [], "photoless char must still be scoped (text profile)"
    print("✓ ref_map_from_names: photoless character still scoped")


def test_upsert_dedupe():
    from api.script import _upsert_entities
    existing = _fake_char("Maya")
    bible = SimpleNamespace(id="b1", characters=[existing], locations=[], props=[])
    added_objs = []
    db = SimpleNamespace(add=lambda o: added_objs.append(o))
    entities = {
        "characters": [{"name": "Maya", "description": "dup"},
                       {"name": "maya", "description": "case dup"},
                       {"name": "Ravi", "description": "new"}],
        "locations": [], "props": [],
    }
    added = _upsert_entities(db, bible, entities)
    assert added["characters"] == 1, f"only Ravi is new, got {added}"
    assert added_objs[0].name == "Ravi"
    assert added_objs[0].source == "auto"
    print("✓ _upsert_entities: case-insensitive dedupe, new marked auto")


async def test_stub_image_generation():
    # No creds + refs + mode off → stub, no exception.
    settings.REFERENCE_IMAGE_MODE = "off"
    saved = (settings.GOOGLE_CLOUD_PROJECT, settings.OPENAI_API_KEY)
    settings.GOOGLE_CLOUD_PROJECT, settings.OPENAI_API_KEY = "", ""
    try:
        url = await generate_broll_for_opportunity(
            prompt="anything", bible_ctx={}, reference_image_paths=["/uploads/x.png"])
        assert url == STUB_IMAGE, f"expected stub, got {url}"
    finally:
        settings.GOOGLE_CLOUD_PROJECT, settings.OPENAI_API_KEY = saved
    print("✓ stub image generation: no creds → STUB_IMAGE, refs ignored safely")


async def main():
    await test_stub_extraction()
    await test_composer_explicit_scope_and_off_mode()
    await test_composer_ref_mode_on()
    test_ref_map_includes_photoless_character()
    test_upsert_dedupe()
    await test_stub_image_generation()
    print("\nALL PIPELINE A CONSISTENCY CHECKS PASSED")


if __name__ == "__main__":
    asyncio.run(main())
