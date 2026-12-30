import pytest

from backend.core.events.sync import graph_sync


@pytest.mark.asyncio
async def test_retry_calls_the_operation_again(monkeypatch):
    monkeypatch.setattr(graph_sync, "BASE_RETRY_DELAY", 0)
    calls = 0

    async def flaky():
        nonlocal calls
        calls += 1
        if calls < 3:
            raise ConnectionError("temporary")
        return "ok"

    assert await graph_sync._with_retry(flaky, "test", "event") == "ok"
    assert calls == 3
