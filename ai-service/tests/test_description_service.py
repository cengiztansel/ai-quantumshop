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
async def test_parses_valid_output(monkeypatch, info, raw):
    monkeypatch.setattr(
        description_service, "generate_chat", AsyncMock(return_value=raw)
    )
    result = await description_service.describe_product(info)
    assert result.title == "T"
    assert result.tags == ["a", "b", "c"]


@pytest.mark.parametrize("raw", ["not json", '{"title":"T"}', "[]"])
async def test_invalid_output_raises(monkeypatch, info, raw):
    monkeypatch.setattr(
        description_service, "generate_chat", AsyncMock(return_value=raw)
    )
    with pytest.raises(AIInvalidResponseError):
        await description_service.describe_product(info)
