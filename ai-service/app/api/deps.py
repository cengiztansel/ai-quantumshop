import re

from fastapi import Depends, Header, Request
from redis.asyncio import Redis

from app.core.redis import get_redis
from app.services.rate_limiter import check_rate_limit

_UNSAFE = re.compile(r"[^A-Za-z0-9_.@-]")


def get_identity(request: Request, x_user_id: str | None = Header(default=None)) -> str:
    """Kullanıcı kimliği: gateway'in eklediği X-User-Id, yoksa istemci IP'si."""
    if x_user_id:
        return "user:" + _UNSAFE.sub("_", x_user_id)[:64]
    host = request.client.host if request.client else "unknown"
    return "ip:" + _UNSAFE.sub("_", host)[:64]


async def rate_limited_identity(
    identity: str = Depends(get_identity),
    redis: Redis = Depends(get_redis),
) -> str:
    await check_rate_limit(redis, identity)
    return identity
