from unittest.mock import AsyncMock, MagicMock

import httpx2
import pytest
from redis.exceptions import ConnectionError as RedisConnectionError

from app.api.v1 import chat as chat_module
from app.core.config import settings
from app.core.exceptions import (
    AIAuthenticationError,
    AIEmptyResponseError,
    AIRateLimitError,
    AITimeoutError,
)
from app.core.redis import get_redis
from app.main import app

URL = "/api/v1/ai/chat"


@pytest.fixture
async def api(redis):
    app.dependency_overrides[get_redis] = lambda: redis
    transport = httpx2.ASGITransport(app=app)
    async with httpx2.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c
    app.dependency_overrides.clear()


async def test_chat_success(api, monkeypatch):
    monkeypatch.setattr(chat_module, "chat_with_tools", AsyncMock(return_value="Hi!"))
    response = await api.post(URL, json={"message": "hello"})
    body = response.json()
    assert response.status_code == 200
    assert body["message"] == "hello"
    assert body["response"] == "Hi!"
    assert len(body["session_id"]) == 32


async def test_history_is_sent_on_second_turn(api, monkeypatch):
    mock = AsyncMock(side_effect=["First answer", "Second answer"])
    monkeypatch.setattr(chat_module, "chat_with_tools", mock)

    first = await api.post(URL, json={"message": "one"})
    session_id = first.json()["session_id"]
    await api.post(URL, json={"message": "two", "session_id": session_id})

    sent = mock.call_args.args[0]
    assert [m["role"] for m in sent] == ["system", "user", "assistant", "user"]
    assert sent[1]["content"] == "one"
    assert sent[2]["content"] == "First answer"
    assert sent[3]["content"] == "two"


async def test_sessions_are_private_per_user(api, monkeypatch):
    mock = AsyncMock(return_value="ok")
    monkeypatch.setattr(chat_module, "chat_with_tools", mock)

    first = await api.post(URL, json={"message": "secret"}, headers={"X-User-Id": "alice"})
    session_id = first.json()["session_id"]
    await api.post(
        URL,
        json={"message": "hi", "session_id": session_id},
        headers={"X-User-Id": "bob"},
    )

    sent = mock.call_args.args[0]
    assert [m["role"] for m in sent] == ["system", "user"]


async def test_failed_llm_call_is_not_saved(api, monkeypatch):
    mock = AsyncMock(side_effect=[AITimeoutError(), "fine"])
    monkeypatch.setattr(chat_module, "chat_with_tools", mock)
    body = {"message": "hello", "session_id": "session-12345"}

    assert (await api.post(URL, json=body)).status_code == 504
    assert (await api.post(URL, json=body)).status_code == 200

    sent = mock.call_args.args[0]
    assert [m["role"] for m in sent] == ["system", "user"]


async def test_rate_limit_returns_429_with_retry_after(api, monkeypatch):
    monkeypatch.setattr(settings, "AI_RATE_LIMIT_REQUESTS", 2)
    monkeypatch.setattr(chat_module, "chat_with_tools", AsyncMock(return_value="ok"))

    responses = [
        await api.post(URL, json={"message": "hi"}, headers={"X-User-Id": "carol"})
        for _ in range(3)
    ]

    assert [r.status_code for r in responses] == [200, 200, 429]
    assert responses[2].json()["error"] == "rate_limit_exceeded"
    assert int(responses[2].headers["retry-after"]) >= 1


async def test_rate_limit_is_per_user(api, monkeypatch):
    monkeypatch.setattr(settings, "AI_RATE_LIMIT_REQUESTS", 1)
    monkeypatch.setattr(chat_module, "chat_with_tools", AsyncMock(return_value="ok"))

    def post(user):
        return api.post(URL, json={"message": "hi"}, headers={"X-User-Id": user})

    assert (await post("alice")).status_code == 200
    assert (await post("bob")).status_code == 200
    assert (await post("alice")).status_code == 429


async def test_chat_still_works_when_redis_is_down(api, monkeypatch):
    broken = MagicMock()
    for name in ("incr", "expire", "lrange", "rpush", "ltrim", "get", "set"):
        setattr(broken, name, AsyncMock(side_effect=RedisConnectionError("down")))
    app.dependency_overrides[get_redis] = lambda: broken
    monkeypatch.setattr(chat_module, "chat_with_tools", AsyncMock(return_value="ok"))

    response = await api.post(URL, json={"message": "hello"})

    assert response.status_code == 200
    assert response.json()["response"] == "ok"


@pytest.mark.parametrize(
    "error, status, code",
    [
        (AIAuthenticationError(), 502, "ai_auth_error"),
        (AIEmptyResponseError(), 502, "ai_empty_response"),
        (AIRateLimitError(), 503, "ai_rate_limited"),
        (AITimeoutError(), 504, "ai_timeout"),
    ],
)
async def test_ai_errors_map_to_http(api, monkeypatch, error, status, code):
    monkeypatch.setattr(chat_module, "chat_with_tools", AsyncMock(side_effect=error))
    response = await api.post(URL, json={"message": "hello"})
    assert response.status_code == status
    assert response.json()["error"] == code
