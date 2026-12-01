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

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore"
    )


settings = Settings()