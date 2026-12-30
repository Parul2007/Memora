"""
backend/workers/dispatch.py

Starts background jobs from the API.

By default jobs run inside the API process. Set USE_CELERY_WORKER=true to send
them to a separate Celery worker instead. A worker polls Redis every second,
even when idle, which uses up a metered Redis plan in about a week.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Coroutine
from typing import Any
from uuid import UUID

from backend.config import settings

logger = logging.getLogger(__name__)

# The event loop only keeps weak references to tasks
_running: set[asyncio.Task] = set()


def run_in_background(job: Coroutine[Any, Any, Any], name: str) -> None:
    async def _run() -> None:
        try:
            await job
        except Exception:
            logger.exception("Background job failed: %s", name)

    task = asyncio.create_task(_run(), name=name)
    _running.add(task)
    task.add_done_callback(_running.discard)


async def _send_to_worker(task: Any, *args: Any) -> bool:
    if not settings.use_celery_worker:
        return False
    try:
        await asyncio.to_thread(task.apply_async, args=args, retry=False)
        return True
    except Exception:
        logger.exception("Celery unavailable, running %s in this process", task.name)
        return False


async def enqueue_index_memory(payload: dict) -> None:
    from backend.workers.indexing_worker import _async_index_memory, index_memory

    if not await _send_to_worker(index_memory, payload):
        run_in_background(_async_index_memory(payload), name="index_memory")


async def enqueue_consolidation(session_id: UUID, user_id: UUID) -> None:
    from backend.core.long_term_memory.consolidation.pipeline import ConsolidationPipeline
    from backend.workers.consolidation_worker import consolidate_session

    if not await _send_to_worker(consolidate_session, str(session_id), str(user_id)):
        run_in_background(
            ConsolidationPipeline().run(session_id, user_id),
            name=f"consolidate_{session_id}",
        )
