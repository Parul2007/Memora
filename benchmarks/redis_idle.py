"""
Count the Redis commands Memora sends while nobody is using it.

    python -m benchmarks.redis_idle --db postgresql://user:pass@localhost/memora_bench

Uses a local Redis on 6379 and clears its command counter. Hosted Redis plans
charge per command, so an idle worker can use up a monthly limit on its own.
"""

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import redis

ROOT = Path(__file__).resolve().parent.parent
SECONDS = 120
SETTLE = 25
MONTH = 30 * 24 * 3600


def count(command, env):
    client = redis.Redis()
    process = subprocess.Popen(command, cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        time.sleep(SETTLE)
        client.config_resetstat()
        time.sleep(SECONDS)
        if process.poll() is not None:
            raise RuntimeError(f"{command} stopped early")
        stats = client.info("commandstats")
    finally:
        process.terminate()
        process.wait()
    # The counter's own CONFIG and INFO calls don't count
    calls = {k.removeprefix("cmdstat_"): v["calls"] for k, v in stats.items() if not k.startswith(("cmdstat_config", "cmdstat_info", "cmdstat_client"))}
    total = sum(calls.values())
    return {"per_minute": round(total * 60 / SECONDS, 1), "per_month": round(total * MONTH / SECONDS), "commands": calls}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", required=True)
    args = parser.parse_args()
    env = {
        **os.environ, "PYTHONPATH": str(ROOT), "CI": "true", "REDIS_URL": "redis://localhost:6379",
        "POSTGRES_URL": args.db.replace("postgresql://", "postgresql+asyncpg://"),
    }
    worker = count([sys.executable, "-m", "celery", "-A", "backend.workers.celery_app", "worker",
                    "--pool=solo", "-Q", "celery,indexing,consolidation,maintenance"], env)
    api = count([sys.executable, "-m", "uvicorn", "backend.main:app", "--port", "8096"], env)
    results = {
        "separate_worker": worker, "api": api,
        "before_per_month": worker["per_month"] + api["per_month"], "after_per_month": api["per_month"],
    }
    results["reduction_percent"] = round(100 * (1 - results["after_per_month"] / results["before_per_month"]), 1)
    out = ROOT / "benchmarks/results/redis_idle.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(results, indent=2) + "\n")
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
