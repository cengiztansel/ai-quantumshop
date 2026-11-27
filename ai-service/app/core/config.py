from os import getenv

try:
    from pydantic_settings import BaseSettings, SettingsConfigDict  # pyright: ignore[reportMissingImports]
except ImportError:
    from pydantic import BaseSettings

    class SettingsConfigDict(dict):
        pass


class Settings(BaseSettings):

    NVIDIA_API_KEY: str = getenv("NVIDIA_API_KEY", "")
    NVIDIA_BASE_URL: str = getenv("NVIDIA_BASE_URL", "https://integrate.api.nvidia.com/v1")
    NVIDIA_MODEL: str = getenv("NVIDIA_MODEL", "nvidia/nemotron-3.5-lightning-30b-a3b")

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore"
    )


settings = Settings()
