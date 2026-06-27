"""
Pluggable publishing layer for the Intelligence Calendar.

PublisherBase is the seam between the scheduler and the outside world. The
StubPublisher ships now — it validates the render exists and returns a synthetic
URL so the whole schedule → publish → status pipeline runs end-to-end without any
real platform credentials. Real per-platform adapters (Instagram Graph, TikTok,
YouTube Data) slot in behind the same interface later; they need OAuth + business
accounts + app review, so they are registered but inert for now.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass


@dataclass
class PublishResult:
    ok: bool
    published_url: str | None = None
    error: str | None = None


class PublisherBase:
    """One method: take a schedule + its video and publish it. Implementations must
    not raise for expected failures — return PublishResult(ok=False, error=...)."""

    name = "base"

    async def publish(self, schedule, video, settings) -> PublishResult:  # pragma: no cover - interface
        raise NotImplementedError


class StubPublisher(PublisherBase):
    """Simulates a successful publish. No network, no credentials — used until real
    platform adapters land. Fails only when there is genuinely nothing to publish."""

    name = "stub"

    async def publish(self, schedule, video, settings) -> PublishResult:
        if not video or not video.preview_url:
            return PublishResult(ok=False, error="Video has no rendered output to publish")
        # Simulate a brief upload so status transitions are observable.
        await asyncio.sleep(0.2)
        return PublishResult(
            ok=True,
            published_url=f"https://stub.local/{schedule.platform}/{schedule.id}",
        )


class _LivePublisherStub(PublisherBase):
    """Placeholder for the real OAuth-backed adapters. Registered so the factory is
    complete, but inert — selecting PUBLISH_PUBLISHER=live surfaces a clear error
    until the per-platform adapters are implemented."""

    name = "live"

    async def publish(self, schedule, video, settings) -> PublishResult:
        raise NotImplementedError(
            "Live platform publishing is not implemented yet. "
            "Set PUBLISH_PUBLISHER=stub or add a real adapter for "
            f"{schedule.platform!r}."
        )


_PUBLISHERS: dict[str, PublisherBase] = {
    "stub": StubPublisher(),
    "live": _LivePublisherStub(),
}


def get_publisher(settings) -> PublisherBase:
    """Resolve the configured publisher; falls back to the stub for unknown values."""
    return _PUBLISHERS.get(getattr(settings, "PUBLISH_PUBLISHER", "stub"), _PUBLISHERS["stub"])
