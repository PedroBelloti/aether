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

    # LLM (Gemini) — motor único. Opcional na Fase 0 (necessário a partir do Slice 1).
    google_api_key: str | None = Field(default=None, repr=False)
    gemini_model: str = "gemini-2.5-flash"
    # Modelo barato pro Intent Router N3 (Slice 5). Decide se um input ambíguo
    # se reduz a uma das 6 ações antes de pagar o full Flash.
    gemini_classifier_model: str = "gemini-2.5-flash-lite"
    # Timeout pra chamadas Gemini (full motor + classifier). Robusta o handler
    # contra rede ruim — evita travar a CLI esperando indefinidamente.
    gemini_timeout_seconds: float = 30.0
    gemini_classifier_timeout_seconds: float = 5.0
    # Confidence mínima pra N3 disparar atalho sem escalar pro full Flash.
    gemini_classifier_threshold: float = 0.7

    # Gemini Live (Fase 1) — FULL DUPLEX áudio↔áudio.
    # IMPORTANTE: a família `*-native-audio-*` só faz text→audio. Pro audio→audio
    # bidirecional (que é o uso da Aether) é preciso a família `*-live-*`.
    # Validado por PoC em 2026-05-28: native-audio engasga silenciosamente em
    # audio-in; o `gemini-3.1-flash-live-preview` aceita e responde.
    # Sem snapshot datado disponível ainda — quando aparecer, fixar aqui.
    gemini_live_model: str = "gemini-3.1-flash-live-preview"
    # WS Live é caro de reabrir — mantém aberto entre PTTs, fecha após inatividade.
    gemini_live_idle_timeout_seconds: float = 300.0
    # Sample rates nativos do Gemini Live (não reamostramos localmente).
    audio_input_sample_rate: int = 16_000
    audio_output_sample_rate: int = 24_000

    # TomTom Traffic API — opcional. Habilita a tool `get_traffic_info`.
    # Free tier 2500 req/dia em https://developer.tomtom.com (sem cartão).
    # Sem chave, a tool devolve mensagem amigável pedindo configuração.
    tomtom_api_key: str | None = Field(default=None, repr=False)

    # Web Agent (Fase 3) — Playwright. Desligado por default: liga só quando
    # Belloti quer que a Aether navegue/preencha páginas. Quando False, o módulo
    # nem é instanciado e as web tools não são expostas ao Gemini.
    run_web_agent: bool = False
    # Headed por default (Belloti acompanha a navegação via XWayland). Headless
    # só pra rodar em background/testes.
    web_agent_headless: bool = False
    # Browser é caro de manter aberto — fecha após inatividade.
    web_agent_idle_timeout_seconds: float = 300.0

    # Runtime dir (banco SQLite, logs). Default: $PROJECT_ROOT/data.
    data_dir: Path = _PROJECT_ROOT / "data"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Retorna o Settings singleton da aplicação."""
    return Settings()
