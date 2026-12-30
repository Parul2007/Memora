"""
backend/core/events/emit.py

Send a domain event, and keep the graph in sync even when Redis is down.
"""

from __future__ import annotations

import logging

from backend.core.events.event_publisher import EventPublishError, publish_event
from backend.core.events.event_types import DomainEvent, EventType
from backend.workers.dispatch import run_in_background

logger = logging.getLogger(__name__)

_GRAPH_EVENTS = {
    EventType.MemoryCreated,
    EventType.MemoryUpdated,
    EventType.MemoryDeleted,
}


async def emit_event(event: DomainEvent) -> None:
    """
    Publish through Redis. If Redis is unavailable, sync the graph and vector
    store directly; only live UI updates are lost.
    """
    try:
        await publish_event(event)
    except EventPublishError:
        if event.type not in _GRAPH_EVENTS:
            return
        logger.warning("Redis unavailable, syncing %s directly", event.type)

        from backend.core.events.sync.graph_sync import handle_graph_sync

        run_in_background(handle_graph_sync(event), name=f"graph_sync_{event.event_id}")
