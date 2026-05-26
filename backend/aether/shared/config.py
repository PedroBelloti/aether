"""Configuração centralizada (pydantic-settings + .env)."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

LogLevel = Literal["debug", "info", "warning", "error"]

# .env pode estar na raiz do projeto (~/.aether/.env) quando rodamos via scripts/,
# ou dentro de backend/ quando rodamos isolado. Tentamos os dois caminhos.
_BACKEND_DIR = Path(__file__).resolve().parents[2]
_PROJECT_ROOT = _BACKEND_DIR.parent
_ENV_CANDIDATES = (_PROJECT_ROOT / ".env", _BACKEND_DIR / ".env")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=tuple(str(p) for p in _ENV_CANDIDATES),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    backend_host: str = "127.0.0.1"
    backend_port: int = 8765
    log_level: LogLevel = "info"

    # Chaves de LLM — opcionais na Fase 0 (necessárias a partir do Slice 1 / Fase 1).
    anthropic_api_key: str | None = Field(default=None, repr=False)
    google_api_key: str | None = Field(default=None, repr=False)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Retorna o Settings singleton da aplicação."""
    return Settings()
