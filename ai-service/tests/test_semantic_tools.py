import json
from unittest.mock import AsyncMock

import pytest

from app.core.config import settings
from app.core.exceptions import AIServiceError, AITimeoutError
from app.services import tools
from app.services.vector_store import VectorStoreError

RESULT = {"returned": 1, "products": [{"id": 4, "name": "Sony", "relevance": 0.59}]}


@pytest.fixture
def semantic(monkeypatch):
    mock = AsyncMock(return_value=RESULT)
    monkeypatch.setattr(tools.semantic_search, "find_similar", mock)
    return mock


async def test_semantic_tool_receives_validated_arguments(semantic):
    result = json.loads(
        await tools.execute_tool(
            "semantic_search_products", '{"query": "  gürültü engelleyen kulaklık ", "limit": 3}'
        )
    )
    assert result["products"][0]["name"] == "Sony"
    semantic.assert_awaited_once_with("gürültü engelleyen kulaklık", 3)


@pytest.mark.parametrize(
    "raw",
    [
        "{}",
        '{"query": ""}',
        '{"query": "a"}',
        '{"query": "' + "x" * 201 + '"}',
        '{"query": "tv", "limit": 11}',
        '{"query": "tv", "limit": 0}',
        '{"query": 5}',
    ],
)
async def test_invalid_semantic_arguments_are_rejected(semantic, raw):
    result = json.loads(await tools.execute_tool("semantic_search_products", raw))
    assert result == {"error": "invalid arguments"}
    semantic.assert_not_awaited()


@pytest.mark.parametrize("error", [AIServiceError(), AITimeoutError(), VectorStoreError()])
async def test_semantic_failures_degrade_gracefully(monkeypatch, error):
    monkeypatch.setattr(
        tools.semantic_search, "find_similar", AsyncMock(side_effect=error)
    )
    result = json.loads(
        await tools.execute_tool("semantic_search_products", '{"query": "kulaklık"}')
    )
    assert "unavailable" in result["error"]
    assert "search_products" in result["hint"]


async def test_semantic_tool_is_hidden_and_blocked_when_disabled(monkeypatch, semantic):
    monkeypatch.setattr(settings, "AI_SEMANTIC_SEARCH_ENABLED", False)

    names = [t["function"]["name"] for t in tools.get_tool_definitions()]
    result = json.loads(
        await tools.execute_tool("semantic_search_products", '{"query": "kulaklık"}')
    )

    assert "semantic_search_products" not in names
    assert result == {"error": "unknown tool"}
    semantic.assert_not_awaited()


def test_the_model_only_ever_gets_read_only_tools(monkeypatch):
    monkeypatch.setattr(settings, "AI_SEMANTIC_SEARCH_ENABLED", True)
    names = {t["function"]["name"] for t in tools.get_tool_definitions()}
    assert names == {"search_products", "semantic_search_products", "get_product"}
