# Benchmarks

These scripts produce the numbers in the main README. "Before" is commit `342d645`, the first version, unless noted. The raw output is in [`results/`](results).

| What | Before | Now | Change | Script |
| :--- | ---: | ---: | ---: | :--- |
| Right memory reaches the model | 28.9% | 96.4% | 3.3x | `retrieval_quality.py` |
| Memory text sent, compared with sending all of it | | | 92% less | `retrieval_quality.py` |
| First word of a reply | 4.23 s | 1.95 s | 54% less time | `api_latency.py` |
| Dashboard request | 316 ms | 196 ms | 38% less time | `api_latency.py` |
| Memory list request | 293 ms | 82 ms | 72% less time | `api_latency.py` |
| Redis commands while idle, per month | 4.2 million | 0 | | `redis_idle.py` |
| Installed backend packages | 1021 MB | 299 MB | 71% smaller | `install_size.sh` |
| Starts with Redis, Neo4j and Qdrant all down | No | Yes | | `outage_startup.sh` |

## How to read them

**Retrieval** uses 100 hand-written memories about an invented person and 83 questions, each with one correct memory. Questions avoid the memory's own words. The real retrieval code runs with real Gemini embeddings; the databases are replaced by exact search in memory, and the graph is left out. "Reaches the model" means the memory is among the 8 put in the prompt. It is ranked first 19% of the time, because importance and recency also count. "Before" is the same pipeline with the old rule for cutting candidates.

This is a small test written for this project, not a public benchmark.

**Latency** compares versions on one machine with 1,000 memories and a 20 ms delay added to every database round trip. AI calls are replaced by a stub with fixed times (embedding 0.3 s, question analysis 1.0 s, entity extraction 3.0 s, first token 0.8 s), because real ones vary too much to compare. Values are medians: 30 requests per page, 15 per chat. The chat baseline is `3494426`, which has the same AI provider and features as today. The saving comes from no longer waiting for entity extraction, so it depends on how long that takes. On the live site, one reply measured 7.1 s to the first word.

**Redis** counts commands from one idle worker and one idle API over two minutes. Background jobs now run in the API, so the worker is optional.

**Installed size** was measured on Linux ARM64 with the CPU build of PyTorch 2.7.1.

## Run them

```bash
pip install -r requirements.txt
createdb memora_bench                 # needs the pgvector extension
redis-server --daemonize yes

python -m benchmarks.api_latency --db postgresql://user:pass@localhost/memora_bench
python -m benchmarks.redis_idle --db postgresql://user:pass@localhost/memora_bench
GEMINI_API_KEY=... python -m benchmarks.retrieval_quality
benchmarks/install_size.sh
POSTGRES_URL=postgresql+asyncpg://user:pass@localhost/memora_bench benchmarks/outage_startup.sh
```

`api_latency` replaces everything in the database it is given.
