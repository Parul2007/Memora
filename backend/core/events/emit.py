"""
backend/core/events/emit.py

Send a domain event and keep the graph in sync.
"""

from __future__ import annotations

import logging

from backend.core.events.event_publisher import EventPublishError, publish_event
from backend.core.events.event_types import DomainEvent, EventType
from backend.db.postgres import task_session_var
from backend.workers.dispatch import run_in_background

logger = logging.getLogger(__name__)

_GRAPH_EVENTS = {
    EventType.MemoryCreated,
    EventType.MemoryUpdated,
    EventType.MemoryDeleted,
}


async def emit_event(event: DomainEvent) -> None:
    """
    Publish for live UI updates, and sync the graph and vector store.

    Redis pub/sub drops events nobody is listening for, such as during a
    restart, so the API does the sync itself. Celery tasks close their
    connections when they finish, so they leave it to the API's event router.
    """
    sync_here = event.type in _GRAPH_EVENTS and task_session_var.get() is None
    if sync_here:
        event.payload["synced"] = True

    try:
        await publish_event(event)
    except EventPublishError:
        logger.warning("Redis unavailable, no live update for %s", event.type)
        sync_here = event.type in _GRAPH_EVENTS

    if sync_here:
        from backend.core.events.sync.graph_sync import handle_graph_sync

        run_in_background(handle_graph_sync(event), name=f"graph_sync_{event.event_id}")
