from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints

Feature = Annotated[str, StringConstraints(min_length=1, max_length=200)]


class ProductInfo(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    category: str = Field(min_length=1, max_length=80)
    features: list[Feature] = Field(min_length=1, max_length=10)
    language: Literal["tr", "en"] = "en"
    tone: Literal["neutral", "friendly", "premium"] = "neutral"


class ProductDescription(BaseModel):
    title: str
    short_description: str
    long_description: str
    tags: list[str]
