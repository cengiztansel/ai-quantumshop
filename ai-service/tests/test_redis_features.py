from unittest.mock import AsyncMock, MagicMock

import pytest
from redis.exceptions import ConnectionError as RedisConnectionError

from app.core.config import settings
from app.core.exceptions import AIClientRateLimitError
from app.services import history
from app.services.rate_limiter import check_rate_limit

SID = "session-12345"


async def test_rate_limit_blocks_after_limit(redis, monkeypatch):
    monkeypatch.setattr(settings, "AI_RATE_LIMIT_REQUESTS", 2)
    await check_rate_limit(redis, "user:a")
    await check_rate_limit(redis, "user:a")
    with pytest.raises(AIClientRateLimitError) as exc_info:
        await check_rate_limit(redis, "user:a")
    assert int(exc_info.value.headers["Retry-After"]) >= 1
    await check_rate_limit(redis, "user:b")  # başka kullanıcı etkilenmez


async def test_rate_limit_fails_open_when_redis_is_down():
    broken = MagicMock()
    broken.incr = AsyncMock(side_effect=RedisConnectionError("down"))
    await check_rate_limit(broken, "user:a")  # hata fırlatmamalı


async def test_history_roundtrip_and_ttl(redis):
    await history.append_turn(redis, "user:a", SID, "q1", "a1")
    await history.append_turn(redis, "user:a", SID, "q2", "a2")

    messages = await history.load_history(redis, "user:a", SID)

    assert [m["content"] for m in messages] == ["q1", "a1", "q2", "a2"]
    assert await redis.ttl(history.history_key("user:a", SID)) > 0


async def test_history_is_trimmed_to_max(redis, monkeypatch):
    monkeypatch.setattr(settings, "AI_HISTORY_MAX_MESSAGES", 4)
    for i in range(5):
        await history.append_turn(redis, "user:a", SID, f"q{i}", f"a{i}")

    messages = await history.load_history(redis, "user:a", SID)

    assert [m["content"] for m in messages] == ["q3", "a3", "q4", "a4"]


async def test_history_is_private_per_user(redis):
    await history.append_turn(redis, "user:a", SID, "secret", "reply")
    assert await history.load_history(redis, "user:b", SID) == []
