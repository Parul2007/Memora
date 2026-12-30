"""
Measure how often Memora finds the right memory for a question.

    python -m benchmarks.retrieval_quality

Uses 100 hand-written memories and 83 questions that each have one correct
memory (benchmarks/data/memories.json). Questions are worded differently from
the memory they ask about, so matching words is not enough.

Runs the real retriever, reranker and context assembler. Only the databases are
replaced, by exact search in memory, so nothing is read from or written to them.
Needs GEMINI_API_KEY (or HF_API_TOKEN) for the embeddings: 183 short texts.
"""

import asyncio
import json
import logging
import math
import re
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import UUID

from backend.core.perception.embedder import embed_batch
from backend.core.retrieval_engine import multi_hop_retriever as retrieval
from backend.core.retrieval_engine.context_assembler import ContextAssembler
from backend.core.retrieval_engine.query_analyzer import QueryAnalysis
from backend.core.retrieval_engine.reranker import rerank
from backend.models.memory import Memory, MemorySearchQuery, MemoryType

HERE = Path(__file__).resolve().parent
USER = UUID(int=1)


def nearest(memories, embedding, k):
    return sorted(memories, key=lambda m: -sum(a * b for a, b in zip(embedding, m.embedding)))[:k]


class MemoryStore:
    """Same contract as the PostgreSQL stores: nearest neighbours of one type."""

    def __init__(self, memories):
        self.memories = memories

    async def search_by_vector(self, query_embedding, user_id, top_k=15, min_importance=None):
        found = [m for m in self.memories if min_importance is None or m.importance_score >= min_importance]
        return nearest(found, query_embedding, top_k)


class Retriever(retrieval.MultiHopRetriever):
    def __init__(self, memories, closest_first=True):
        self._stores = {t: MemoryStore([m for m in memories if m.memory_type == t]) for t in MemoryType}
        self._all = memories
        if not closest_first:
            # How candidates were cut before this benchmark was written
            self._closest = lambda found, _: sorted(found, key=lambda m: m.importance_score, reverse=True)

    async def _search_cold_store(self, query):
        return nearest(self._all, query.query_embedding, 10)

    async def _graph_lookup(self, entities, user_id):
        return []  # Measured without help from the graph


def keyword_ranking(memories, question):
    """BM25, the usual keyword search."""
    def words(text):
        return re.findall(r"[a-z0-9]+", text.lower())

    docs = [words(m.content) for m in memories]
    average = sum(map(len, docs)) / len(docs)
    seen_in = Counter(w for d in docs for w in set(d))

    def score(doc):
        counts = Counter(doc)
        return sum(
            math.log(1 + (len(docs) - seen_in[w] + 0.5) / (seen_in[w] + 0.5))
            * counts[w] * 2.5 / (counts[w] + 1.5 * (0.25 + 0.75 * len(doc) / average))
            for w in words(question) if w in counts
        )

    order = sorted(range(len(docs)), key=lambda i: -score(docs[i]))
    return [memories[i] for i in order if score(docs[i]) > 0][:8]


async def memora_ranking(retriever, question, embedding):
    query = MemorySearchQuery(user_id=USER, query_text=question, query_embedding=embedding)
    analysis = QueryAnalysis(original_query=question, search_memory_types=list(MemoryType))
    found = await retriever.retrieve(query, analysis)
    reranked = await rerank(question, found, query_embedding=embedding)
    return [r.memory for r in await ContextAssembler().assemble(question, reranked)]


async def embed_all(texts):
    vectors = []
    for start in range(0, len(texts), 50):
        for attempt in range(6):
            try:
                vectors += await embed_batch(texts[start:start + 50])
                break
            except Exception:
                if attempt == 5:
                    raise
                await asyncio.sleep(20)  # free tier limit per minute
    return vectors


def summary(ranks, contexts, everything):
    total = len(ranks)
    return {
        "hit_at_1": round(100 * sum(r == 1 for r in ranks) / total, 1),
        "hit_at_3": round(100 * sum(r is not None and r <= 3 for r in ranks) / total, 1),
        "hit_at_8": round(100 * sum(r is not None for r in ranks) / total, 1),
        "mrr": round(sum(1 / r for r in ranks if r) / total, 3),
        "context_reduction_percent": round(100 * (1 - sum(contexts) / total / everything), 1),
    }


async def main():
    logging.disable(logging.WARNING)
    rows = json.loads((HERE / "data/memories.json").read_text())
    asked = [r for r in rows if r["question"]]
    vectors = await embed_all([r["fact"] for r in rows] + [r["question"] for r in asked])

    now = datetime.now(timezone.utc)
    memories = [
        Memory(id=UUID(int=r["id"] + 100), user_id=USER, content=r["fact"], memory_type=MemoryType(r["type"]),
               embedding=v, importance_score=r["importance"],
               created_at=now - timedelta(days=r["age_days"]), updated_at=now)
        for r, v in zip(rows, vectors)
    ]
    questions = list(zip(asked, vectors[len(rows):]))
    everything = sum(len(m.content) for m in memories)

    methods = {
        "keyword_search": None,
        "memora_before_fix": Retriever(memories, closest_first=False),
        "memora": Retriever(memories),
    }
    results = {}
    for name, retriever in methods.items():
        ranks, contexts = [], []
        for row, embedding in questions:
            if retriever is None:
                found = keyword_ranking(memories, row["question"])
            else:
                found = await memora_ranking(retriever, row["question"], embedding)
            ids = [m.id.int - 100 for m in found]
            ranks.append(ids.index(row["id"]) + 1 if row["id"] in ids else None)
            contexts.append(sum(len(m.content) for m in found))
        results[name] = summary(ranks, contexts, everything)
    print(json.dumps({"memories": len(memories), "questions": len(questions), "results": results}, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
