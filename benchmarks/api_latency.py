"""
Compare API response times between two versions of Memora.

    python -m benchmarks.api_latency --db postgresql://user:pass@localhost/memora_bench

Needs an empty PostgreSQL database with pgvector, a local Redis on 6379, and
the git history (it checks out the older versions into a temporary folder).
Everything in the database is replaced.
"""

import argparse
import asyncio
import json
import multiprocessing
import os
import random
import statistics
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path

import asyncpg
import httpx

from benchmarks import delay_proxy, stub_ai

ROOT = Path(__file__).resolve().parent.parent
ORIGINAL = "342d645"      # before the performance work
CHAT_BASELINE = "3494426"  # same AI provider and features as today, before the reply path was reorganised
ROUND_TRIP = 0.020         # seconds between the API and its database
MEMORIES = 1000
RUNS = 30
CHAT_RUNS = 15


async def seed(db: str, user: uuid.UUID) -> None:
    rng = random.Random(7)
    conn = await asyncpg.connect(db)
    await conn.execute("DROP SCHEMA public CASCADE; CREATE SCHEMA public;")
    await conn.execute((ROOT / "docker/init.sql").read_text())
    await conn.execute("INSERT INTO users (id, external_id, display_name) VALUES ($1, $2, 'Bench')", user, str(user))
    types = ["semantic", "episodic", "procedural", "emotional"]
    for i in range(MEMORIES):
        vector = "[" + ",".join(f"{rng.gauss(0, 1):.4f}" for _ in range(1024)) + "]"
        await conn.execute(
            """INSERT INTO memories (user_id, content, memory_type, embedding, importance_score, entities, created_at)
               VALUES ($1, $2, $3, $4::text::vector, $5, $6::text::jsonb, NOW() - $7::int * INTERVAL '1 hour')""",
            user, f"Fact number {i} about project {i % 40}", types[i % 4], vector, rng.uniform(0.4, 1),
            json.dumps([f"Project {i % 40}"]), i,
        )
    await conn.execute("ANALYZE")
    await conn.close()


def percentiles(samples):
    ordered = sorted(samples)
    return {"median_ms": round(statistics.median(ordered) * 1000),
            "p95_ms": round(ordered[max(0, round(0.95 * len(ordered)) - 1)] * 1000), "runs": len(ordered)}


def time_get(client, path):
    client.get(path)  # warm up
    samples = []
    for _ in range(RUNS):
        start = time.perf_counter()
        client.get(path).raise_for_status()
        samples.append(time.perf_counter() - start)
    return percentiles(samples)


def time_chat(client, user):
    """Time from sending a message to the first word of the reply."""
    samples = []
    for i in range(CHAT_RUNS + 1):
        start, first = time.perf_counter(), None
        with client.stream("POST", "/api/chat/stream", json={
            "user_id": user, "session_id": str(uuid.uuid4()), "stream": True,
            "content": f"What do you remember about project {i}?",
        }) as response:
            response.raise_for_status()
            for line in response.iter_lines():
                if first is None and '"text"' in line and ("This" in line):
                    first = time.perf_counter() - start
        if first is None:
            raise RuntimeError("No reply")
        if i:
            samples.append(first)
    return percentiles(samples)


def measure(ref, db_port, db, tasks):
    port = 8097
    with tempfile.TemporaryDirectory() as folder:
        if ref == "HEAD":
            source = ROOT
        else:
            source = Path(folder) / "memora"
            subprocess.run(["git", "worktree", "add", "--detach", "-q", str(source), ref], cwd=ROOT, check=True)
        env = {
            **os.environ, "PYTHONPATH": str(source), "CI": "true", "APP_ENV": "development",
            "POSTGRES_URL": db.replace("postgresql://", "postgresql+asyncpg://").replace("localhost/", f"localhost:{db_port}/"),
            "REDIS_URL": "redis://localhost:6379", "GEMINI_API_KEY": "stub", "HF_API_TOKEN": "stub",
            "NEO4J_URI": "bolt://127.0.0.1:1", "QDRANT_URL": "http://127.0.0.1:1", "NO_PROXY": "*",
        }
        log = open(Path(tempfile.gettempdir()) / f"memora-bench-{ref}.log", "w")
        server = subprocess.Popen([sys.executable, str(ROOT / "benchmarks/serve_stubbed.py"), str(port)],
                                  cwd=source, env=env, stdout=log, stderr=log)
        try:
            with httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=60, trust_env=False) as client:
                for _ in range(60):
                    try:
                        client.get("/health/live")
                        break
                    except httpx.TransportError:
                        time.sleep(1)
                return {name: run(client) for name, run in tasks.items()}
        finally:
            server.terminate()
            server.wait()
            if ref != "HEAD":
                subprocess.run(["git", "worktree", "remove", "--force", str(source)], cwd=ROOT, check=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", required=True, help="postgresql://user:pass@localhost/an_empty_database")
    parser.add_argument("--out", default=str(ROOT / "benchmarks/results/api_latency.json"))
    args = parser.parse_args()

    sys.path.insert(0, str(ROOT))
    from backend.dependencies import DEV_USER_ID

    user = str(DEV_USER_ID)
    asyncio.run(seed(args.db, uuid.UUID(user)))
    helpers = [
        multiprocessing.Process(target=stub_ai.serve, args=(8098,), daemon=True),
        multiprocessing.Process(target=delay_proxy.serve, args=(5540, 5432, ROUND_TRIP), daemon=True),
    ]
    for helper in helpers:
        helper.start()

    pages = {
        "dashboard": lambda c: time_get(c, "/api/dashboard/intelligence"),
        "memory_list": lambda c: time_get(c, "/api/memory/?limit=50"),
    }
    chat = {"chat_first_word": lambda c: time_chat(c, user)}
    before = {**measure(ORIGINAL, 5540, args.db, pages), **measure(CHAT_BASELINE, 5540, args.db, chat)}
    after = measure("HEAD", 5540, args.db, {**pages, **chat})
    for helper in helpers:
        helper.terminate()

    results = {
        "setup": {"memories": MEMORIES, "database_round_trip_ms": ROUND_TRIP * 1000,
                  "ai_seconds": {"embedding": stub_ai.EMBEDDING, "query_analysis": stub_ai.QUERY_ANALYSIS,
                                 "entity_extraction": stub_ai.ENTITY_EXTRACTION, "first_token": stub_ai.FIRST_TOKEN}},
        "results": {name: {"before": before[name], "after": after[name],
                           "median_reduction_percent": round(100 * (1 - after[name]["median_ms"] / before[name]["median_ms"]), 1)}
                    for name in after},
    }
    Path(args.out).parent.mkdir(exist_ok=True)
    Path(args.out).write_text(json.dumps(results, indent=2) + "\n")
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
