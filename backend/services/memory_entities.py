"""
backend/services/memory_entities.py

Finds entities for memories saved without them.

This happens when the AI model was overloaded while the memory was being saved,
or when the memory was typed in on the dashboard. Memories stay unmarked until
the model answers, so a failed attempt is picked up again on the next pass.
"""

from __future__ import annotations

import asyncio
import json
import logging

from sqlalchemy import text

from backend.config import settings
from backend.core.long_term_memory.graph.entities import delete_memory_graph, update_memory_graph
from backend.core.perception.entity_extractor import extract_entities
from backend.db.postgres import AsyncSessionLocal
from backend.models.memory import Memory

logger = logging.getLogger(__name__)

BATCH_SIZE = 20
MODEL_CALL_PAUSE = 4.0  # seconds, to stay under the free per-minute limit
CHECK_INTERVAL = 600.0  # seconds between passes

_lock = asyncio.Lock()


async def find_entities(memory: Memory) -> None:
    """Set the memory's entities from its text and save them. Raises if the model fails."""
    found = await extract_entities(memory.content)
    memory.entities = [e["text"] for e in found]
    memory.metadata = {
        **memory.metadata,
        "entity_types": {e["text"]: e["label"] for e in found},
        "entities_checked": True,
    }
    async with AsyncSessionLocal() as db:
        await db.execute(
            text("""
                UPDATE memories
                SET entities = CAST(:entities AS jsonb), metadata = CAST(:metadata AS jsonb)
                WHERE id = :id
            """),
            {
                "entities": json.dumps(memory.entities),
                "metadata": json.dumps(memory.metadata),
                "id": memory.id,
            },
        )
        await db.commit()


async def fill_missing_entities() -> int:
    """Give memories without entities another try and link them in the graph."""
    if not settings.gemini_api_key:
        return 0

    async with _lock:
        async with AsyncSessionLocal() as db:
            rows = (await db.execute(
                text("""
                    SELECT * FROM memories
                    WHERE (expires_at IS NULL OR expires_at > NOW())
                      AND COALESCE(entities, '[]'::jsonb) = '[]'::jsonb
                      AND NOT COALESCE(metadata, '{}'::jsonb) ? 'entities_checked'
                    ORDER BY created_at DESC
                    LIMIT :limit
                """),
                {"limit": BATCH_SIZE},
            )).fetchall()

        filled = 0
        for row in rows:
            data = dict(row._mapping)
            if isinstance(data.get("embedding"), str):
                data["embedding"] = json.loads(data["embedding"])
            memory = Memory.model_validate(data)
            try:
                await find_entities(memory)
            except Exception as exc:
                # Most likely overloaded or rate limited, so the rest would fail too
                logger.warning("Entities still missing for memory %s: %s", memory.id, exc)
                break
            if memory.entities:
                await delete_memory_graph(memory.id, memory.user_id)
                await update_memory_graph(memory)
                filled += 1
            await asyncio.sleep(MODEL_CALL_PAUSE)

    if filled:
        logger.info("Entities added to %s memories", filled)
    return filled


async def keep_entities_filled() -> None:
    while True:
        try:
            await fill_missing_entities()
        except Exception:
            logger.exception("Looking for missing entities failed")
        await asyncio.sleep(CHECK_INTERVAL)
