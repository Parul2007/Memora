"""
backend/workers/task_runtime.py

Runs async code inside Celery tasks.

Every task gets its own event loop, so database, Redis and Neo4j connections
must be created for that loop and closed with it. Reusing one from an earlier
task fails with "Event loop is closed" or "another operation is in progress".
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from typing import TypeVar

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from backend.config import settings
from backend.db.neo4j_client import close_neo4j
from backend.db.postgres import task_session_var
from backend.db.redis_client import close_redis

logger = logging.getLogger(__name__)

T = TypeVar("T")


def run_async_task(operation: Callable[[], Awaitable[T]]) -> T:
    """Run an async function with connections that live only for this task."""

    async def _run() -> T:
        engine = create_async_engine(
            settings.postgres_url,
            pool_size=2,
            max_overflow=2,
            pool_timeout=30,
            connect_args={"statement_cache_size": 0},
        )
        token = task_session_var.set(
            async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
        )
        try:
            return await operation()
        finally:
            task_session_var.reset(token)
            for close in (engine.dispose, close_redis, close_neo4j):
                try:
                    await close()
                except Exception:
                    logger.warning("task_connection_close_failed", exc_info=True)

    return asyncio.run(_run())
