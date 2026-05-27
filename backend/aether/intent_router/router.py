"""Roteador do Intent Router (Níveis 2 + 3).

Ver ARCHITECTURE seção 8. Decisão é um `RouterDecision`:
- `ShortcutHit` quando a melhor confidence passa do threshold (default 0.85)
- `Escalate` pro motor cognitivo principal caso contrário.

Slice 5: quando o N2 (pattern matching) não casa nada confiável, tenta o N3
(`LLMClassifier`) antes de escalar — é mais caro que regex mas ainda muito
mais barato que o motor full. O hit do N3 vem marcado em `match.via_classifier`
pro Orchestrator separar `intent.classifier_hits` de `intent.shortcut_hits`.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable

from aether.intent_router.base import (
    Escalate,
    IntentRule,
    MatchResult,
    RouterDecision,
    ShortcutHit,
)
from aether.intent_router.cache import IntentCache
from aether.intent_router.llm_classifier import LLMClassifier
from aether.telemetry import get_logger

logger = get_logger(__name__)

_WS_RE = re.compile(r"\s+")
_TRAILING_PUNCT_RE = re.compile(r"[?!.\s]+$")


def _normalize(text: str) -> str:
    """Lowercase + NFC + colapso de espaços + strip de pontuação terminal."""
    s = unicodedata.normalize("NFC", text).lower().strip()
    s = _WS_RE.sub(" ", s)
    s = _TRAILING_PUNCT_RE.sub("", s)
    return s


class IntentRouter:
    """Orquestra Níveis 2 + 3: cache → regras → (opcional) classifier → decisão."""

    def __init__(
        self,
        rules: Iterable[IntentRule],
        cache: IntentCache | None = None,
        llm_classifier: LLMClassifier | None = None,
        *,
        threshold: float = 0.85,
    ) -> None:
        self._rules: tuple[IntentRule, ...] = tuple(rules)
        self._cache = cache or IntentCache()
        self._llm_classifier = llm_classifier
        self._threshold = threshold

    async def classify(self, text: str) -> RouterDecision:
        normalized = _normalize(text)
        if not normalized:
            return Escalate(reason="empty_input")

        hit, cached = self._cache.get(normalized)
        if hit:
            return self._decide(cached, normalized, from_cache=True)

        best: MatchResult | None = None
        for rule in self._rules:
            m = rule.matches(normalized)
            if m is None:
                continue
            if best is None or m.confidence > best.confidence:
                best = m

        # N2 não bateu nada confiável → tenta o classifier N3 (LLM barato).
        # Cache o resultado bruto pra não pagar duas vezes o mesmo input.
        if (best is None or best.confidence < self._threshold) and self._llm_classifier is not None:
            n3 = await self._llm_classifier.classify(normalized)
            if n3 is not None and n3.confidence >= self._threshold:
                best = n3

        self._cache.put(normalized, best)
        return self._decide(best, normalized, from_cache=False)

    def _get_rule(self, name: str) -> IntentRule:
        for r in self._rules:
            if r.name == name:
                return r
        # Inconsistência interna: regra que produziu o match sumiu do registry.
        raise KeyError(f"Regra desconhecida: {name}")

    def _decide(
        self,
        match: MatchResult | None,
        normalized: str,
        *,
        from_cache: bool,
    ) -> RouterDecision:
        if match is None:
            logger.info(
                "intent.escalated",
                normalized=normalized,
                from_cache=from_cache,
                reason="no_rule_matched",
            )
            return Escalate(reason="no_rule_matched")

        if match.confidence < self._threshold:
            logger.info(
                "intent.escalated",
                normalized=normalized,
                from_cache=from_cache,
                reason="below_threshold",
                best_confidence=match.confidence,
                best_rule=match.rule_name,
            )
            return Escalate(
                reason="below_threshold",
                best_confidence=match.confidence,
                best_rule=match.rule_name,
            )

        spec = self._get_rule(match.rule_name).build_action(match)
        logger.info(
            "intent.shortcut_hit",
            normalized=normalized,
            from_cache=from_cache,
            rule=match.rule_name,
            confidence=match.confidence,
            action=spec.kind,
            tier="n3" if match.via_classifier else "n2",
        )
        return ShortcutHit(spec=spec, match=match)
