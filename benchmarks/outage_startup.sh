#!/bin/bash
# Does the API start while Redis, Neo4j and Qdrant are all unreachable?
# Usage: POSTGRES_URL=postgresql+asyncpg://user:pass@localhost/db benchmarks/outage_startup.sh
cd "$(dirname "$0")/.."
root=$PWD
old=$(mktemp -d)/memora
git worktree add -q --detach "$old" 342d645
trap 'git -C "$root" worktree remove --force "$old"' EXIT
unset CI  # it skips the database connections
export REDIS_URL=redis://localhost:1 NEO4J_URI=bolt://localhost:1 QDRANT_URL=http://localhost:1
for source in "$old" "$root"; do
    cd "$source"
    PYTHONPATH=$source python -m uvicorn backend.main:app --port 8095 > /dev/null 2>&1 &
    server=$!
    result="did not start"
    for _ in $(seq 30); do
        sleep 1
        if curl -sf --noproxy localhost -o /dev/null localhost:8095/health/live; then result="started"; break; fi
        kill -0 $server 2> /dev/null || break
    done
    kill $server 2> /dev/null; wait $server 2> /dev/null
    [ "$source" = "$old" ] && echo "first version: $result" || echo "current version: $result"
done
