import asyncio
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from backend.core.events import emit
from backend.core.events.event_publisher import EventPublishError
from backend.core.events.event_types import DomainEvent, EventType
from backend.core.events.sync import graph_sync
from backend.workers import dispatch, indexing_worker


@pytest.mark.asyncio
async def test_memory_is_synced_directly_when_redis_is_down(monkeypatch):
    sync = AsyncMock()
    monkeypatch.setattr(emit, "publish_event", AsyncMock(side_effect=EventPublishError("down")))
    monkeypatch.setattr(graph_sync, "handle_graph_sync", sync)
    event = DomainEvent(type=EventType.MemoryCreated, user_id=str(uuid4()), payload={})

    await emit.emit_event(event)
    await asyncio.gather(*dispatch._running)

    sync.assert_awaited_once_with(event)


@pytest.mark.asyncio
async def test_jobs_run_here_when_celery_is_unavailable(monkeypatch):
    job = AsyncMock()
    monkeypatch.setattr(dispatch.settings, "use_celery_worker", True)
    monkeypatch.setattr(indexing_worker, "_async_index_memory", job)
    monkeypatch.setattr(
        indexing_worker.index_memory, "apply_async",
        lambda **kwargs: (_ for _ in ()).throw(ConnectionError("down")),
    )

    await dispatch.enqueue_index_memory({"content": "hi"})
    await asyncio.gather(*dispatch._running)

    job.assert_awaited_once_with({"content": "hi"})
