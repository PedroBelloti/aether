"""Interface da Identity.

A persona é única entre modos; muda só o registro tonal (technical / casual).
Slice 4 adiciona injeção de facts no system prompt (`build_system_prompt`).
"""

from __future__ import annotations

from typing import Protocol

from aether.memory.models import Fact
from aether.shared.types import Register


class IIdentity(Protocol):
    """Detecta registro, monta system prompt e formata respostas sem-LLM."""

    def detect_register(self, text: str) -> Register: ...

    def build_system_prompt(
        self,
        register: Register,
        facts: list[Fact] | None = None,
        runtime_context: dict[str, str] | None = None,
        *,
        web_agent_enabled: bool = False,
        voice_confirm: bool = False,
    ) -> str: ...

    def format_action_confirmation(self, summary: str, register: Register) -> str: ...

    def format_error(self, message: str, register: Register) -> str: ...

    def format_network_offline(self, register: Register) -> str: ...
