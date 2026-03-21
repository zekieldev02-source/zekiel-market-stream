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

    BIRDEYE_WS_URL: str = "wss://public-api.birdeye.so/socket/solana"
    BIRDEYE_API_KEY: str = ""

    OPEN_POSITIONS_REFRESH_SECONDS: int = 10
    SUBSCRIPTION_REFRESH_SECONDS: int = 10
    MONITOR_INTERVAL_SECONDS: int = 1
    WS_RECONNECT_SECONDS: int = 5
    HTTP_TIMEOUT_SECONDS: int = 5

    @property
    def birdeye_ws_endpoint(self) -> str:
        return f"{self.BIRDEYE_WS_URL}?x-api-key={self.BIRDEYE_API_KEY}"


settings = Settings()
