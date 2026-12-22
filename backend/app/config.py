from functools import lru_cache
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Krikbuzz Live API"
    environment: str = "development"

    # Database
    mongodb_uri: str = ""
    mongodb_db_name: str = "krikbuzz_live"
    allow_memory_fallback: bool = True

    # Security / JWT
    jwt_secret: str = "dev-insecure-change-me-in-production-krikbuzz-secret-key"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 60 * 24  # 24 hours

    # Admin seed (never created via public signup)
    admin_email: str = "admin@krikbuzz.live"
    admin_password: str = "Admin@12345"
    admin_name: str = "Krikbuzz Admin"

    # CORS
    frontend_url: str = "http://localhost:5173"
    extra_cors_origins: str = "http://localhost:3000,http://127.0.0.1:5173,http://127.0.0.1:3000"

    # Simulator
    simulator_enabled: bool = True
    simulator_interval_seconds: float = 2.5
    demo_match_id: str = "demo"
    demo_max_overs: int = 5  # 5 overs per innings so overs & innings cycle smoothly

    # AI (Google Gemini)
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.0-flash"
    gemini_timeout_seconds: float = 8.0
    gemini_max_rpm: int = 10
    gemini_cooldown_seconds: float = 60.0
    gemini_auto_commentary_enabled: bool = True
    gemini_commentary_min_interval_seconds: float = 20.0

    # Optional Redis Pub/Sub for multi-instance WebSocket scaling
    redis_url: str = ""

    # Chat rate limit
    chat_rate_limit_count: int = 5
    chat_rate_limit_window_seconds: int = 10

    @property
    def cors_origins(self) -> List[str]:
        origins = []
        for raw in [self.frontend_url, *self.extra_cors_origins.split(",")]:
            cleaned = raw.strip().rstrip("/")
            if cleaned and cleaned not in origins:
                origins.append(cleaned)
        return origins


@lru_cache
def get_settings() -> Settings:
    return Settings()
