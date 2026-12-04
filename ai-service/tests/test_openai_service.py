from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import httpx2
import pytest
from openai import (
    APIConnectionError,
    APIStatusError,
    APITimeoutError,
    AuthenticationError,
    RateLimitError,
)

from app.core.exceptions import (
    AIAuthenticationError,
    AIConnectionError,
    AIEmptyResponseError,
    AIRateLimitError,
    AIServiceError,
    AITimeoutError,
)
from app.services import openai_service
from app.services.openai_service import generate_response

REQUEST = httpx2.Request(
    "POST", "https://integrate.api.nvidia.com/v1/chat/completions"
)


def make_completion(content="Hello", finish_reason="stop", with_choices=True):
    choice = SimpleNamespace(
        message=SimpleNamespace(content=content), finish_reason=finish_reason
    )
    usage = SimpleNamespace(prompt_tokens=5, completion_tokens=7)
    return SimpleNamespace(choices=[choice] if with_choices else [], usage=usage)


def status_error(cls, status_code):
    response = httpx2.Response(status_code, request=REQUEST)
    return cls("provider error", response=response, body=None)


@pytest.fixture
def create_mock(monkeypatch):
    """Gerçek NVIDIA çağrısı yapmadan client.chat.completions.create'i taklit eder."""
    create = AsyncMock()
    fake_client = MagicMock()
    fake_client.chat.completions.create = create
    monkeypatch.setattr(openai_service, "client", fake_client)
    return create


async def test_returns_stripped_content(create_mock):
    create_mock.return_value = make_completion("  Merhaba  ")
    assert await generate_response("hi") == "Merhaba"


async def test_sends_configured_parameters(create_mock):
    create_mock.return_value = make_completion()
    await generate_response("hi")

    kwargs = create_mock.call_args.kwargs
    assert kwargs["messages"][0]["role"] == "system"
    assert kwargs["messages"][-1] == {"role": "user", "content": "hi"}

    assert kwargs["extra_body"] == {
        "chat_template_kwargs": {
            "enable_thinking": openai_service.settings.NVIDIA_ENABLE_THINKING
        }
    }


@pytest.mark.parametrize("content", ["", "   ", None])
async def test_empty_content_raises(create_mock, content):
    create_mock.return_value = make_completion(content)
    with pytest.raises(AIEmptyResponseError):
        await generate_response("hi")


async def test_no_choices_raises(create_mock):
    create_mock.return_value = make_completion(with_choices=False)
    with pytest.raises(AIEmptyResponseError):
        await generate_response("hi")


async def test_truncated_response_is_still_returned(create_mock, caplog):
    create_mock.return_value = make_completion("partial", finish_reason="length")
    assert await generate_response("hi") == "partial"
    assert "truncated" in caplog.text


@pytest.mark.parametrize(
    "provider_error, expected",
    [
        (status_error(AuthenticationError, 401), AIAuthenticationError),
        (status_error(RateLimitError, 429), AIRateLimitError),
        (APITimeoutError(request=REQUEST), AITimeoutError),
        (APIConnectionError(request=REQUEST), AIConnectionError),
        (status_error(APIStatusError, 500), AIServiceError),
    ],
)
async def test_provider_errors_are_mapped(create_mock, provider_error, expected):
    create_mock.side_effect = provider_error
    with pytest.raises(AIServiceError) as exc_info:
        await generate_response("hi")
    assert type(exc_info.value) is expected  # alt sınıf tam eşleşmeli


async def test_prompt_is_never_logged(create_mock, caplog):
    create_mock.return_value = make_completion("ok")
    await generate_response("my secret prompt")
    assert "my secret prompt" not in caplog.text

async def test_required_tool_choice_falls_back_to_auto(create_mock):
    from openai import BadRequestError

    from app.services.openai_service import generate_with_tools

    create_mock.side_effect = [
        status_error(BadRequestError, 400),
        make_completion("ok"),
    ]

    message = await generate_with_tools([], [{"type": "function"}], tool_choice="required")

    assert message.content == "ok"
    choices = [c.kwargs["tool_choice"] for c in create_mock.call_args_list]
    assert choices == ["required", "auto"]


async def test_auth_errors_are_not_retried_with_auto(create_mock):
    from app.services.openai_service import generate_with_tools

    create_mock.side_effect = status_error(AuthenticationError, 401)

    with pytest.raises(AIAuthenticationError):
        await generate_with_tools([], [{"type": "function"}], tool_choice="required")

    assert create_mock.await_count == 1
