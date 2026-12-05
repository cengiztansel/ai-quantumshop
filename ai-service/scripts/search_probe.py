"""Anlamsal aramayı doğrudan dener (araç henüz yok): sorgu -> en yakın 3 ürün.

Kullanım:
    PYTHONPATH=. python scripts/search_probe.py ["sorgu 1" "sorgu 2" ...]
"""
import asyncio
import sys

from app.services import product_client, vector_store
from app.services.openai_service import embed_texts

DEFAULT_QUERIES = [
    "televizyon",
    "gürültü engelleyen kulaklık",
    "bilgisayar faresi",
    "oyun konsolu",
    "dizüstü bilgisayar",
    "buzdolabı",
]


async def main(queries: list[str]) -> None:
    try:
        names = {p["id"]: p["name"] for p in await product_client.list_active_products()}
        for query in queries:
            [vector] = await embed_texts([query], "query")
            print(f"\n{query}")
            for hit in await vector_store.nearest(vector, 3):
                print(f"   {hit.score:.3f}  {names.get(hit.product_id, hit.product_id)}")
    finally:
        await vector_store.close_vector_store()
        await product_client.close_product_client()


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1:] or DEFAULT_QUERIES))
