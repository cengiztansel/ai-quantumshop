class AIServiceError(Exception):
    """AI servisi hatalarının tabanı."""

    status_code: int = 502
    error_code: str = "ai_upstream_error"
    default_message: str = "AI provider returned an error."

    def __init__(
        self, message: str | None = None, headers: dict[str, str] | None = None
    ) -> None:
        self.message = message or self.default_message
        self.headers = headers
        super().__init__(self.message)


class AIAuthenticationError(AIServiceError):
    status_code = 502
    error_code = "ai_auth_error"
    default_message = "AI provider authentication failed."


class AIRateLimitError(AIServiceError):
    """Sağlayıcı (NVIDIA) tarafı sınırladı."""

    status_code = 503
    error_code = "ai_rate_limited"
    default_message = "AI provider is busy. Please retry shortly."


class AITimeoutError(AIServiceError):
    status_code = 504
    error_code = "ai_timeout"
    default_message = "AI provider did not respond in time."


class AIConnectionError(AIServiceError):
    status_code = 503
    error_code = "ai_unreachable"
    default_message = "Could not reach the AI provider."


class AIEmptyResponseError(AIServiceError):
    status_code = 502
    error_code = "ai_empty_response"
    default_message = "AI provider returned an empty response."


class AIInvalidResponseError(AIServiceError):
    status_code = 502
    error_code = "ai_invalid_response"
    default_message = "AI provider returned a malformed response."


class AIClientRateLimitError(AIServiceError):
    """Bizim kullanıcı başı limitimiz aşıldı (sağlayıcı değil)."""

    status_code = 429
    error_code = "rate_limit_exceeded"
    default_message = "Too many requests. Please slow down."

    def __init__(self, retry_after: int) -> None:
        super().__init__(headers={"Retry-After": str(retry_after)})
        self.retry_after = retry_after
