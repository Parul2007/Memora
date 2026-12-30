# Architecture

Memora is a Next.js frontend, one FastAPI backend and four data stores. PostgreSQL holds the original data. Everything in Qdrant and Neo4j can be rebuilt from it.

```mermaid
flowchart LR
    UI[Next.js frontend] -->|REST| API[FastAPI backend]
    API -->|live updates, SSE| UI
    API --> PG[(PostgreSQL + pgvector<br/>users, chats, memories)]
    API --> QD[(Qdrant<br/>vector copy)]
    API --> NEO[(Neo4j<br/>entity graph)]
    API --> RD[(Redis<br/>recent messages, events)]
    API --> LLM[Gemini<br/>chat, embeddings, entities]
```

| Store | Holds | If it goes down |
| :--- | :--- | :--- |
| PostgreSQL | Users, sessions, messages, memories with 1024-number embeddings | The app needs it |
| Qdrant | A second copy of the vectors, searched alongside PostgreSQL | Search uses PostgreSQL only |
| Neo4j | Entities, and which memories and entities they connect to | Chat works; the graph and Explore pages don't |
| Redis | Last messages of each chat, and events for live updates | Messages come from PostgreSQL; pages stop updating by themselves |

## What happens when you send a message

`backend/core/orchestration/bus.py` runs these steps and streams progress to the browser.

1. **Three AI calls start.** The message is embedded, a small model works out what kind of memory would answer it, and a third call finds the names in it.
2. **The message is saved** while those run.
3. **Memories are searched** in PostgreSQL, Qdrant and Neo4j at the same time.
4. **The best 8 are picked** (see [memory system](memory-system.md)) and put in the prompt with the recent conversation.
5. **The reply is streamed** word by word.
6. **New facts are extracted** from the message, checked for duplicates and saved.
7. **The graph is updated** in the background, and an event tells open pages to refresh.

The reply does not wait for the third AI call. It is the slowest, and only step 6 needs its result.

## Live updates

The backend publishes `MemoryCreated`, `MemoryUpdated`, `MemoryDeleted` and `GraphUpdated` on the Redis channel `memora:events`. Each open page listens through `GET /api/events/stream` (server-sent events) and reloads only the data that changed.

Redis pub/sub forgets a message if nobody is listening. So the graph is never updated through Redis alone: the API updates it directly, and Redis only carries the news to the browser.

## Background work

Background jobs run inside the API process. Setting `USE_CELERY_WORKER=true` moves session consolidation to a separate Celery worker. An idle worker sends Redis about 96 commands a minute, or 4 million a month, which is more than most free plans allow.

## Signing in

Supabase handles Google sign-in and issues a JWT. The backend verifies it on every request against Supabase's public keys, and every query filters by the user ID in the token. `APP_ENV=development` skips the login, so `start.sh` defaults to production.

## Where things are

| Path | Contents |
| :--- | :--- |
| `backend/api/` | HTTP endpoints |
| `backend/core/orchestration/` | The reply pipeline |
| `backend/core/retrieval_engine/` | Search, ranking and choosing context |
| `backend/core/long_term_memory/` | Saving, scoring, deduplicating and consolidating memories |
| `backend/core/knowledge_graph/` | Neo4j reads and writes |
| `backend/core/perception/` | Embeddings and entity extraction |
| `backend/core/llm.py` | All chat model calls, for either AI provider |
| `backend/services/` | Dashboard, index rebuild, entity retry |
| `frontend/src/` | Pages, components and the live update client |
| `benchmarks/` | Scripts behind the numbers in the README |
