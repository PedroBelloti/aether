"""Implementação concreta de IIdentity: carrega prompts markdown e monta system_prompt."""

from __future__ import annotations

from pathlib import Path

from aether.identity.register_detector import detect_register
from aether.identity.responses import format_action_confirmation, format_error
from aether.shared.errors import ConfigError
from aether.shared.types import Register

_PROMPTS_DIR = Path(__file__).parent / "prompts"


class Persona:
    """Carrega os fragmentos markdown da persona uma vez e monta system_prompt por registro."""

    def __init__(self) -> None:
        self._system_base = _read_prompt("system_base.md")
        self._register_technical = _read_prompt("register_technical.md")
        self._register_casual = _read_prompt("register_casual.md")
        self._channel_addendum = _read_prompt("gemini_text_addendum.md")

    def detect_register(self, text: str) -> Register:
        return detect_register(text)

    def build_system_prompt(self, register: Register) -> str:
        """Concatena base + fragmento de registro + addendum do canal."""
        fragment = (
            self._register_technical if register == "technical" else self._register_casual
        )
        return f"{self._system_base}\n\n{fragment}\n\n{self._channel_addendum}"

    def format_action_confirmation(self, summary: str, register: Register) -> str:
        return format_action_confirmation(summary, register)

    def format_error(self, message: str, register: Register) -> str:
        return format_error(message, register)


def _read_prompt(name: str) -> str:
    path = _PROMPTS_DIR / name
    if not path.is_file():
        raise ConfigError(f"Prompt não encontrado: {path}", code="aether.config.prompt_missing")
    return path.read_text(encoding="utf-8").strip()
