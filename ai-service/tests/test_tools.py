import json
from unittest.mock import AsyncMock

import pytest

from app.services import tools
from app.services.product_client import ProductNotFoundError, ProductServiceError

OK = {"total_matches": 1, "returned": 1, "products": [{"id": 2, "name": "TV"}]}


@pytest.fixture
def search(monkeypatch):
    mock = AsyncMock(return_value=OK)
    monkeypatch.setattr(tools.product_client, "search_products", mock)
    return mock


@pytest.fixture
def get(monkeypatch):
    mock = AsyncMock(return_value={"id": 2, "name": "TV"})
    monkeypatch.setattr(tools.product_client, "get_product", mock)
    return mock


async def test_search_passes_validated_arguments(search):
    result = json.loads(
        await tools.execute_tool("search_products", '{"keyword":"tv","limit":3}')
    )
    assert result["products"][0]["name"] == "TV"
    assert search.await_args.kwargs["keyword"] == "tv"
    assert search.await_args.kwargs["limit"] == 3


async def test_unknown_extra_arguments_are_ignored(search):
    result = json.loads(
        await tools.execute_tool("search_products", '{"keyword":"tv","drop":"x"}')
    )
    assert "error" not in result
    assert "drop" not in search.await_args.kwargs


@pytest.mark.parametrize(
    "raw",
    [
        '{"limit": 50}',
        '{"limit": 0}',
        '{"min_price": 10, "max_price": 5}',
        '{"min_price": -1}',
        '{"sort": "cheapest"}',
        "not json",
        "[]",
    ],
)
async def test_invalid_search_arguments_are_rejected(search, raw):
    result = json.loads(await tools.execute_tool("search_products", raw))
    assert result == {"error": "invalid arguments"}
    search.assert_not_awaited()


@pytest.mark.parametrize("raw", ['{"product_id": 0}', '{"product_id": "abc"}', "{}"])
async def test_invalid_get_arguments_are_rejected(get, raw):
    result = json.loads(await tools.execute_tool("get_product", raw))
    assert result == {"error": "invalid arguments"}
    get.assert_not_awaited()


@pytest.mark.parametrize(
    "name", ["delete_product", "create_product", "update_product", "../etc"]
)
async def test_write_or_unknown_tools_are_not_available(search, get, name):
    result = json.loads(await tools.execute_tool(name, '{"product_id": 1}'))
    assert result == {"error": "unknown tool"}
    search.assert_not_awaited()
    get.assert_not_awaited()


async def test_get_product_success(get):
    result = json.loads(await tools.execute_tool("get_product", '{"product_id": 2}'))
    assert result["name"] == "TV"


async def test_not_found_is_reported_to_the_model(monkeypatch):
    monkeypatch.setattr(
        tools.product_client, "get_product", AsyncMock(side_effect=ProductNotFoundError())
    )
    result = json.loads(await tools.execute_tool("get_product", '{"product_id": 99}'))
    assert result == {"error": "product not found"}


async def test_service_error_does_not_raise(monkeypatch):
    monkeypatch.setattr(
        tools.product_client, "search_products", AsyncMock(side_effect=ProductServiceError())
    )
    result = json.loads(await tools.execute_tool("search_products", "{}"))
    assert "unavailable" in result["error"]


async def test_tool_arguments_are_not_logged(search, caplog):
    await tools.execute_tool("search_products", '{"keyword":"gizli-arama"}')
    assert "gizli-arama" not in caplog.text
