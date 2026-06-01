"""Implementação concreta de IIdentity: carrega prompts markdown e monta system_prompt."""

from __future__ import annotations

from collections import defaultdict
from pathlib import Path

from aether.identity.register_detector import detect_register
from aether.identity.responses import (
    format_action_confirmation,
    format_error,
    format_network_offline,
)
from aether.memory.models import Fact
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
        # Injetado só quando o web agent está ligado (Fase 3) — evita descrever
        # tools que não estão expostas quando run_web_agent=false.
        self._web_agent_addendum = _read_prompt("web_agent_addendum.md")
        # Protocolo de confirmação FALADA das ações de escrita — só no canal voz.
        self._web_agent_voice_confirm = _read_prompt("web_agent_voice_confirm.md")

    def detect_register(self, text: str) -> Register:
        return detect_register(text)

    def build_system_prompt(
        self,
        register: Register,
        facts: list[Fact] | None = None,
        runtime_context: dict[str, str] | None = None,
        *,
        web_agent_enabled: bool = False,
        voice_confirm: bool = False,
    ) -> str:
        """Concatena base + fragmento de registro + addendum + facts + runtime.

        `facts` (Slice 4) e `runtime_context` (patch pós-Slice 5) são opcionais
        — sem nenhum, o prompt é equivalente ao pré-Slice 4. `runtime_context`
        é a injeção dinâmica de data/hora/SO que dá ao Gemini consciência
        temporal sem custar tool calling. `web_agent_enabled` (Fase 3) injeta a
        seção que ensina a preferir as web tools ao `open_url` quando precisa LER;
        `voice_confirm` adiciona o protocolo de confirmação FALADA das ações de
        escrita (só no canal de voz).
        """
        sections = [
            self._system_base,
            self._register_technical if register == "technical" else self._register_casual,
            self._channel_addendum,
        ]
        if web_agent_enabled:
            sections.append(self._web_agent_addendum)
            if voice_confirm:
                sections.append(self._web_agent_voice_confirm)
        if facts:
            sections.append(_format_facts_block(facts))
        if runtime_context:
            sections.append(_format_runtime_block(runtime_context))
        return "\n\n".join(sections)

    def format_action_confirmation(self, summary: str, register: Register) -> str:
        return format_action_confirmation(summary, register)

    def format_error(self, message: str, register: Register) -> str:
        return format_error(message, register)

    def format_network_offline(self, register: Register) -> str:
        return format_network_offline(register)


def _format_facts_block(facts: list[Fact]) -> str:
    """Agrupa facts por categoria e renderiza em markdown enxuto pro prompt."""
    by_category: dict[str, list[Fact]] = defaultdict(list)
    for f in facts:
        by_category[f.category].append(f)

    lines = ["## O que você sabe sobre Belloti"]
    for category in sorted(by_category):
        lines.append("")
        lines.append(f"### {category}")
        for fact in sorted(by_category[category], key=lambda x: x.key):
            lines.append(f"- {fact.key}: {fact.value}")
    return "\n".join(lines)


def _format_runtime_block(ctx: dict[str, str]) -> str:
    """Renderiza o contexto vivo (hora, SO, display) com hint pro modelo.

    Vai por último no prompt — é a info mais "fresca" e dá ao Gemini base
    pra responder perguntas tipo 'que horas são?', 'bom dia?', 'que dia é
    hoje?' sem precisar chamar tools nem inventar.
    """
    lines = ["## Contexto de Execução Atual (Live System Data)"]
    for key, value in ctx.items():
        lines.append(f"- **{key}**: {value}")
    lines.append("")
    lines.append(
        "Use esses valores como verdade pra qualquer referência temporal "
        "('hoje', 'amanhã', 'agora', saudações de bom dia/boa noite) ou "
        "perguntas diretas tipo 'que horas são?'. Não chame tools pra isso, "
        "responda direto a partir do bloco acima."
    )
    return "\n".join(lines)


def _read_prompt(name: str) -> str:
    path = _PROMPTS_DIR / name
    if not path.is_file():
        raise ConfigError(f"Prompt não encontrado: {path}", code="aether.config.prompt_missing")
    return path.read_text(encoding="utf-8").strip()
