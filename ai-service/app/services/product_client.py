import asyncio
import logging

import httpx2

from app.core.config import settings

logger = logging.getLogger(__name__)

_ATTEMPTS = 2  # yalnızca ağ hatalarında; HTTP hata kodlarında yeniden denenmez

_SORT = {"price_asc": "price,asc", "price_desc": "price,desc"}

_client: httpx2.AsyncClient | None = None


class ProductServiceError(Exception):
    """product-service erişilemiyor veya beklenmeyen yanıt verdi."""


class ProductNotFoundError(Exception):
    """İstenen ürün yok."""


def _get_client() -> httpx2.AsyncClient:
    global _client
    if _client is None:
        _client = httpx2.AsyncClient(
            base_url=settings.PRODUCT_SERVICE_URL,
            timeout=settings.PRODUCT_SERVICE_TIMEOUT_SECONDS,
        )
    return _client


async def close_product_client() -> None:
    global _client
    if _client is not None:
        await _client.aclose()
        _client = None


def _to_public(product: dict) -> dict:
    """Modele yalnızca gerekli alanları verir (tarihler vb. gitmez)."""
    stock = product.get("stockQuantity") or 0
    return {
        "id": product.get("id"),
        "sku": product.get("sku"),
        "name": product.get("name"),
        "description": (product.get("description") or "")[:300],
        "price": product.get("price"),
        "currency": settings.PRODUCT_CURRENCY,
        "stock_quantity": stock,
        "in_stock": stock > 0,
    }


async def _get_json(path: str, params: dict | None = None) -> dict:
    response = None
    for attempt in range(1, _ATTEMPTS + 1):
        try:
            response = await _get_client().get(path, params=params)
            break
        except httpx2.HTTPError as exc:
            logger.error(
                "product-service request failed (attempt %d/%d): %s",
                attempt,
                _ATTEMPTS,
                type(exc).__name__,
            )
            if attempt == _ATTEMPTS:
                raise ProductServiceError() from exc
            await asyncio.sleep(0.2)

    if response.status_code == 404:
        raise ProductNotFoundError()
    if response.status_code >= 400:
        logger.error("product-service returned HTTP %s", response.status_code)
        raise ProductServiceError()
    try:
        return response.json()
    except ValueError as exc:
        logger.error("product-service returned invalid JSON")
        raise ProductServiceError() from exc


async def search_products(
    *,
    keyword: str | None = None,
    min_price: float | None = None,
    max_price: float | None = None,
    in_stock_only: bool = False,
    sort: str | None = None,
    limit: int = 5,
) -> dict:
    params: dict = {"active": "true", "page": 0, "size": limit}  # active'i model değil biz belirleriz
    if keyword:
        params["keyword"] = keyword
    if min_price is not None:
        params["minPrice"] = str(min_price)
    if max_price is not None:
        params["maxPrice"] = str(max_price)
    if in_stock_only:
        params["inStock"] = "true"
    if sort:
        params["sort"] = _SORT[sort]

    data = await _get_json("/api/v1/products", params)
    items = [_to_public(p) for p in data.get("content", [])]
    result = {
        "total_matches": data.get("totalElements", len(items)),
        "returned": len(items),
        "products": items,
    }
    if not items:
        result["hint"] = (
            "No products matched. The keyword search is literal: retry with ONE "
            "different short word (a synonym, an abbreviation such as 'TV', an "
            "English term or a brand) or without a keyword. Retry at most twice; "
            "if still nothing, tell the user the product is not available."
        )
    if items and result["returned"] < result["total_matches"] and not sort:
        result["note"] = (
            f"Showing {result['returned']} of {result['total_matches']} matches in no "
            "particular order; this is NOT the complete list. For cheapest or most "
            "expensive questions call again with sort='price_asc' or 'price_desc' "
            "and limit=1."
        )
    return result


async def _get_product_via_endpoint(product_id: int) -> dict:
    data = await _get_json(f"/api/v1/products/{product_id}")
    return _to_public(data)


async def list_active_products(page_size: int = 100) -> list[dict]:
    """Tüm aktif ürünleri sayfa sayfa çeker (indeksleme için)."""
    products: list[dict] = []
    for page in range(1000):  # sonsuz döngüye karşı üst sınır
        data = await _get_json(
            "/api/v1/products", {"active": "true", "page": page, "size": page_size}
        )
        content = data.get("content", [])
        products.extend(_to_public(p) for p in content)
        if data.get("last", True) or not content:
            break
    return products


async def _get_products_via_endpoint(ids: list[int]) -> list[dict]:
    """Verilen id'lerin güncel (fiyat/stok) verisini döndürür; bulunamayan ve pasif ürünler atlanır."""

    async def fetch_one(product_id: int) -> dict | None:
        try:
            data = await _get_json(f"/api/v1/products/{product_id}")
        except ProductNotFoundError:
            return None
        return _to_public(data) if data.get("active") is True else None

    results = await asyncio.gather(*(fetch_one(i) for i in ids))
    return [p for p in results if p is not None]


async def get_products_by_ids(ids: list[int]) -> list[dict]:
    """Verilen id'lerin güncel (fiyat/stok) verisi; bulunamayan ve pasif ürünler atlanır.

    Varsayılan olarak liste uç noktasını kullanır (by-id uç noktası şu an 500 veriyor).
    PRODUCT_LOOKUP_BY_ID_ENDPOINT=true ile by-id uç noktasına dönülür.
    """
    if settings.PRODUCT_LOOKUP_BY_ID_ENDPOINT:
        return await _get_products_via_endpoint(ids)
    wanted = set(ids)
    by_id = {p["id"]: p for p in await list_active_products() if p["id"] in wanted}
    return [by_id[i] for i in ids if i in by_id]


async def get_product(product_id: int) -> dict:
    if settings.PRODUCT_LOOKUP_BY_ID_ENDPOINT:
        return await _get_product_via_endpoint(product_id)
    found = await get_products_by_ids([product_id])
    if not found:
        raise ProductNotFoundError()
    return found[0]
