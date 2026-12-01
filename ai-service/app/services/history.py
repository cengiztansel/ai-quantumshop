import json
import logging

from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.core.config import settings

logger = logging.getLogger(__name__)


def history_key(identity: str, session_id: str) -> str:
    return f"ai:chat:{identity}:{session_id}"


async def load_history(
    redis: Redis, identity: str, session_id: str
) -> list[dict[str, str]]:
    try:
        raw = await redis.lrange(history_key(identity, session_id), 0, -1)
    except RedisError:
        logger.warning("History unavailable, continuing without it")
        return []

    messages: list[dict[str, str]] = []
    for item in raw:
        try:
            messages.append(json.loads(item))
        except ValueError:
            logger.warning("Skipping corrupt history entry")
    return messages


async def append_turn(
    redis: Redis, identity: str, session_id: str, user_text: str, assistant_text: str
) -> None:
    key = history_key(identity, session_id)
    try:
        await redis.rpush(
            key,
            json.dumps({"role": "user", "content": user_text}),
            json.dumps({"role": "assistant", "content": assistant_text}),
        )
        await redis.ltrim(key, -settings.AI_HISTORY_MAX_MESSAGES, -1)
        await redis.expire(key, settings.AI_HISTORY_TTL_SECONDS)
    except RedisError:
        logger.warning("Could not save history")
