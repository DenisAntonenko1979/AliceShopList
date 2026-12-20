from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    tz: str = "Asia/Almaty"
    currency: str = "₸"
    log_level: str = "INFO"
    port: int = 8126
    db_path: Path = Path("/data/shopping.db")

    # MQTT (Home Assistant)
    mqtt_host: str = ""
    mqtt_port: int = 1883
    mqtt_username: str = ""
    mqtt_password: str = ""
    mqtt_prefix: str = "alice-shopping"

    # Telegram live message sync (Home Assistant MQTT)
    telegram_debounce_seconds: float = 4.0

    # Standalone multi-household Family Telegram Bot & Mini App (v3.0.0)
    telegram_bot_token: str = ""
    telegram_admin_ids: str = ""  # comma-separated Telegram user IDs allowed to /invite & /revoke
    public_base_url: str = ""     # e.g. https://<NABU_CASA_ID>.ui.nabu.casa
    webapp_card_path: str = "/app/ha/www/alice-shopping-card.js"

    # Alice / Yandex Dialogs
    alice_skill_name: str = "Купить пожрать"
    alice_skill_id: str = ""
    alice_end_session_on_one_shot: bool = True

    # Gemini AI parser (optional; fast local parser always works offline)
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.1-flash-lite"
    gemini_smart_model: str = "gemini-3.1-flash-lite"
    gemini_timeout_seconds: float = 1.8


@lru_cache
def get_settings() -> Settings:
    return Settings()
