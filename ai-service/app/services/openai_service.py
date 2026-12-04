import logging
import time

from openai import (
    APIConnectionError,
    APIStatusError,
    APITimeoutError,
    AsyncOpenAI,
    AuthenticationError,
    BadRequestError,
    RateLimitError,
    UnprocessableEntityError,
)

from app.core.config import settings
from app.core.exceptions import (
    AIAuthenticationError,
    AIConnectionError,
    AIEmptyResponseError,
    AIRateLimitError,
    AIServiceError,
    AITimeoutError,
)
from app.core.prompts import SHOP_ASSISTANT_SYSTEM

logger = logging.getLogger(__name__)

client = AsyncOpenAI(
    base_url=settings.NVIDIA_BASE_URL,
    api_key=settings.NVIDIA_API_KEY,
    timeout=settings.NVIDIA_TIMEOUT_SECONDS,
    max_retries=settings.NVIDIA_MAX_RETRIES,  # SDK 429/5xx/bağlantı hatalarında kendisi dener
)


async def _call_model(
    messages: list[dict],
    *,
    tools: list[dict] | None = None,
    tool_choice: str = "auto",
    temperature: float | None = None,
    max_tokens: int | None = None,
):
    """Modeli çağırır, sağlayıcı hatalarını AIServiceError'a çevirir, ilk choice'u döndürür."""
    start = time.perf_counter()
    kwargs = {
        "model": settings.NVIDIA_MODEL,
        "messages": messages,
        "max_tokens": max_tokens or settings.NVIDIA_MAX_TOKENS,
        "temperature": (
            settings.NVIDIA_TEMPERATURE if temperature is None else temperature
        ),
        "top_p": settings.NVIDIA_TOP_P,
        "extra_body": {
            "chat_template_kwargs": {"enable_thinking": settings.NVIDIA_ENABLE_THINKING}
        },
    }
    if tools:
        kwargs["tools"] = tools
        kwargs["tool_choice"] = tool_choice

    try:
        response = await client.chat.completions.create(**kwargs)
    except AuthenticationError as exc:
        logger.error("NVIDIA auth failed (check API key) request_id=%s", exc.request_id)
        raise AIAuthenticationError() from exc
    except RateLimitError as exc:
        logger.warning("NVIDIA rate limit hit request_id=%s", exc.request_id)
        raise AIRateLimitError() from exc
    except APITimeoutError as exc:  # APIConnectionError'ın alt sınıfı, önce yakalanmalı
        logger.warning(
            "NVIDIA timeout after %.0f ms", (time.perf_counter() - start) * 1000
        )
        raise AITimeoutError() from exc
    except APIConnectionError as exc:
        logger.error("NVIDIA connection error: %s", type(exc.__cause__).__name__)
        raise AIConnectionError() from exc
    except APIStatusError as exc:
        logger.error(
            "NVIDIA returned HTTP %s request_id=%s", exc.status_code, exc.request_id
        )
        raise AIServiceError() from exc

    latency_ms = (time.perf_counter() - start) * 1000

    if not response.choices:
        logger.error("NVIDIA response had no choices latency_ms=%.0f", latency_ms)
        raise AIEmptyResponseError()

    choice = response.choices[0]

    if choice.finish_reason == "length":
        logger.warning("NVIDIA response truncated (max_tokens reached)")

    usage = response.usage
    logger.info(
        "NVIDIA call ok model=%s latency_ms=%.0f prompt_tokens=%s completion_tokens=%s",
        settings.NVIDIA_MODEL,
        latency_ms,
        usage.prompt_tokens if usage else None,
        usage.completion_tokens if usage else None,
    )
    return choice


async def generate_chat(
    messages: list[dict],
    *,
    temperature: float | None = None,
    max_tokens: int | None = None,
) -> str:
    choice = await _call_model(
        messages, temperature=temperature, max_tokens=max_tokens
    )
    content = (choice.message.content or "").strip()
    if not content:
        logger.error("NVIDIA empty content finish_reason=%s", choice.finish_reason)
        raise AIEmptyResponseError()
    return content


async def generate_with_tools(
    messages: list[dict], tools: list[dict], tool_choice: str = "auto"
):
    """Araç tanımlarıyla çağırır; araç çağrısı içerebilen asistan mesajını döndürür."""
    try:
        choice = await _call_model(messages, tools=tools, tool_choice=tool_choice)
    except AIServiceError as exc:
        rejected = isinstance(
            exc.__cause__, (BadRequestError, UnprocessableEntityError)
        )
        if tool_choice == "auto" or not rejected:
            raise
        logger.warning(
            "tool_choice=%r rejected by provider, retrying with 'auto'", tool_choice
        )
        choice = await _call_model(messages, tools=tools, tool_choice="auto")
    return choice.message


async def generate_response(message: str) -> str:
    """Tek turluk, araçsız basit arayüz."""
    return await generate_chat(
        [
            {"role": "system", "content": SHOP_ASSISTANT_SYSTEM},
            {"role": "user", "content": message},
        ]
    )
