import httpx2
import pytest

from app.core.config import settings
from app.services import product_client
from app.services.product_client import ProductNotFoundError, ProductServiceError

PAGE = {
    "content": [
        {
            "id": 4,
            "sku": "AUD-SON-001",
            "name": "Sony Kulaklık",
            "description": "x" * 500,
            "price": 11999.00,
            "stockQuantity": 35,
            "active": True,
            "createdAt": "2026-10-07T22:43:11",
            "updatedAt": "2026-10-07T22:43:11",
        }
    ],
    "totalElements": 1,
}


@pytest.fixture
def install(monkeypatch):
    def _install(handler):
        client = httpx2.AsyncClient(
            transport=httpx2.MockTransport(handler),
            base_url="http://product-service:8081",
        )
        monkeypatch.setattr(product_client, "_client", client)

    return _install


async def test_search_sends_filters_and_forces_active(install):
    seen = {}

    def handler(request):
        seen["params"] = dict(request.url.params)
        return httpx2.Response(200, json=PAGE)

    install(handler)
    await product_client.search_products(
        keyword="kulaklık", min_price=100, max_price=15000,
        in_stock_only=True, sort="price_asc", limit=3,
    )

    p = seen["params"]
    assert p["active"] == "true"
    assert p["keyword"] == "kulaklık"
    assert p["minPrice"] == "100" and p["maxPrice"] == "15000"
    assert p["inStock"] == "true"
    assert p["sort"] == "price,asc"
    assert p["size"] == "3"


async def test_optional_filters_are_omitted(install):
    seen = {}

    def handler(request):
        seen["params"] = dict(request.url.params)
        return httpx2.Response(200, json=PAGE)

    install(handler)
    await product_client.search_products()

    assert set(seen["params"]) == {"active", "page", "size"}


async def test_result_exposes_only_public_fields(install):
    install(lambda request: httpx2.Response(200, json=PAGE))
    result = await product_client.search_products()
    product = result["products"][0]

    assert result["total_matches"] == 1
    assert product["in_stock"] is True
    assert len(product["description"]) == 300
    assert "createdAt" not in product and "active" not in product


async def test_get_product_not_found(install, monkeypatch):
    monkeypatch.setattr(settings, "PRODUCT_LOOKUP_BY_ID_ENDPOINT", True)
    install(lambda request: httpx2.Response(404, json={"message": "nope"}))
    with pytest.raises(ProductNotFoundError):
        await product_client.get_product(1)


@pytest.mark.parametrize("status", [400, 500, 503])
async def test_error_statuses_become_service_error(install, status):
    install(lambda request: httpx2.Response(status))
    with pytest.raises(ProductServiceError):
        await product_client.search_products()


async def test_network_error_becomes_service_error(install):
    def handler(request):
        raise httpx2.ConnectError("refused")

    install(handler)
    with pytest.raises(ProductServiceError):
        await product_client.search_products()


async def test_invalid_json_becomes_service_error(install):
    install(lambda request: httpx2.Response(200, content=b"<html>"))
    with pytest.raises(ProductServiceError):
        await product_client.search_products()


async def test_empty_result_carries_a_retry_hint(install):
    install(
        lambda request: httpx2.Response(200, json={"content": [], "totalElements": 0})
    )
    result = await product_client.search_products(keyword="televizyon")
    assert result["products"] == []
    assert "retry" in result["hint"].lower()


async def test_non_empty_result_has_no_hint(install):
    install(lambda request: httpx2.Response(200, json=PAGE))
    assert "hint" not in await product_client.search_products()


async def test_transient_failure_is_retried_once(install):
    calls = {"n": 0}

    def handler(request):
        calls["n"] += 1
        if calls["n"] == 1:
            raise httpx2.ConnectError("refused")
        return httpx2.Response(200, json=PAGE)

    install(handler)
    result = await product_client.search_products()

    assert calls["n"] == 2
    assert result["returned"] == 1


async def test_persistent_failure_gives_up_after_two_attempts(install):
    calls = {"n": 0}

    def handler(request):
        calls["n"] += 1
        raise httpx2.ConnectError("refused")

    install(handler)
    with pytest.raises(ProductServiceError):
        await product_client.search_products()

    assert calls["n"] == 2


async def test_http_error_statuses_are_not_retried(install):
    calls = {"n": 0}

    def handler(request):
        calls["n"] += 1
        return httpx2.Response(500)

    install(handler)
    with pytest.raises(ProductServiceError):
        await product_client.search_products()

    assert calls["n"] == 1


async def test_partial_unsorted_result_is_flagged_as_incomplete(install):
    page = {"content": PAGE["content"], "totalElements": 14}
    install(lambda request: httpx2.Response(200, json=page))

    result = await product_client.search_products()

    assert "NOT the complete list" in result["note"]
    assert "sort=" in result["note"]


async def test_sorted_or_complete_results_have_no_incomplete_note(install):
    partial = {"content": PAGE["content"], "totalElements": 14}
    install(lambda request: httpx2.Response(200, json=partial))
    assert "note" not in await product_client.search_products(sort="price_asc")

    install(lambda request: httpx2.Response(200, json=PAGE))
    assert "note" not in await product_client.search_products()


async def test_list_active_products_follows_pages(install):
    def handler(request):
        page = int(request.url.params["page"])
        item = {**PAGE["content"][0], "id": page + 1}
        return httpx2.Response(200, json={"content": [item], "last": page == 1})

    install(handler)
    products = await product_client.list_active_products(page_size=1)

    assert [p["id"] for p in products] == [1, 2]


async def test_list_active_products_asks_only_for_active_ones(install):
    seen = {}

    def handler(request):
        seen["params"] = dict(request.url.params)
        return httpx2.Response(200, json={"content": [], "last": True})

    install(handler)
    assert await product_client.list_active_products() == []
    assert seen["params"]["active"] == "true"


async def test_get_products_by_ids_skips_missing_and_inactive(install, monkeypatch):
    monkeypatch.setattr(settings, "PRODUCT_LOOKUP_BY_ID_ENDPOINT", True)
    def handler(request):
        product_id = int(request.url.path.rsplit("/", 1)[1])
        if product_id == 1:
            return httpx2.Response(404)
        item = {**PAGE["content"][0], "id": product_id, "active": product_id != 3}
        return httpx2.Response(200, json=item)

    install(handler)
    products = await product_client.get_products_by_ids([1, 2, 3, 4])

    assert [p["id"] for p in products] == [2, 4]


async def test_get_products_by_ids_propagates_service_errors(install):
    install(lambda request: httpx2.Response(500))
    with pytest.raises(ProductServiceError):
        await product_client.get_products_by_ids([1])


LIST_PAGE = {
    "content": [
        {**PAGE["content"][0], "id": 4},
        {**PAGE["content"][0], "id": 6},
    ],
    "last": True,
}


async def test_lookup_by_ids_uses_the_list_endpoint_by_default(install):
    seen = []

    def handler(request):
        seen.append((request.url.path, dict(request.url.params)))
        return httpx2.Response(200, json=LIST_PAGE)

    install(handler)
    products = await product_client.get_products_by_ids([6, 99, 4])

    assert [p["id"] for p in products] == [6, 4]  # girdi sırası, bilinmeyen atlanır
    assert all(path == "/api/v1/products" for path, _ in seen)
    assert seen[0][1]["active"] == "true"


async def test_get_product_found_via_list(install):
    install(lambda request: httpx2.Response(200, json=LIST_PAGE))
    product = await product_client.get_product(4)
    assert product["id"] == 4 and product["in_stock"] is True


async def test_get_product_missing_via_list_is_not_found(install):
    install(lambda request: httpx2.Response(200, json=LIST_PAGE))
    with pytest.raises(ProductNotFoundError):
        await product_client.get_product(99)
