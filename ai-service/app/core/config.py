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
    PRODUCT_LOOKUP_BY_ID_ENDPOINT: bool = False
    AI_MAX_TOOL_ROUNDS: int = 4
    AI_MAX_TOOL_CALLS_PER_ROUND: int = 3
    AI_FORCE_TOOL_FIRST_ROUND: bool = True
    EMBEDDING_MODEL: str = "nvidia/nemotron-3.5-embed-8b"
    EMBEDDING_DIMENSIONS: int = 4096
    AI_DB_HOST: str = "localhost"
    AI_DB_PORT: int = 5432
    AI_DB_NAME: str = "ai_db"
    AI_DB_USER: str = "ai"
    AI_DB_PASSWORD: str = ""
    AI_SEMANTIC_SEARCH_ENABLED: bool = True
    AI_SEMANTIC_MIN_SCORE: float = 0.20
    AI_SEMANTIC_RELATIVE_MARGIN: float = 0.06

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore"
    )


settings = Settings()