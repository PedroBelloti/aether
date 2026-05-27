"""Regras de pattern matching do Nível 2.

Ver ARCHITECTURE seção 8 (tabela "Regras Fase 0"). 6 regras, todas
determinísticas via regex. Espera texto já normalizado pelo router (lowercase,
strip, colapso de espaços, sem pontuação terminal).

Calibragem de confidence:
- HIGH (0.95) — regex casou limpo, sem ambiguidade plausível
- MEDIUM (0.88) — pode confundir com outra intenção; fica acima do threshold
  (0.85) só o suficiente pra disparar quando nada melhor competir
"""

from __future__ import annotations

import re

from aether.intent_router.base import (
    ActionSpec,
    CloseAppAction,
    FocusWindowAction,
    IntentRule,
    ListWindowsAction,
    MatchResult,
    OpenAppAction,
    OpenUrlAction,
    SwitchDesktopAction,
)
from aether.system_control.base import WindowQuery

_HIGH = 0.95
_MEDIUM = 0.88


# Prefixo conversacional opcional antes do verbo: "agora abre firefox",
# "então vai pra desktop 2". Não consome o verbo, só limpa o início da frase.
# Ver memória [[feedback-belloti-ptbr-coloquial]].
_CONV_PREFIX = r"(?:(?:agora|ent[ãa]o|depois)\s+)?"


# Heurística: scheme http(s) ou um host.tld (TLD 2-6 letras), com caminho opcional.
# Cobre "google.com", "https://x.dev", "example.co.uk/path" e rejeita "v3.0.1".
_URL_LIKE_RE = re.compile(
    r"^(?:https?://\S+|[\w-]+(?:\.[\w-]+)*\.[a-z]{2,6}(?:/\S*)?)$",
    re.IGNORECASE,
)


def _looks_like_url(token: str) -> bool:
    return bool(_URL_LIKE_RE.match(token))


# Frases compostas/qualificadas com set-operations sobre estado vivo ("todas as
# janelas, menos as konsole") devem escalar pro LLM em vez de virar
# OpenApp/CloseApp espúrios. Guard: alvo com vírgula, quantificador genérico,
# ou mais de 3 tokens (heurística — "visual studio code" tem 3, mas "zen no
# site do gemini" tem 5, e o segundo claramente não é nome de app).
_COMPLEX_TARGET_RE = re.compile(r",|\bmenos\b|\bexceto\b|\btod[ao]s?\b|\btudo\b")
_MAX_APP_NAME_TOKENS = 3


def _is_complex_target(target: str) -> bool:
    if _COMPLEX_TARGET_RE.search(target):
        return True
    return len(target.split()) > _MAX_APP_NAME_TOKENS


# --- open_app -------------------------------------------------------------

_OPEN_APP_RE = re.compile(
    rf"^{_CONV_PREFIX}"
    r"(?:abre|abrir|abra|inicia|iniciar|inicie)"
    r"(?:\s+(?:o|a|os|as|um|uma))?"
    r"\s+(?P<target>.+?)$"
)


class OpenAppRule:
    """'abre firefox', 'inicia o krita', 'abrir terminal'."""

    name = "open_app_by_name"

    def matches(self, text: str) -> MatchResult | None:
        m = _OPEN_APP_RE.match(text)
        if not m:
            return None
        target = m.group("target").strip()
        # Se o alvo parece URL, deixa pra OpenUrlRule disputar.
        if _looks_like_url(target):
            return None
        # Alvo composto ("todos os apps", "firefox e chrome") escala pro LLM.
        if _is_complex_target(target):
            return None
        return MatchResult(
            rule_name=self.name,
            confidence=_HIGH,
            captured={"name": target},
            normalized_text=text,
        )

    def build_action(self, match: MatchResult) -> ActionSpec:
        return OpenAppAction(name=match.captured["name"])


# --- close_app ------------------------------------------------------------

_CLOSE_APP_RE = re.compile(
    rf"^{_CONV_PREFIX}"
    r"(?:fecha|fechar|feche|encerra|encerrar|encerre|mata|matar|mate)"
    r"(?:\s+(?:o|a|os|as))?"
    r"\s+(?P<target>.+?)$"
)


class CloseAppRule:
    """'fecha firefox', 'encerra o terminal', 'mata spotify'."""

    name = "close_app_by_name"

    def matches(self, text: str) -> MatchResult | None:
        m = _CLOSE_APP_RE.match(text)
        if not m:
            return None
        target = m.group("target").strip()
        # "feche todas as janelas, menos as konsole" tem set-operation sobre
        # estado vivo — vira problema do LLM, não da regex.
        if _is_complex_target(target):
            return None
        return MatchResult(
            rule_name=self.name,
            confidence=_HIGH,
            captured={"name": target},
            normalized_text=text,
        )

    def build_action(self, match: MatchResult) -> ActionSpec:
        return CloseAppAction(name=match.captured["name"])


# --- open_url -------------------------------------------------------------

_OPEN_URL_RE = re.compile(
    rf"^{_CONV_PREFIX}"
    r"(?:abre|abrir|abra)"
    r"(?:\s+(?:o|a))?"
    r"\s+(?P<target>\S+)$"
)


class OpenUrlRule:
    """'abre google.com', 'abrir https://github.com/foo'."""

    name = "open_url"

    def matches(self, text: str) -> MatchResult | None:
        m = _OPEN_URL_RE.match(text)
        if not m:
            return None
        target = m.group("target").strip()
        if not _looks_like_url(target):
            return None
        return MatchResult(
            rule_name=self.name,
            confidence=_HIGH,
            captured={"url": target},
            normalized_text=text,
        )

    def build_action(self, match: MatchResult) -> ActionSpec:
        raw = match.captured["url"]
        # xdg-open exige scheme; normaliza domínios "soltos" pra https.
        url = raw if raw.startswith(("http://", "https://")) else f"https://{raw}"
        return OpenUrlAction(url=url)


# --- focus_window ---------------------------------------------------------

# Verbo de focar: aceita `vai/vá/va` (sem ou com acento) + `pra/para/pro` ou
# os síncopes `foca/focar/foque/alterna(r)`. Depois aceita filler opcional
# `na/no/em janela do/da/de` (que NÃO entra no título) e/ou artigo simples.
_FOCUS_WINDOW_RE = re.compile(
    rf"^{_CONV_PREFIX}"
    r"(?:(?:vai|v[áa])\s+(?:pra|para|pro)|foca|focar|foque|alterna(?:r)?\s+(?:pra|para))"
    r"(?:\s+(?:n[ao]|em)\s+janela\s+(?:do|da|de))?"
    r"(?:\s+(?:o|a|os|as|no|na))?"
    r"\s+(?P<target>.+?)$"
)
# Alvo numérico de desktop é responsabilidade do SwitchDesktopRule.
_DESKTOP_TARGET_RE = re.compile(r"^desktop\s+\d+$|^\d+$")


class FocusWindowRule:
    """'vai pro terminal', 'foca o firefox', 'alterna pra editor'."""

    name = "focus_window_by_title"

    def matches(self, text: str) -> MatchResult | None:
        m = _FOCUS_WINDOW_RE.match(text)
        if not m:
            return None
        target = m.group("target").strip()
        if _DESKTOP_TARGET_RE.match(target):
            return None
        return MatchResult(
            rule_name=self.name,
            confidence=_MEDIUM,
            captured={"title": target},
            normalized_text=text,
        )

    def build_action(self, match: MatchResult) -> ActionSpec:
        return FocusWindowAction(query=WindowQuery(title_contains=match.captured["title"]))


# --- list_windows ---------------------------------------------------------

_LIST_WINDOWS_RE = re.compile(
    rf"^{_CONV_PREFIX}"
    r"(?:"
    r"(?:que|quais)\s+(?:as\s+)?janelas(?:\s+(?:t[ãa]o|est[ãa]o))?(?:\s+abertas)?|"
    r"(?:lista|listar|liste|mostra|mostrar|mostre)(?:\s+(?:as\s+)?)?janelas(?:\s+abertas)?|"
    r"janelas\s+abertas"
    r")$"
)


class ListWindowsRule:
    """'que janelas tão abertas', 'lista janelas', 'mostra as janelas abertas'."""

    name = "list_windows"

    def matches(self, text: str) -> MatchResult | None:
        if not _LIST_WINDOWS_RE.match(text):
            return None
        return MatchResult(
            rule_name=self.name,
            confidence=_HIGH,
            captured={},
            normalized_text=text,
        )

    def build_action(self, match: MatchResult) -> ActionSpec:
        return ListWindowsAction()


# --- switch_desktop -------------------------------------------------------

_SWITCH_DESKTOP_RE = re.compile(
    rf"^{_CONV_PREFIX}"
    r"(?:"
    r"(?:(?:vai|v[áa])\s+(?:pra|para|pro)|"
    r"troca\s+(?:pra|para)|trocar\s+(?:pra|para)|"
    r"muda\s+(?:pra|para)|mudar\s+(?:pra|para)|"
    r"alterna\s+(?:pra|para)|alternar\s+(?:pra|para))"
    r"\s+(?:o\s+)?desktop\s+(?P<n>\d+)"
    r"|"
    r"desktop\s+(?P<n2>\d+)"
    r")$"
)


class SwitchDesktopRule:
    """'vai pra desktop 2', 'troca pra desktop 1', 'desktop 3'."""

    name = "switch_desktop"

    def matches(self, text: str) -> MatchResult | None:
        m = _SWITCH_DESKTOP_RE.match(text)
        if not m:
            return None
        raw_n = m.group("n") or m.group("n2")
        return MatchResult(
            rule_name=self.name,
            confidence=_HIGH,
            captured={"n": raw_n},
            normalized_text=text,
        )

    def build_action(self, match: MatchResult) -> ActionSpec:
        return SwitchDesktopAction(n=int(match.captured["n"]))


# Lista canônica das regras Fase 0. Ordem é irrelevante pro router (escolhe
# por confidence), mas mantemos a ordem documentacional da ARCHITECTURE §8.
ALL_RULES: tuple[IntentRule, ...] = (
    OpenAppRule(),
    CloseAppRule(),
    OpenUrlRule(),
    FocusWindowRule(),
    ListWindowsRule(),
    SwitchDesktopRule(),
)
