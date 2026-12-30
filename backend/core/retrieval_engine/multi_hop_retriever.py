"""
backend/core/retrieval_engine/multi_hop_retriever.py

Parallel retrieval across warm stores, cold archive, and knowledge graph.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Iterable
from uuid import UUID

from sqlalchemy import text

from backend.config import settings
from backend.db.postgres import AsyncSessionLocal
from backend.db.qdrant_client import (
    qdrant, Filter, FieldCondition, MatchValue
)
from backend.models.memory import (
    Memory,
    MemorySearchQuery,
    MemoryType,
)
from backend.core.retrieval_engine.query_analyzer import (
    QueryAnalysis,
)
from backend.core.long_term_memory.stores.episodic_store import (
    EpisodicStore,
)
from backend.core.long_term_memory.stores.semantic_store import (
    SemanticStore,
)
from backend.core.long_term_memory.stores.procedural_store import (
    ProceduralStore,
)
from backend.core.long_term_memory.stores.emotional_store import (
    EmotionalStore,
)
from backend.core.knowledge_graph.relational_inference import (
    RelationalInference,
)
from backend.core.knowledge_graph.graph_client import GraphClient
from backend.db.neo4j_client import get_neo4j_driver


logger = logging.getLogger(__name__)


class MultiHopRetrieverError(Exception):
    """Raised when retrieval fails."""


class MultiHopRetriever:
    def __init__(self) -> None:
        self._stores = {
            MemoryType.EPISODIC: EpisodicStore(),
            MemoryType.SEMANTIC: SemanticStore(),
            MemoryType.PROCEDURAL: ProceduralStore(),
            MemoryType.EMOTIONAL: EmotionalStore(),
        }

    async def retrieve(
        self,
        query: MemorySearchQuery,
        query_analysis: QueryAnalysis,
    ) -> list[Memory]:
        try:
            warm_task = self._search_warm_stores(
                query,
                query_analysis.search_memory_types,
            )

            cold_task = self._search_cold_store(
                query,
            )

            graph_task = self._graph_lookup(
                query_analysis.key_entities,
                query.user_id,
            )

            warm, cold, graph = await asyncio.gather(
                warm_task,
                cold_task,
                graph_task,
                return_exceptions=False,
            )

            merged = self._deduplicate(
                [
                    *warm,
                    *cold,
                    *graph,
                ]
            )

            if query_analysis.requires_multi_hop:
                hop = await self._multi_hop(
                    query,
                    merged,
                )

                merged = self._deduplicate(
                    [
                        *merged,
                        *hop,
                    ]
                )

            ranked = self._closest(
                merged,
                query.query_embedding,
            )[
                :settings.max_retrieval_candidates
            ]

            logger.info(
                "Retrieved %s warm, %s cold, %s graph candidates → %s after dedup",
                len(warm),
                len(cold),
                len(graph),
                len(ranked),
            )

            return ranked

        except Exception as exc:
            logger.exception(
                "multi_hop_retrieval_failed"
            )

            raise MultiHopRetrieverError(
                "Retrieval failed."
            ) from exc

    async def _search_warm_stores(
        self,
        query: MemorySearchQuery,
        memory_types: list[MemoryType],
    ) -> list[Memory]:
        tasks = []

        for memory_type in memory_types:
            store = self._stores.get(
                memory_type
            )

            if store:
                kwargs = {
                    "query_embedding": query.query_embedding,
                    "user_id": query.user_id,
                    "top_k": query.top_k,
                }
                if memory_type == MemoryType.EPISODIC:
                    kwargs["min_importance"] = query.min_importance

                tasks.append(
                    store.search_by_vector(**kwargs)
                )

        if not tasks:
            return []

        results = await asyncio.gather(
            *tasks,
            return_exceptions=True,
        )

        memories = []

        for result in results:
            if (
                isinstance(
                    result,
                    Exception,
                )
                or not result
            ):
                continue

            memories.extend(result)

        return memories

    async def _search_cold_store(
        self,
        query: MemorySearchQuery,
    ) -> list[Memory]:
        try:
            points = await qdrant.search(
                collection_name="memories",
                query_vector=query.query_embedding,
                limit=10,
                with_vectors=True,
                query_filter=Filter(
                    must=[
                        FieldCondition(
                            key="user_id",
                            match=MatchValue(value=str(query.user_id)),
                        )
                    ]
                ) if query.user_id else None
            )
            
            memories = []
            for point in points:
                if point.payload:
                    # Construct memory object from payload
                    from backend.models.memory import Memory, MemoryType
                    try:
                        memory = Memory(
                            id=point.id,
                            user_id=query.user_id,
                            content=point.payload.get("content", ""),
                            embedding=point.vector,
                            memory_type=MemoryType(point.payload.get("memory_type", "semantic")),
                            entities=point.payload.get("entities", []),
                            importance_score=point.payload.get("importance_score", 0.0),
                            emotional_weight=point.payload.get("emotional_weight", 0.0),
                            created_at=point.payload["created_at"],
                            updated_at=point.payload["updated_at"],
                            metadata=point.payload.get("metadata", {})
                        )
                        memories.append(memory)
                    except Exception:
                        logger.warning(
                            "cold_memory_skipped: %s", point.id, exc_info=True
                        )
                        continue
                        
            return memories

        except Exception:
            logger.warning(
                "cold_search_failed",
                exc_info=True,
            )
            return []

    async def _graph_lookup(
        self,
        entities: list[str],
        user_id: UUID,
    ) -> list[Memory]:
        try:
            if not entities:
                return []

            driver = await get_neo4j_driver()
            graph_client = GraphClient(driver)
            relational_inference = RelationalInference(graph_client)

            memory_ids = (
                await relational_inference.find_entity_memories(
                    entity_texts=entities,
                    user_id=user_id,
                )
            )

            if not memory_ids:
                return []

            # One query for all of them: every round trip to the database
            # delays the reply
            async with AsyncSessionLocal() as session:
                result = await session.execute(
                    text(
                        """
                        SELECT * FROM memories
                        WHERE user_id = :user_id
                        AND id = ANY(:ids)
                        AND (expires_at IS NULL OR expires_at > NOW())
                        ORDER BY importance_score DESC
                        LIMIT :limit
                        """
                    ),
                    {
                        "user_id": user_id,
                        "ids": memory_ids,
                        "limit": settings.max_retrieval_candidates,
                    },
                )
                found = [SemanticStore._hydrate(row) for row in result]

            return found

        except Exception:
            logger.warning(
                "graph_lookup_failed",
                exc_info=True,
            )

            return []

    async def _multi_hop(
        self,
        query: MemorySearchQuery,
        memories: list[Memory],
    ) -> list[Memory]:
        entities = set()

        for memory in memories:
            memory_entities = getattr(
                memory,
                "entities",
                [],
            )

            for entity in (
                memory_entities
            ):
                entities.add(
                    str(entity)
                )

        if not entities:
            return []

        return await self._graph_lookup(
            list(entities),
            query.user_id,
        )

    @staticmethod
    def _closest(
        memories: list[Memory],
        query_embedding: list[float],
    ) -> list[Memory]:
        """
        Order by similarity to the question. Importance only counts later, when
        the shortlist is scored: cutting by importance here would drop the
        memory that answers the question whenever it isn't an important one.
        """

        def similarity(memory: Memory) -> float:
            # Embeddings are stored normalised, so this is the cosine
            return sum(
                a * b
                for a, b in zip(query_embedding, memory.embedding or [])
            )

        return sorted(memories, key=similarity, reverse=True)

    @staticmethod
    def _deduplicate(
        memories: Iterable[Memory],
    ) -> list[Memory]:
        seen: set[UUID] = set()

        deduped = []

        for memory in memories:
            memory_id = getattr(
                memory,
                "id",
                None,
            )

            if (
                not memory_id
                or memory_id
                in seen
            ):
                continue

            seen.add(
                memory_id
            )

            deduped.append(
                memory
            )

        return deduped