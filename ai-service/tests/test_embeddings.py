from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import httpx2
import pytest
from openai import APITimeoutError

from app.core.config import settings
from app.core.exceptions import AIInvalidResponseError, AITimeoutError
from app.services import openai_service

REQUEST = httpx2.Request("POST", "https://integrate.api.nvidia.com/v1/embeddings")


@pytest.fixture(autouse=True)
def three_dimensions(monkeypatch):
    monkeypatch.setattr(settings, "EMBEDDING_DIMENSIONS", 3)


@pytest.fixture
def embed_mock(monkeypatch):
    create = AsyncMock()
    fake_client = MagicMock()
    fake_client.embeddings.create = create
    monkeypatch.setattr(openai_service, "client", fake_client)
    return create


def response(vectors, indices=None):
    indices = list(range(len(vectors))) if indices is None else indices
    return SimpleNamespace(
        data=[SimpleNamespace(index=i, embedding=v) for i, v in zip(indices, vectors)]
    )


async def test_vectors_are_returned_in_input_order(embed_mock):
    embed_mock.return_value = response([[2, 2, 2], [1, 1, 1]], indices=[1, 0])
    vectors = await openai_service.embed_texts(["a", "b"], "passage")
    assert vectors == [[1, 1, 1], [2, 2, 2]]


async def test_request_uses_configured_model_and_input_type(embed_mock):
    embed_mock.return_value = response([[1, 2, 3]])
    await openai_service.embed_texts(["merhaba"], "query")

    kwargs = embed_mock.call_args.kwargs
    assert kwargs["model"] == settings.EMBEDDING_MODEL
    assert kwargs["input"] == ["merhaba"]
    assert kwargs["extra_body"]["input_type"] == "query"


async def test_wrong_dimension_is_rejected(embed_mock):
    embed_mock.return_value = response([[1, 2]])
    with pytest.raises(AIInvalidResponseError):
        await openai_service.embed_texts(["a"], "passage")


async def test_missing_vectors_are_rejected(embed_mock):
    embed_mock.return_value = response([[1, 2, 3]])
    with pytest.raises(AIInvalidResponseError):
        await openai_service.embed_texts(["a", "b"], "passage")


async def test_provider_errors_are_mapped(embed_mock):
    embed_mock.side_effect = APITimeoutError(request=REQUEST)
    with pytest.raises(AITimeoutError):
        await openai_service.embed_texts(["a"], "passage")
