# Memory system

## Types

| Type | Example | Starting importance |
| :--- | :--- | :--- |
| Semantic | "User is building Memora with FastAPI" | 0.70 |
| Procedural | "User writes tests before fixing a bug" | 0.65 |
| Emotional | "User felt proud after the demo" | 0.60 |
| Episodic | "User visited Lisbon in May" | 0.50 |

## Saving a memory

1. A language model rewrites the message as short facts and gives each a type. Small talk produces none.
2. Each fact is embedded as 1024 numbers.
3. **Importance** is scored from the type, the number of entities, emotion and length. Anything under 0.4 is dropped.
4. **Duplicates** are dropped: a fact is a duplicate if a memory of the same type has a cosine similarity of 0.92 or more.
5. The memory is saved in PostgreSQL, then copied to Qdrant and Neo4j.

If the AI provider is overloaded when entities are extracted, the memory is saved without them. A background pass looks for these every 10 minutes and links them (`backend/services/memory_entities.py`).

## Finding memories

1. **Search.** The nearest 15 of each requested type from PostgreSQL, the nearest 10 of any type from Qdrant, and every memory linked in Neo4j to a name in the question.
2. **Shortlist.** Duplicates are merged and the 15 closest to the question are kept.
3. **Score.** Each one gets

   ```
   0.50 × similarity + 0.20 × importance + 0.20 × recency + 0.10 × decay
   ```

   Recency falls from 1 to 0 over 30 days.
4. **Pick.** The best 8 go in the prompt, within a limit of about 3,000 tokens.

The shortlist must be cut by similarity. It used to be cut by importance, and the memory that answered the question reached the model only 29% of the time. Cutting by similarity raised that to 96% ([benchmarks](../benchmarks/README.md)).

## The graph

```mermaid
flowchart LR
    F((FastAPI)) -->|MENTIONED_IN| M1[Memory: building Memora...]
    N((Neo4j)) -->|MENTIONED_IN| M1
    F ---|RELATED_TO, strength 2| N
```

- **Nodes** are `Entity` (name, label, owner) and `Memory` (ID, type, importance).
- **`MENTIONED_IN`** links an entity to a memory that names it.
- **`RELATED_TO`** links entities named in the same memory. Its `strength` goes up by one each time they appear together again.
- Labels are person, place, organization, date, event, product, technology and concept.

Deleting a memory removes its node, and any entity that no other memory mentions.

## Consolidation

Ending a session starts a job that reads the episodic memories, asks the model for 3 to 5 lasting facts, resolves contradictions between existing facts, and saves the new ones as semantic memories.

## Not in use yet

Code for decay, retention and compression exists in `backend/core/long_term_memory/lifecycle/`, but nothing schedules it. Decay and retention delete memories, so they need testing first.
