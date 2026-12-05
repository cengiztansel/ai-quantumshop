import json
import logging
import time
from typing import Annotated, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    model_validator,
)

from app.core.config import settings
from app.core.exceptions import AIServiceError
from app.services import product_client, semantic_search
from app.services.product_client import ProductNotFoundError, ProductServiceError
from app.services.vector_store import VectorStoreError

logger = logging.getLogger(__name__)

SEMANTIC_TOOL_NAME = "semantic_search_products"

# Yalnızca okuma araçları. Oluşturma/güncelleme/silme asla burada olmaz.
TOOL_DEFINITIONS = [
    {
        "type": "function",
        "function": {
            "name": "search_products",
            "description": (
                "Search the QuantumShop catalog by literal keyword, price range or "
                "stock. Use for exact brand or product names, price limits, stock "
                "filters, and cheapest or most expensive questions. Only active "
                "products are returned. Without 'sort' results come in arbitrary "
                "order and may be incomplete: for 'cheapest' or 'most expensive' "
                "questions you MUST set sort and limit=1."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "keyword": {
                        "type": "string",
                        "description": (
                            "ONE short word, e.g. a brand or product type such as 'Sony', "
                            "'laptop' or 'TV'. The search is literal: it does not understand "
                            "synonyms or whole phrases."
                        ),
                    },
                    "min_price": {"type": "number"},
                    "max_price": {"type": "number"},
                    "in_stock_only": {"type": "boolean"},
                    "sort": {"type": "string", "enum": ["price_asc", "price_desc"]},
                    "limit": {"type": "integer", "minimum": 1, "maximum": 10},
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": SEMANTIC_TOOL_NAME,
            "description": (
                "Find products by meaning rather than exact words. Use for descriptive "
                "or use-case requests, categories, synonyms and other languages, e.g. "
                "'noise cancelling headphones', 'a mouse for my computer', 'something "
                "for gaming'. Returns the most relevant active products with a "
                "'relevance' score (0 to 1; about 0.5 or more is strong, 0.25 to 0.5 "
                "plausible, lower is weak). It does not filter by price or stock."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "What the customer is looking for, as a short natural phrase",
                    },
                    "limit": {"type": "integer", "minimum": 1, "maximum": 10},
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_product",
            "description": (
                "Get details, price and stock of one product by its numeric id "
                "(ids come from search results)."
            ),
            "parameters": {
                "type": "object",
                "properties": {"product_id": {"type": "integer"}},
                "required": ["product_id"],
            },
        },
    },
]


def get_tool_definitions() -> list[dict]:
    """Modele sunulan araçlar; anlamsal arama kapalıysa o araç listede olmaz."""
    if settings.AI_SEMANTIC_SEARCH_ENABLED:
        return TOOL_DEFINITIONS
    return [t for t in TOOL_DEFINITIONS if t["function"]["name"] != SEMANTIC_TOOL_NAME]


class SearchArgs(BaseModel):
    model_config = ConfigDict(extra="ignore")

    keyword: str | None = Field(default=None, max_length=100)
    min_price: float | None = Field(default=None, ge=0)
    max_price: float | None = Field(default=None, ge=0)
    in_stock_only: bool = False
    sort: Literal["price_asc", "price_desc"] | None = None
    limit: int = Field(default=5, ge=1, le=10)

    @model_validator(mode="after")
    def _check_range(self):
        if (
            self.min_price is not None
            and self.max_price is not None
            and self.min_price > self.max_price
        ):
            raise ValueError("min_price must not exceed max_price")
        return self


class SemanticArgs(BaseModel):
    model_config = ConfigDict(extra="ignore")

    query: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=200)]
    limit: int = Field(default=5, ge=1, le=10)


class GetProductArgs(BaseModel):
    model_config = ConfigDict(extra="ignore")

    product_id: int = Field(ge=1)


async def _run(name: str, args: dict) -> dict:
    if name == "search_products":
        a = SearchArgs.model_validate(args)
        return await product_client.search_products(
            keyword=a.keyword,
            min_price=a.min_price,
            max_price=a.max_price,
            in_stock_only=a.in_stock_only,
            sort=a.sort,
            limit=a.limit,
        )
    if name == SEMANTIC_TOOL_NAME and settings.AI_SEMANTIC_SEARCH_ENABLED:
        a = SemanticArgs.model_validate(args)
        return await semantic_search.find_similar(a.query, a.limit)
    if name == "get_product":
        a = GetProductArgs.model_validate(args)
        return await product_client.get_product(a.product_id)
    raise LookupError(name)


async def execute_tool(name: str, raw_arguments: str) -> str:
    """Modelin istediği aracı çalıştırır. Asla fırlatmaz: hata modele JSON olarak döner."""
    start = time.perf_counter()
    status = "ok"
    try:
        args = json.loads(raw_arguments or "{}")
        if not isinstance(args, dict):
            raise ValueError("arguments must be an object")
        result = await _run(name, args)
    except LookupError:
        status = "unknown_tool"
        result = {"error": "unknown tool"}
    except ValueError:  # JSON hatası ve Pydantic doğrulama hataları
        status = "invalid_arguments"
        result = {"error": "invalid arguments"}
    except ProductNotFoundError:
        status = "not_found"
        result = {"error": "product not found"}
    except ProductServiceError:
        status = "service_error"
        result = {
            "error": "product catalog is temporarily unavailable",
            "hint": "Do not call tools again. Tell the user the catalog is temporarily unavailable.",
        }
    except (AIServiceError, VectorStoreError):
        status = "semantic_unavailable"
        result = {
            "error": "semantic search is temporarily unavailable",
            "hint": "Use search_products with ONE short keyword instead.",
        }

    logger.info(
        "Tool %r finished status=%s duration_ms=%.0f",
        name[:50],
        status,
        (time.perf_counter() - start) * 1000,
    )
    return json.dumps(result, ensure_ascii=False)
