import asyncio
import logging
from contextlib import asynccontextmanager
from typing import NamedTuple

import asyncpg

from app.core.config import settings

logger = logging.getLogger(__name__)

_pool: asyncpg.Pool | None = None
_pool_lock = asyncio.Lock()


class VectorStoreError(Exception):
    """Vektör veritabanına erişilemedi veya sorgu başarısız oldu."""


class Hit(NamedTuple):
    product_id: int
    score: float  # kosinüs benzerliği: 1 = aynı yön


def to_vector_literal(vector: list[float]) -> str:
    return "[" + ",".join(repr(float(x)) for x in vector) + "]"


async def _get_pool() -> asyncpg.Pool:
    global _pool
    if _pool is not None:
        return _pool
    async with _pool_lock:
        if _pool is None:
            try:
                _pool = await asyncpg.create_pool(
                    host=settings.AI_DB_HOST,
                    port=settings.AI_DB_PORT,
                    user=settings.AI_DB_USER,
                    password=settings.AI_DB_PASSWORD,
                    database=settings.AI_DB_NAME,
                    min_size=1,
                    max_size=4,
                    timeout=3,
                    command_timeout=10,
                )
            except (asyncpg.PostgresError, OSError, asyncio.TimeoutError) as exc:
                logger.error("vector store connect failed: %s", type(exc).__name__)
                raise VectorStoreError() from exc
    return _pool


@asynccontextmanager
async def _connection():
    pool = await _get_pool()
    try:
        async with pool.acquire() as conn:
            yield conn
    except (asyncpg.PostgresError, OSError, asyncio.TimeoutError) as exc:
        logger.error("vector store error: %s", type(exc).__name__)
        raise VectorStoreError() from exc


async def close_vector_store() -> None:
    global _pool
    if _pool is not None:
        await _pool.close()
        _pool = None


async def ensure_schema() -> None:
    async with _connection() as conn:
        await conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
        # 4096 boyutta indeks kurulamaz (pgvector sınırı): tam tarama yapılır.
        await conn.execute(
            f"""
            CREATE TABLE IF NOT EXISTS product_embeddings (
                product_id   BIGINT PRIMARY KEY,
                content_hash TEXT NOT NULL,
                model        TEXT NOT NULL,
                embedding    vector({int(settings.EMBEDDING_DIMENSIONS)}) NOT NULL,
                updated_at   TIMESTAMPTZ NOT NULL DEFAULT now()
            )
            """
        )


async def existing_hashes() -> dict[int, str]:
    async with _connection() as conn:
        rows = await conn.fetch(
            "SELECT product_id, content_hash FROM product_embeddings WHERE model = $1",
            settings.EMBEDDING_MODEL,
        )
    return {row["product_id"]: row["content_hash"] for row in rows}


async def upsert(items: list[tuple[int, str, list[float]]]) -> None:
    """items: (product_id, content_hash, embedding)"""
    if not items:
        return
    rows = [
        (pid, content_hash, settings.EMBEDDING_MODEL, to_vector_literal(vector))
        for pid, content_hash, vector in items
    ]
    async with _connection() as conn:
        await conn.executemany(
            """
            INSERT INTO product_embeddings (product_id, content_hash, model, embedding)
            VALUES ($1, $2, $3, $4::text::vector)
            ON CONFLICT (product_id) DO UPDATE SET
                content_hash = EXCLUDED.content_hash,
                model = EXCLUDED.model,
                embedding = EXCLUDED.embedding,
                updated_at = now()
            """,
            rows,
        )


async def delete_except(keep_ids: set[int]) -> int:
    async with _connection() as conn:
        result = await conn.execute(
            "DELETE FROM product_embeddings WHERE NOT (product_id = ANY($1::bigint[]))",
            sorted(keep_ids),
        )
    return int(result.split()[-1])


async def nearest(vector: list[float], limit: int) -> list[Hit]:
    async with _connection() as conn:
        rows = await conn.fetch(
            """
            SELECT product_id, 1 - (embedding <=> $1::text::vector) AS score
            FROM product_embeddings
            WHERE model = $3
            ORDER BY embedding <=> $1::text::vector
            LIMIT $2
            """,
            to_vector_literal(vector),
            limit,
            settings.EMBEDDING_MODEL,
        )
    return [Hit(row["product_id"], float(row["score"])) for row in rows]
