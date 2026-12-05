"""Ürünleri vektör veritabanıyla eşitler.

Kullanım (ai-service klasöründen; product-service ve ai-db port-forward açıkken):
    PYTHONPATH=. python scripts/index_products.py
"""
import asyncio
import logging

from app.services import indexing, vector_store
from app.services.product_client import close_product_client


async def main() -> None:
    try:
        print(await indexing.sync_index())
    finally:
        await vector_store.close_vector_store()
        await close_product_client()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s - %(message)s")
    asyncio.run(main())
