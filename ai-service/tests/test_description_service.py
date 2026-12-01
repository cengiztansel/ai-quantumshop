from unittest.mock import AsyncMock

import pytest

from app.core.exceptions import AIInvalidResponseError
from app.models.product import ProductInfo
from app.services import description_service

VALID = '{"title":"T","short_description":"S","long_description":"L","tags":["a","b","c"]}'


@pytest.fixture
def info():
    return ProductInfo(name="Trail Runner", category="shoes", features=["waterproof"])


@pytest.mark.parametrize(
    "raw", [VALID, f"```json\n{VALID}\n```", f"Here you go: {VALID}"]
)
async def test_parses_valid_output(monkeypatch, redis, info, raw):
    monkeypatch.setattr(
        description_service, "generate_chat", AsyncMock(return_value=raw)
    )
    result = await description_service.describe_product(info, redis)
    assert result.title == "T"
    assert result.tags == ["a", "b", "c"]


@pytest.mark.parametrize("raw", ["not json", '{"title":"T"}', "[]"])
async def test_invalid_output_raises_and_is_not_cached(monkeypatch, redis, info, raw):
    monkeypatch.setattr(
        description_service, "generate_chat", AsyncMock(return_value=raw)
    )
    with pytest.raises(AIInvalidResponseError):
        await description_service.describe_product(info, redis)
    assert await redis.keys("ai:desc:*") == []


async def test_second_call_is_served_from_cache(monkeypatch, redis, info):
    mock = AsyncMock(return_value=VALID)
    monkeypatch.setattr(description_service, "generate_chat", mock)

    first = await description_service.describe_product(info, redis)
    second = await description_service.describe_product(info, redis)

    assert first == second
    assert mock.await_count == 1


async def test_different_input_is_not_a_cache_hit(monkeypatch, redis, info):
    mock = AsyncMock(return_value=VALID)
    monkeypatch.setattr(description_service, "generate_chat", mock)

    await description_service.describe_product(info, redis)
    await description_service.describe_product(
        info.model_copy(update={"tone": "premium"}), redis
    )

    assert mock.await_count == 2
