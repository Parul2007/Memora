from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from backend.core.retrieval_engine import multi_hop_retriever
from backend.models.memory import MemorySearchQuery


@pytest.mark.asyncio
async def test_qdrant_results_become_memories(monkeypatch):
    # Same payload shape that indexing/qdrant.py writes
    point = SimpleNamespace(id=str(uuid4()), vector=[0.1] * 1024, payload={
        "content": "User lives in Gorakhpur",
        "memory_type": "semantic",
        "importance_score": 0.7,
        "emotional_weight": 0.0,
        "entities": ["Gorakhpur"],
        "created_at": "2026-12-30T10:00:00+00:00",
        "updated_at": "2026-12-30T10:00:00+00:00",
    })
    monkeypatch.setattr(multi_hop_retriever, "qdrant", SimpleNamespace(search=AsyncMock(return_value=[point])))

    query = MemorySearchQuery(user_id=uuid4(), query_text="where do I live", query_embedding=[0.1] * 1024)
    memories = await multi_hop_retriever.MultiHopRetriever()._search_cold_store(query)

    assert [m.content for m in memories] == ["User lives in Gorakhpur"]
