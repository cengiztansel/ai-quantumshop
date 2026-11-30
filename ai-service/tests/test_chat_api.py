from unittest.mock import AsyncMock

import httpx2
import pytest

from app.api.v1 import chat as chat_module
from app.core.exceptions import (
    AIAuthenticationError,
    AIEmptyResponseError,
    AIRateLimitError,
    AITimeoutError,
)
from app.main import app

URL = "/api/v1/ai/chat"


@pytest.fixture
async def api():
    transport = httpx2.ASGITransport(app=app)
    async with httpx2.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


async def test_chat_success(api, monkeypatch):
    monkeypatch.setattr(chat_module, "generate_response", AsyncMock(return_value="Hi!"))
    response = await api.post(URL, json={"message": "hello"})
    assert response.status_code == 200
    assert response.json() == {"message": "hello", "response": "Hi!"}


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
    monkeypatch.setattr(chat_module, "generate_response", AsyncMock(side_effect=error))
    response = await api.post(URL, json={"message": "hello"})
    assert response.status_code == status
    assert response.json()["error"] == code
