from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.core.config import settings
from app.services import indexing

PRODUCTS = [
    {"id": 1, "name": "TV", "description": "4K"},
    {"id": 2, "name": "Mouse", "description": ""},
]


@pytest.fixture
def deps(monkeypatch):
    d = SimpleNamespace(
        products=AsyncMock(return_value=list(PRODUCTS)),
        ensure=AsyncMock(),
        existing=AsyncMock(return_value={}),
        upsert=AsyncMock(),
        delete=AsyncMock(return_value=0),
        embed=AsyncMock(side_effect=lambda texts, kind: [[0.1, 0.2] for _ in texts]),
    )
    monkeypatch.setattr(indexing.product_client, "list_active_products", d.products)
    monkeypatch.setattr(indexing.vector_store, "ensure_schema", d.ensure)
    monkeypatch.setattr(indexing.vector_store, "existing_hashes", d.existing)
    monkeypatch.setattr(indexing.vector_store, "upsert", d.upsert)
    monkeypatch.setattr(indexing.vector_store, "delete_except", d.delete)
    monkeypatch.setattr(indexing, "embed_texts", d.embed)
    return d


def test_document_text_uses_name_and_description_only():
    assert indexing.document_text({"name": "TV", "description": "4K", "price": 1}) == "TV. 4K"
    assert indexing.document_text({"name": "Mouse", "description": ""}) == "Mouse"
    assert indexing.document_text({"name": " ", "description": None}) == ""


def test_hash_changes_with_text_and_model(monkeypatch):
    first = indexing.content_hash("TV. 4K")
    assert first == indexing.content_hash("TV. 4K")
    assert first != indexing.content_hash("TV. 8K")
    monkeypatch.setattr(settings, "EMBEDDING_MODEL", "other-model")
    assert first != indexing.content_hash("TV. 4K")


async def test_new_products_are_embedded_as_passages_and_stored(deps):
    result = await indexing.sync_index()

    assert result == {"products": 2, "embedded": 2, "unchanged": 0, "removed": 0}
    assert deps.embed.await_args.args == (["TV. 4K", "Mouse"], "passage")
    stored = deps.upsert.await_args.args[0]
    assert [item[0] for item in stored] == [1, 2]
    deps.delete.assert_awaited_once_with({1, 2})


async def test_unchanged_products_are_not_embedded_again(deps):
    deps.existing.return_value = {
        1: indexing.content_hash("TV. 4K"),
        2: indexing.content_hash("Mouse"),
    }

    result = await indexing.sync_index()

    assert result["embedded"] == 0 and result["unchanged"] == 2
    deps.embed.assert_not_awaited()
    deps.upsert.assert_not_awaited()


async def test_only_changed_products_are_embedded(deps):
    deps.existing.return_value = {
        1: indexing.content_hash("TV. 8K"),  # eski açıklama
        2: indexing.content_hash("Mouse"),
    }

    result = await indexing.sync_index()

    assert result["embedded"] == 1
    assert deps.embed.await_args.args[0] == ["TV. 4K"]


async def test_embedding_is_done_in_batches(deps):
    deps.products.return_value = [
        {"id": i, "name": f"P{i}", "description": ""} for i in range(1, 6)
    ]

    await indexing.sync_index(batch_size=2)

    assert deps.embed.await_count == 3
    assert deps.upsert.await_count == 3


async def test_empty_product_list_does_not_wipe_the_index(deps):
    deps.products.return_value = []

    result = await indexing.sync_index()

    assert result["products"] == 0
    deps.delete.assert_not_awaited()
