from datetime import datetime, timezone
from uuid import uuid4

import pytest

from backend.core.retrieval_engine import hallucination_guard
from backend.models.memory import Memory, MemorySearchResult, MemoryType


@pytest.mark.asyncio
async def test_memories_survive_without_a_local_model(monkeypatch):
    monkeypatch.setattr(hallucination_guard.model_registry, "nli_model", None, raising=False)
    now = datetime.now(timezone.utc)
    results = [
        MemorySearchResult(
            memory=Memory(
                id=uuid4(), user_id=uuid4(), content="Likes tea",
                memory_type=MemoryType.SEMANTIC, embedding=[0.1] * 1024,
                created_at=now, updated_at=now,
            ),
            similarity_score=0.9,
        )
    ]

    assert await hallucination_guard.filter_contradictions("tea?", results) == results
