from fastapi import APIRouter

from app.models.product import ProductDescription, ProductInfo
from app.services.description_service import describe_product

router = APIRouter()


@router.post("/describe-product", response_model=ProductDescription)
async def describe(info: ProductInfo):
    return await describe_product(info)