"""
Standalone verification for the Intelligence Calendar publishing layer. No DB / no
pytest — run directly:

    venv/bin/python -m tests.test_publish_scheduler

Covers the pure logic that doesn't need Postgres: the StubPublisher success/failure
decisions, the publisher factory, and that the live adapter is inert. The DB-backed
tick (publish_due) is exercised via the manual API flow in the feature plan's
verification section.
"""

import asyncio
import os
import sys
from types import SimpleNamespace

# Run from backend/ regardless of cwd.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from services.publisher import StubPublisher, get_publisher, _LivePublisherStub


def _schedule(platform="instagram_reels"):
    return SimpleNamespace(id="sched-123", platform=platform)


def _video(preview_url="/uploads/renders/render_abc_instagram_reels.mp4"):
    return SimpleNamespace(preview_url=preview_url)


def _ok(label, cond):
    print(f"  {'✓' if cond else '✗ FAIL'} {label}")
    if not cond:
        raise AssertionError(label)


async def test_stub_publishes_ready_video():
    print("test_stub_publishes_ready_video")
    res = await StubPublisher().publish(_schedule("tiktok"), _video(), SimpleNamespace())
    _ok("ok=True for a video with a render", res.ok)
    _ok("synthetic published_url includes platform", "tiktok" in (res.published_url or ""))
    _ok("synthetic published_url includes schedule id", "sched-123" in (res.published_url or ""))
    _ok("no error on success", res.error is None)


async def test_stub_fails_without_render():
    print("test_stub_fails_without_render")
    res = await StubPublisher().publish(_schedule(), _video(preview_url=None), SimpleNamespace())
    _ok("ok=False when no preview_url", res.ok is False)
    _ok("error explains why", bool(res.error))
    _ok("no published_url on failure", res.published_url is None)


async def test_factory_selects_stub():
    print("test_factory_selects_stub")
    _ok("stub for PUBLISH_PUBLISHER=stub", get_publisher(SimpleNamespace(PUBLISH_PUBLISHER="stub")).name == "stub")
    _ok("stub fallback for unknown value", get_publisher(SimpleNamespace(PUBLISH_PUBLISHER="???")).name == "stub")
    _ok("live for PUBLISH_PUBLISHER=live", get_publisher(SimpleNamespace(PUBLISH_PUBLISHER="live")).name == "live")


async def test_live_adapter_is_inert():
    print("test_live_adapter_is_inert")
    raised = False
    try:
        await _LivePublisherStub().publish(_schedule(), _video(), SimpleNamespace())
    except NotImplementedError:
        raised = True
    _ok("live adapter raises NotImplementedError", raised)


async def main():
    await test_stub_publishes_ready_video()
    await test_stub_fails_without_render()
    await test_factory_selects_stub()
    await test_live_adapter_is_inert()
    print("\nAll publish scheduler tests passed.")


if __name__ == "__main__":
    asyncio.run(main())
