from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):

    NVIDIA_API_KEY: str

    NVIDIA_BASE_URL: str = "https://integrate.api.nvidia.com/v1"

    NVIDIA_MODEL: str = "nvidia/nemotron-3.5-lightning-30b-a3b"

    NVIDIA_MAX_TOKENS: int = 1024
    NVIDIA_TEMPERATURE: float = 1.0
    NVIDIA_TOP_P: float = 0.95
    NVIDIA_TIMEOUT_SECONDS: float = 30.0
    NVIDIA_MAX_RETRIES: int = 2
    NVIDIA_ENABLE_THINKING: bool = False

    AI_DESCRIPTION_TEMPERATURE: float = 0.7
    REDIS_URL: str = "redis://localhost:6379/1"
    AI_RATE_LIMIT_REQUESTS: int = 20
    AI_RATE_LIMIT_WINDOW_SECONDS: int = 60
    AI_HISTORY_MAX_MESSAGES: int = 10
    AI_HISTORY_TTL_SECONDS: int = 3600
    AI_CACHE_TTL_SECONDS: int = 86400
    PRODUCT_SERVICE_URL: str = "http://localhost:8081"
    PRODUCT_SERVICE_TIMEOUT_SECONDS: float = 10.0
    PRODUCT_CURRENCY: str = "TRY"
    AI_MAX_TOOL_ROUNDS: int = 4
    AI_MAX_TOOL_CALLS_PER_ROUND: int = 3
    AI_FORCE_TOOL_FIRST_ROUND: bool = True

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore"
    )


settings = Settings()