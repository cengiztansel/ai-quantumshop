import hashlib
import json
import logging
import re

from pydantic import ValidationError
from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.core.config import settings
from app.core.exceptions import AIInvalidResponseError
from app.core.prompts import DESCRIPTION_PROMPT_VERSION, DESCRIPTION_SYSTEM
from app.models.product import ProductDescription, ProductInfo
from app.services.openai_service import generate_chat

logger = logging.getLogger(__name__)


def _extract_json(text: str) -> dict:
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip())
    start, end = cleaned.find("{"), cleaned.rfind("}")
    if start == -1 or end <= start:
        raise ValueError("no JSON object in model output")
    return json.loads(cleaned[start : end + 1])


def _cache_key(info: ProductInfo) -> str:
    payload = (
        f"v{DESCRIPTION_PROMPT_VERSION}|{settings.NVIDIA_MODEL}|{info.model_dump_json()}"
    )
    return "ai:desc:" + hashlib.sha256(payload.encode()).hexdigest()


async def describe_product(info: ProductInfo, redis: Redis) -> ProductDescription:
    key = _cache_key(info)

    try:
        cached = await redis.get(key)
    except RedisError:
        logger.warning("Cache unavailable, calling the model")
        cached = None
    if cached:
        try:
            logger.info("Description cache hit")
            return ProductDescription.model_validate_json(cached)
        except ValidationError:
            logger.warning("Corrupt cache entry, regenerating")

    user_prompt = (
        f"Language: {info.language}\n"
        f"Tone: {info.tone}\n"
        f"Product data (JSON): "
        f"{info.model_dump_json(include={'name', 'category', 'features'})}"
    )
    raw = await generate_chat(
        [
            {"role": "system", "content": DESCRIPTION_SYSTEM},
            {"role": "user", "content": user_prompt},
        ],
        temperature=settings.AI_DESCRIPTION_TEMPERATURE,
    )
    try:
        result = ProductDescription.model_validate(_extract_json(raw))
    except (ValueError, ValidationError) as exc:
        logger.error("Model returned invalid JSON for product description")
        raise AIInvalidResponseError() from exc

    try:
        await redis.set(key, result.model_dump_json(), ex=settings.AI_CACHE_TTL_SECONDS)
    except RedisError:
        logger.warning("Could not write description cache")
    return result
