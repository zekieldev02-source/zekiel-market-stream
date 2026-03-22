from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
    )

    APP_ENV: str = "development"
    LOG_LEVEL: str = "INFO"

    BACKEND_URL: str = "http://127.0.0.1:8000"
    INTERNAL_API_KEY: str = "changeme-internal-key"

    OPEN_POSITIONS_REFRESH_SECONDS: int = 10
    POLL_INTERVAL_SECONDS: int = 3
    HTTP_TIMEOUT_SECONDS: int = 5


settings = Settings()
