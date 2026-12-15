"""Settings from environment (.env) + DEMO business config from config_demo.yaml."""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent
REPO_DIR = BACKEND_DIR.parent
DEFAULT_SQLITE = f"sqlite:///{(BACKEND_DIR / 'data' / 'reloop.db').as_posix()}"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=str(REPO_DIR / ".env"), extra="ignore")

    database_url: str = ""
    mock_mode: bool = False
    qr_secret: str = "dev-only-qr-secret"
    n8n_base_url: str = ""
    n8n_shared_secret: str = ""
    n8n_tool_timeout_s: float = 2.0
    n8n_recommendation_path: str = "/webhook/recommendation"
    pipecat_calls_url: str = ""
    config_path: str = str(Path(__file__).resolve().parent / "seed" / "config_demo.yaml")
    heat_live: bool = False          # 1 = call Open-Meteo (free, no key); 0 = offline fallback
    open_meteo_url: str = "https://api.open-meteo.com/v1/forecast"
    require_service_key: bool = False  # 1 = n8n-facing endpoints require X-ReLoop-Key
    vision_model_dir: str = str(BACKEND_DIR / "vision_model")
    auto_seed: bool = True           # seed an empty database at startup
    log_level: str = "INFO"
    demo_clock: str = ""             # "07:30" = dispatch/heat/mission windows behave as if it were 07:30; "" = real
    payout_mode: str = "daily"       # daily: worker share is DUE at verification, paid the same day by partner/micro-point
    deliveries_dir: str = str(BACKEND_DIR / "data" / "deliveries")  # delivery photos (git-ignored)

    @property
    def db_url(self) -> str:
        return self.database_url or DEFAULT_SQLITE


@lru_cache
def get_settings() -> Settings:
    return Settings()


_config_cache: dict[str, Any] | None = None


def get_config() -> dict[str, Any]:
    """DEMO business values (spec §6). Cached; call reload_config() after editing the YAML."""
    global _config_cache
    if _config_cache is None:
        path = os.environ.get("CONFIG_PATH") or get_settings().config_path
        with open(path, encoding="utf-8") as f:
            _config_cache = yaml.safe_load(f)
    return _config_cache


def reload_config() -> dict[str, Any]:
    global _config_cache
    _config_cache = None
    return get_config()
