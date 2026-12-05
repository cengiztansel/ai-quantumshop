from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.core.config import settings
from app.services import semantic_search
from app.services.vector_store import Hit


def product(pid, name):
    return {"id": pid, "name": name, "price": 1.0, "stock_quantity": 5, "in_stock": True}


@pytest.fixture
def deps(monkeypatch):
    monkeypatch.setattr(settings, "AI_SEMANTIC_MIN_SCORE", 0.20)
    monkeypatch.setattr(settings, "AI_SEMANTIC_RELATIVE_MARGIN", 0.06)
    d = SimpleNamespace(
        embed=AsyncMock(return_value=[[0.1, 0.2]]),
        nearest=AsyncMock(),
        fetch=AsyncMock(side_effect=lambda ids: [product(i, f"P{i}") for i in ids]),
    )
    monkeypatch.setattr(semantic_search, "embed_texts", d.embed)
    monkeypatch.setattr(semantic_search.vector_store, "nearest", d.nearest)
    monkeypatch.setattr(semantic_search.product_client, "get_products_by_ids", d.fetch)
    return d


async def test_returns_products_with_relevance_in_ranked_order(deps):
    deps.nearest.return_value = [Hit(4, 0.59), Hit(2, 0.57)]

    result = await semantic_search.find_similar("kulaklık", 5)

    assert [p["id"] for p in result["products"]] == [4, 2]
    assert result["products"][0]["relevance"] == 0.59
    assert result["returned"] == 2


async def test_query_is_embedded_as_a_query(deps):
    deps.nearest.return_value = []
    await semantic_search.find_similar("televizyon", 5)
    assert deps.embed.await_args.args == (["televizyon"], "query")
    assert deps.nearest.await_args.args[1] == 5


async def test_matches_below_the_floor_are_dropped(deps):
    deps.nearest.return_value = [Hit(1, 0.19)]

    result = await semantic_search.find_similar("buzdolabı", 5)

    assert result["products"] == [] and "hint" in result
    deps.fetch.assert_not_awaited()


async def test_secondary_matches_outside_the_margin_are_dropped(deps):
    deps.nearest.return_value = [Hit(6, 0.296), Hit(3, 0.221)]

    result = await semantic_search.find_similar("fare", 5)

    assert [p["id"] for p in result["products"]] == [6]


async def test_weaker_but_close_matches_are_kept(deps):
    deps.nearest.return_value = [Hit(24, 0.240), Hit(2, 0.225), Hit(22, 0.211)]

    result = await semantic_search.find_similar("televizyon", 5)

    assert [p["id"] for p in result["products"]] == [24, 2, 22]


async def test_inactive_or_deleted_products_are_skipped(deps):
    deps.nearest.return_value = [Hit(4, 0.59), Hit(2, 0.57)]
    deps.fetch.side_effect = None
    deps.fetch.return_value = [product(2, "P2")]  # 4 artık aktif değil

    result = await semantic_search.find_similar("kulaklık", 5)

    assert [p["id"] for p in result["products"]] == [2]


async def test_all_hits_stale_returns_no_match_hint(deps):
    deps.nearest.return_value = [Hit(4, 0.59)]
    deps.fetch.side_effect = None
    deps.fetch.return_value = []

    result = await semantic_search.find_similar("kulaklık", 5)

    assert result["products"] == [] and "hint" in result
