from datetime import datetime, timezone
from uuid import uuid4

from backend.core.retrieval_engine.multi_hop_retriever import MultiHopRetriever
from backend.models.memory import Memory, MemoryType


def _memory(content, embedding, importance):
    now = datetime.now(timezone.utc)
    return Memory(
        id=uuid4(), user_id=uuid4(), content=content, memory_type=MemoryType.SEMANTIC,
        embedding=embedding, importance_score=importance, created_at=now, updated_at=now,
    )


def test_relevant_memory_comes_before_an_important_one():
    relevant = _memory("answers the question", [1.0, 0.0], 0.4)
    important = _memory("about something else", [0.0, 1.0], 0.95)

    assert MultiHopRetriever._closest([important, relevant], [1.0, 0.0])[0] is relevant
