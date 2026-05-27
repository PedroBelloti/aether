"""Contratos do Intent Router Nível 2 — pattern matching de intenções.

Ver ARCHITECTURE seção 8. Slice 3.

A motivação: comandos óbvios ("abre firefox", "vai pra desktop 2") não precisam
tocar o LLM. Cada `IntentRule` decide se o texto bate; se a maior confidence
passar do threshold, o Orchestrator dispara a ação direto no SystemControl com
zero tokens.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, Protocol

from aether.system_control.base import WindowQuery


@dataclass(frozen=True, slots=True)
class MatchResult:
    """Resultado de uma regra que reconheceu o input.

    `captured` guarda os grupos extraídos pelo regex/heurística ainda como
    strings cruas — a conversão pros tipos finais (int, WindowQuery, etc) é
    responsabilidade do `build_action`.

    `via_classifier=True` significa que o reconhecimento veio do N3 (LLM
    classifier) em vez do N2 (regex). Usado pelo Orchestrator pra distinguir
    `intent.shortcut_hits` vs `intent.classifier_hits` nas métricas.
    """

    rule_name: str
    confidence: float
    captured: dict[str, str]
    normalized_text: str
    via_classifier: bool = False


# Cada ação concreta vira um dataclass discriminado por `kind`. O Orchestrator
# faz dispatch via `match` exhaustive, sem `type: ignore` nem `**kwargs` opacos.

@dataclass(frozen=True, slots=True)
class OpenAppAction:
    name: str
    kind: Literal["open_app"] = "open_app"


@dataclass(frozen=True, slots=True)
class CloseAppAction:
    name: str
    kind: Literal["close_app"] = "close_app"


@dataclass(frozen=True, slots=True)
class OpenUrlAction:
    url: str
    kind: Literal["open_url"] = "open_url"


@dataclass(frozen=True, slots=True)
class FocusWindowAction:
    query: WindowQuery
    kind: Literal["focus_window"] = "focus_window"


@dataclass(frozen=True, slots=True)
class ListWindowsAction:
    kind: Literal["list_windows"] = "list_windows"


@dataclass(frozen=True, slots=True)
class SwitchDesktopAction:
    n: int
    kind: Literal["switch_desktop"] = "switch_desktop"


ActionSpec = (
    OpenAppAction
    | CloseAppAction
    | OpenUrlAction
    | FocusWindowAction
    | ListWindowsAction
    | SwitchDesktopAction
)


class IntentRule(Protocol):
    """Interface de uma regra do Nível 2."""

    name: str

    def matches(self, text: str) -> MatchResult | None:
        """Retorna MatchResult se a regra reconhece o texto; None caso contrário."""
        ...

    def build_action(self, match: MatchResult) -> ActionSpec:
        """Converte o MatchResult (strings) numa ActionSpec com tipos finais."""
        ...


# Decisão do roteador depois de avaliar todas as regras.

@dataclass(frozen=True, slots=True)
class ShortcutHit:
    """Atalho confiável — dispara a ação sem chamar LLM."""

    spec: ActionSpec
    match: MatchResult


@dataclass(frozen=True, slots=True)
class Escalate:
    """Nenhuma regra atingiu o threshold — encaminhar pro motor cognitivo."""

    reason: str
    best_confidence: float = 0.0
    best_rule: str | None = None


RouterDecision = ShortcutHit | Escalate
