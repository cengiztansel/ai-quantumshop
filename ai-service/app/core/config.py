from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):

    NVIDIA_API_KEY: str

    NVIDIA_BASE_URL: str = "https://integrate.api.nvidia.com/v1"

    NVIDIA_MODEL: str = "nvidia/nemotron-3.5-lightning-30b-a3b"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore"
    )


settings = Settings()