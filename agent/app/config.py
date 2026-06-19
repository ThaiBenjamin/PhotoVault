"""Runtime configuration, loaded from environment / .env.

Everything is local: Ollama and Immich are reached over the internal Docker
network. There are deliberately NO settings for any cloud/external service.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # --- Ollama (local LLM, parsing only) ---
    ollama_base_url: str = "http://ollama:11434"
    ollama_model: str = "qwen2.5:7b"
    # Generous: CPU inference must survive a cold model load (5.5GB into RAM) on
    # the first query. Override with OLLAMA_TIMEOUT_S.
    ollama_timeout_s: float = 120.0
    # Low, deterministic temperature keeps intent parsing stable (CLAUDE.md §5.3).
    ollama_temperature: float = 0.1

    # --- Immich (the photo brain; READ-ONLY, search-scoped key) ---
    immich_api_url: str = "http://immich-server:2283/api"
    immich_api_key: str = ""
    # Generous: allow Immich's CLIP model to cold-load on the first semantic
    # search. Override with IMMICH_TIMEOUT_S.
    immich_timeout_s: float = 60.0
    # Public base URL used only to build browser deep links shown in results.
    immich_public_url: str = "http://localhost:2283"

    # --- Agent behaviour ---
    # Below this parse confidence the agent asks the user to clarify (fail closed).
    agent_min_confidence: float = 0.45
    agent_hemisphere: Literal["northern", "southern"] = "northern"
    agent_log_level: str = "info"
    # Cap how many assets we return / proxy thumbnails for in one response.
    agent_max_results: int = 120

    @property
    def immich_api_url_clean(self) -> str:
        return self.immich_api_url.rstrip("/")

    @property
    def immich_public_url_clean(self) -> str:
        return self.immich_public_url.rstrip("/")


@lru_cache
def get_settings() -> Settings:
    return Settings()
