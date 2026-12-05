import logging

from app.core.config import settings
from app.services import product_client, vector_store
from app.services.openai_service import embed_texts

logger = logging.getLogger(__name__)

NO_MATCH_HINT = (
    "No sufficiently similar products were found. If nothing in the catalog fits "
    "the request, tell the user the shop does not appear to carry it."
)


async def find_similar(query: str, limit: int = 5) -> dict:
    """Anlamca yakın ürünleri bulur; fiyat/stok canlı veriden, yalnızca aktif ürünler."""
    [vector] = await embed_texts([query], "query")
    hits = await vector_store.nearest(vector, limit)  # en yakından uzağa sıralı

    hits = [h for h in hits if h.score >= settings.AI_SEMANTIC_MIN_SCORE]
    if hits:
        cutoff = hits[0].score - settings.AI_SEMANTIC_RELATIVE_MARGIN
        hits = [h for h in hits if h.score >= cutoff]

    products = (
        await product_client.get_products_by_ids([h.product_id for h in hits])
        if hits
        else []
    )
    by_id = {p["id"]: p for p in products}
    items = [
        {**by_id[h.product_id], "relevance": round(h.score, 3)}
        for h in hits
        if h.product_id in by_id
    ]

    logger.info("Semantic search returned %d product(s)", len(items))
    if not items:
        return {"returned": 0, "products": [], "hint": NO_MATCH_HINT}
    return {"returned": len(items), "products": items}
