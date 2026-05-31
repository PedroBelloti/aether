"""Nível 3 do Intent Router — classificador via Gemini Flash Lite.

Roda quando o N2 (pattern matching) escala. Pede pro modelo barato decidir se
o input ainda é uma das 6 ações conhecidas — se sim com confidence >=
threshold, vira um ShortcutHit; senão, escala pro motor principal.

A resposta é forçada a JSON estruturado via `response_mime_type` +
`response_schema` (enum nas regras válidas), então o parse é determinístico.
Qualquer falha (timeout, JSON inválido, regra inesperada, confidence baixa,
params faltando) → retorna None, e o IntentRouter escala normalmente.
"""

from __future__ import annotations

import asyncio
import json
from typing import Any

from google import genai
from google.genai import types

from aether.intent_router.base import MatchResult
from aether.telemetry import get_logger

logger = get_logger(__name__)


_PROMPT = """\
Classifique a intenção do usuário em uma das 6 ações abaixo ou em "none".

Ações disponíveis:
- open_app_by_name: abrir aplicação. params: {{"name": "<nome do app>"}}
- close_app_by_name: fechar aplicação. params: {{"name": "<nome do app>"}}
- open_url: SÓ abrir uma URL no browser pro usuário ver (fire-and-forget, só o ato
  de abrir). params: {{"url": "<url completa>"}}. NÃO use se o usuário também quer que
  a assistente LEIA, resuma, confira, extraia, preencha ou clique em algo na página
  — isso é ação composta → use "none".
- focus_window_by_title: focar janela existente. params: {{"title": "<termo do título>"}}
- list_windows: listar janelas. params: {{}}
- switch_desktop: trocar de virtual desktop. params: {{"n": "<número como string>"}}

Se a entrada NÃO bate em nenhuma ação clara (é pergunta, conversa, ação composta,
combinação de várias ações, pedido pra LER/RESUMIR/EXTRAIR/PREENCHER/conferir o
conteúdo de um site, ou está fora de escopo), responda com rule="none" e
confidence=0.

Use confidence pra refletir sua certeza (0.0 a 1.0). Não invente nomes de apps
nem URLs — use só o que o usuário citou explicitamente.

Input do usuário: {text}
"""


# Mantemos a lista de nomes válidos próxima ao IntentRule.name das regras Fase 0.
# "none" é o escape pra Escalate. Se as regras mudarem, atualizar aqui também.
_VALID_RULES: tuple[str, ...] = (
    "open_app_by_name",
    "close_app_by_name",
    "open_url",
    "focus_window_by_title",
    "list_windows",
    "switch_desktop",
    "none",
)

# Parâmetros obrigatórios por rule. N3 que vier sem o param esperado é descartado
# antes de chegar ao build_action — evita KeyError lá no Orchestrator.
_EXPECTED_PARAMS: dict[str, frozenset[str]] = {
    "open_app_by_name": frozenset({"name"}),
    "close_app_by_name": frozenset({"name"}),
    "open_url": frozenset({"url"}),
    "focus_window_by_title": frozenset({"title"}),
    "list_windows": frozenset(),
    "switch_desktop": frozenset({"n"}),
}


_RESPONSE_SCHEMA: dict[str, Any] = {
    "type": "OBJECT",
    "properties": {
        "rule": {"type": "STRING", "enum": list(_VALID_RULES)},
        "params": {
            "type": "OBJECT",
            "properties": {
                "name": {"type": "STRING"},
                "url": {"type": "STRING"},
                "title": {"type": "STRING"},
                "n": {"type": "STRING"},
            },
        },
        "confidence": {"type": "NUMBER"},
    },
    "required": ["rule", "confidence"],
}


class LLMClassifier:
    """Classificador N3 via Gemini Flash Lite (Slice 5)."""

    def __init__(
        self,
        api_key: str,
        model: str,
        threshold: float = 0.7,
        timeout_seconds: float = 5.0,
    ) -> None:
        self._client = genai.Client(api_key=api_key)
        self._model = model
        self._threshold = threshold
        self._timeout_seconds = timeout_seconds

    async def classify(self, text: str) -> MatchResult | None:
        config = types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=_RESPONSE_SCHEMA,
            temperature=0.0,
        )
        try:
            response = await asyncio.wait_for(
                self._client.aio.models.generate_content(
                    model=self._model,
                    contents=_PROMPT.format(text=text),
                    config=config,
                ),
                timeout=self._timeout_seconds,
            )
        except TimeoutError:
            logger.warning("n3_timeout", model=self._model, text=text[:80])
            return None
        except Exception as exc:
            logger.warning("n3_call_failed", error=str(exc), model=self._model)
            return None

        raw = response.text or ""
        try:
            data = json.loads(raw)
        except json.JSONDecodeError as exc:
            logger.warning("n3_parse_failed", error=str(exc), raw=raw[:200])
            return None

        rule = data.get("rule")
        if rule == "none" or rule not in _VALID_RULES:
            return None
        try:
            confidence = float(data.get("confidence", 0))
        except (TypeError, ValueError):
            return None
        if confidence < self._threshold:
            return None

        raw_params = data.get("params") or {}
        if not isinstance(raw_params, dict):
            return None
        captured = {
            str(k): str(v) for k, v in raw_params.items() if v is not None
        }

        expected = _EXPECTED_PARAMS[rule]
        if not expected.issubset(captured.keys()):
            logger.warning(
                "n3_params_missing",
                rule=rule,
                captured=list(captured.keys()),
                expected=list(expected),
            )
            return None

        return MatchResult(
            rule_name=rule,
            confidence=confidence,
            captured=captured,
            normalized_text=text,
            via_classifier=True,
        )
