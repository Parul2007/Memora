import asyncio
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from backend.core.events import emit
from backend.core.events.event_publisher import EventPublishError
from backend.core.events.event_types import DomainEvent, EventType
from backend.core.events.sync import graph_sync
from backend.core.long_term_memory.consolidation import pipeline
from backend.workers import consolidation_worker, dispatch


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
    run = AsyncMock()
    monkeypatch.setattr(dispatch.settings, "use_celery_worker", True)
    monkeypatch.setattr(pipeline.ConsolidationPipeline, "run", run)
    monkeypatch.setattr(
        consolidation_worker.consolidate_session, "apply_async",
        lambda **kwargs: (_ for _ in ()).throw(ConnectionError("down")),
    )
    session_id, user_id = uuid4(), uuid4()

    await dispatch.enqueue_consolidation(session_id, user_id)
    await asyncio.gather(*dispatch._running)

    run.assert_awaited_once_with(session_id, user_id)
