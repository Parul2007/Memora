"""
backend/services/memory_reindex.py

Rebuilds embeddings, the vector index and the graph from PostgreSQL.

Vectors from different embedding models can't be compared, so changing the
model means embedding every memory again. PostgreSQL holds the original text,
which also makes this the way to refill an empty Qdrant or Neo4j.
"""

from __future__ import annotations

import asyncio
import json
import logging

from sqlalchemy import text

from backend.config import settings
from backend.core.long_term_memory.graph.entities import delete_memory_graph, update_memory_graph
from backend.core.long_term_memory.indexing.qdrant import upsert_memory
from backend.core.perception.embedder import embed_batch
from backend.core.perception.entity_extractor import extract_entities
from backend.db.neo4j_client import get_neo4j_driver
from backend.db.postgres import AsyncSessionLocal
from backend.models.memory import Memory

logger = logging.getLogger(__name__)

BATCH_SIZE = 50
MODEL_CALL_PAUSE = 4.0  # seconds, to stay under the free per-minute limit
STATE_KEY = "memory_index"

# Raise this to rebuild after changing how memories are indexed
INDEX_VERSION = 2


async def reindex_if_needed() -> None:
    """Rebuild when the embedding model or the Neo4j database has changed."""
    wanted = f"v{INDEX_VERSION}|{settings.active_embedding_model}|{settings.neo4j_uri}"

    async with AsyncSessionLocal() as db:
        await db.execute(text(
            "CREATE TABLE IF NOT EXISTS app_state (key TEXT PRIMARY KEY, value TEXT NOT NULL)"
        ))
        await db.commit()
        current = await db.scalar(
            text("SELECT value FROM app_state WHERE key = :key"), {"key": STATE_KEY}
        )
    if current == wanted:
        return

    # Fail before spending any model calls if the graph can't be written
    await get_neo4j_driver()

    count = await _reindex_all()

    async with AsyncSessionLocal() as db:
        await db.execute(
            text("""
                INSERT INTO app_state (key, value) VALUES (:key, :value)
                ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value
            """),
            {"key": STATE_KEY, "value": wanted},
        )
        await db.commit()
    logger.info("Memory index rebuilt: %s memories", count)


async def _refresh_entities(memory: Memory) -> None:
    """Replace entities found by the old pattern matching, if the model answers."""
    if not settings.gemini_api_key or "entity_types" in memory.metadata:
        return
    try:
        found = await extract_entities(memory.content)
    except Exception:
        logger.warning("Entities unchanged for memory %s", memory.id, exc_info=True)
        return

    memory.entities = [e["text"] for e in found]
    memory.metadata = {**memory.metadata, "entity_types": {e["text"]: e["label"] for e in found}}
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
    await asyncio.sleep(MODEL_CALL_PAUSE)


async def _reindex_all() -> int:
    async with AsyncSessionLocal() as db:
        rows = (await db.execute(text("""
            SELECT * FROM memories
            WHERE expires_at IS NULL OR expires_at > NOW()
            ORDER BY created_at
        """))).fetchall()

    for start in range(0, len(rows), BATCH_SIZE):
        batch = rows[start:start + BATCH_SIZE]
        vectors = await embed_batch([row.content for row in batch])

        async with AsyncSessionLocal() as db:
            for row, vector in zip(batch, vectors, strict=True):
                await db.execute(
                    text("UPDATE memories SET embedding = CAST(:v AS vector) WHERE id = :id"),
                    {"v": json.dumps(vector), "id": row.id},
                )
            await db.commit()

        for row, vector in zip(batch, vectors, strict=True):
            memory = Memory.model_validate({**row._mapping, "embedding": vector})
            await _refresh_entities(memory)
            await upsert_memory(memory)
            await delete_memory_graph(memory.id, memory.user_id)
            await update_memory_graph(memory)

    return len(rows)
