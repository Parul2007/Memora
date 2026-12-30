import asyncio
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from backend.core.events import emit
from backend.core.events.event_types import DomainEvent, EventType
from backend.core.events.sync import graph_sync
from backend.workers import dispatch


@pytest.mark.asyncio
async def test_api_syncs_its_own_events_even_when_redis_works(monkeypatch):
    sync = AsyncMock()
    monkeypatch.setattr(emit, "publish_event", AsyncMock())
    monkeypatch.setattr(graph_sync, "handle_graph_sync", sync)
    event = DomainEvent(type=EventType.MemoryCreated, user_id=str(uuid4()), payload={})

    await emit.emit_event(event)
    await asyncio.gather(*dispatch._running)

    sync.assert_awaited_once_with(event)
    assert event.payload["synced"] is True


@pytest.mark.asyncio
async def test_worker_events_are_left_to_the_router(monkeypatch):
    sync = AsyncMock()
    monkeypatch.setattr(emit, "publish_event", AsyncMock())
    monkeypatch.setattr(graph_sync, "handle_graph_sync", sync)
    event = DomainEvent(type=EventType.MemoryCreated, user_id=str(uuid4()), payload={})

    token = emit.task_session_var.set(object())
    try:
        await emit.emit_event(event)
        await asyncio.gather(*dispatch._running)
    finally:
        emit.task_session_var.reset(token)

    sync.assert_not_awaited()
    assert "synced" not in event.payload
