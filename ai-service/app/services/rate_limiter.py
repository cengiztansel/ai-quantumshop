import logging
import time

from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.core.config import settings
from app.core.exceptions import AIClientRateLimitError

logger = logging.getLogger(__name__)


async def check_rate_limit(redis: Redis, identity: str) -> None:
    """Sabit pencere sayacı. Redis erişilemezse fail-open (istek geçer)."""
    window = settings.AI_RATE_LIMIT_WINDOW_SECONDS
    now = time.time()
    key = f"ai:rl:{identity}:{int(now // window)}"
    try:
        count = await redis.incr(key)
        if count == 1:
            await redis.expire(key, window)
    except RedisError:
        logger.warning("Rate limiter unavailable, failing open")
        return

    if count > settings.AI_RATE_LIMIT_REQUESTS:
        retry_after = max(1, window - int(now % window))
        logger.info("Rate limit exceeded identity=%s", identity)
        raise AIClientRateLimitError(retry_after)
