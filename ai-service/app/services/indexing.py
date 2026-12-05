import hashlib
import logging

from app.core.config import settings
from app.services import product_client, vector_store
from app.services.openai_service import embed_texts

logger = logging.getLogger(__name__)


def document_text(product: dict) -> str:
    """Embedding'e giren metin. Fiyat ve stok kasten dahil değil: bunlar canlı veriden gelir."""
    name = (product.get("name") or "").strip()
    description = (product.get("description") or "").strip()
    return f"{name}. {description}" if description else name


def content_hash(text: str) -> str:
    """Model adı da hash'e girer: model değişirse tüm ürünler yeniden indekslenir."""
    return hashlib.sha256(f"{settings.EMBEDDING_MODEL}|{text}".encode()).hexdigest()


async def sync_index(batch_size: int = 16) -> dict:
    """Aktif ürünleri vektör veritabanıyla eşitler: yeni/değişenleri embed eder, eskileri siler."""
    products = await product_client.list_active_products()
    await vector_store.ensure_schema()
    existing = await vector_store.existing_hashes()

    pending = []
    for product in products:
        text = document_text(product)
        if not text:
            continue
        digest = content_hash(text)
        if existing.get(product["id"]) != digest:
            pending.append((product["id"], text, digest))

    for start in range(0, len(pending), batch_size):
        batch = pending[start : start + batch_size]
        vectors = await embed_texts([text for _, text, _ in batch], "passage")
        await vector_store.upsert(
            [(pid, digest, vec) for (pid, _, digest), vec in zip(batch, vectors)]
        )

    removed = 0
    if products:
        removed = await vector_store.delete_except({p["id"] for p in products})
    else:
        logger.warning("Product list is empty; skipping deletion of stale embeddings")

    return {
        "products": len(products),
        "embedded": len(pending),
        "unchanged": len(products) - len(pending),
        "removed": removed,
    }
