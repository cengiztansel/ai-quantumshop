from fastapi import APIRouter, Depends
from redis.asyncio import Redis

from app.api.deps import rate_limited_identity
from app.core.redis import get_redis
from app.models.product import ProductDescription, ProductInfo
from app.services.description_service import describe_product

router = APIRouter()


@router.post("/describe-product", response_model=ProductDescription)
async def describe(
    info: ProductInfo,
    _identity: str = Depends(rate_limited_identity),
    redis: Redis = Depends(get_redis),
):
    return await describe_product(info, redis)
