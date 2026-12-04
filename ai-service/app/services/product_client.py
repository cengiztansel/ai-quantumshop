import logging

import httpx2

from app.core.config import settings

logger = logging.getLogger(__name__)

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
    try:
        response = await _get_client().get(path, params=params)
    except httpx2.HTTPError as exc:
        logger.error("product-service request failed: %s", type(exc).__name__)
        raise ProductServiceError() from exc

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
            "English term or a brand) or without a keyword."
        )
    return result


async def get_product(product_id: int) -> dict:
    data = await _get_json(f"/api/v1/products/{product_id}")
    return _to_public(data)
