"""Testes do LLMClassifier (Slice 5 — Intent Router N3).

`genai.Client` é mockado via `patch` — não fazemos network real. Cobrimos:
- Match feliz (response JSON válido + confidence ≥ threshold)
- Rule "none" / abaixo do threshold / params faltando / JSON quebrado → None
- Timeout do flash-lite → None (escala normal)
- Integração com IntentRouter: N3 só roda quando N2 escala
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from aether.intent_router import ALL_RULES, Escalate, IntentRouter, ShortcutHit
from aether.intent_router.base import OpenAppAction, SwitchDesktopAction
from aether.intent_router.llm_classifier import LLMClassifier


def _make_response(json_text: str) -> MagicMock:
    resp = MagicMock()
    resp.text = json_text
    return resp


# --- LLMClassifier puro --------------------------------------------------


async def test_classifier_returns_match_on_valid_json() -> None:
    with patch("aether.intent_router.llm_classifier.genai.Client") as mock_genai:
        mock_genai.return_value.aio.models.generate_content = AsyncMock(
            return_value=_make_response(
                '{"rule": "open_app_by_name", '
                '"params": {"name": "obsidian"}, '
                '"confidence": 0.92}'
            )
        )
        classifier = LLMClassifier(api_key="fake", model="lite", threshold=0.7)
        result = await classifier.classify("quero um app pra notas")

    assert result is not None
    assert result.rule_name == "open_app_by_name"
    assert result.confidence == 0.92
    assert result.captured == {"name": "obsidian"}
    assert result.via_classifier is True


async def test_classifier_returns_none_when_rule_is_none() -> None:
    with patch("aether.intent_router.llm_classifier.genai.Client") as mock_genai:
        mock_genai.return_value.aio.models.generate_content = AsyncMock(
            return_value=_make_response(
                '{"rule": "none", "params": {}, "confidence": 0}'
            )
        )
        classifier = LLMClassifier(api_key="fake", model="lite", threshold=0.7)
        result = await classifier.classify("o que voce acha de filosofia")
    assert result is None


async def test_classifier_returns_none_below_threshold() -> None:
    with patch("aether.intent_router.llm_classifier.genai.Client") as mock_genai:
        mock_genai.return_value.aio.models.generate_content = AsyncMock(
            return_value=_make_response(
                '{"rule": "open_app_by_name", '
                '"params": {"name": "x"}, "confidence": 0.4}'
            )
        )
        classifier = LLMClassifier(api_key="fake", model="lite", threshold=0.7)
        result = await classifier.classify("input ambíguo")
    assert result is None


async def test_classifier_returns_none_on_invalid_json() -> None:
    with patch("aether.intent_router.llm_classifier.genai.Client") as mock_genai:
        mock_genai.return_value.aio.models.generate_content = AsyncMock(
            return_value=_make_response("isso aqui não é json")
        )
        classifier = LLMClassifier(api_key="fake", model="lite", threshold=0.7)
        result = await classifier.classify("teste")
    assert result is None


async def test_classifier_returns_none_when_params_missing() -> None:
    # rule=open_app_by_name espera params.name; sem ele, descartamos.
    with patch("aether.intent_router.llm_classifier.genai.Client") as mock_genai:
        mock_genai.return_value.aio.models.generate_content = AsyncMock(
            return_value=_make_response(
                '{"rule": "open_app_by_name", "params": {}, "confidence": 0.9}'
            )
        )
        classifier = LLMClassifier(api_key="fake", model="lite", threshold=0.7)
        result = await classifier.classify("abre algo")
    assert result is None


async def test_classifier_returns_none_on_timeout() -> None:
    # Simula `asyncio.wait_for` levantando TimeoutError.
    async def slow(*_a: object, **_kw: object) -> object:
        raise TimeoutError

    with patch("aether.intent_router.llm_classifier.genai.Client") as mock_genai:
        mock_genai.return_value.aio.models.generate_content = AsyncMock(side_effect=slow)
        classifier = LLMClassifier(api_key="fake", model="lite", threshold=0.7)
        result = await classifier.classify("qualquer coisa")
    assert result is None


async def test_classifier_returns_none_on_api_error() -> None:
    with patch("aether.intent_router.llm_classifier.genai.Client") as mock_genai:
        mock_genai.return_value.aio.models.generate_content = AsyncMock(
            side_effect=RuntimeError("rate limit"),
        )
        classifier = LLMClassifier(api_key="fake", model="lite", threshold=0.7)
        result = await classifier.classify("qualquer coisa")
    assert result is None


async def test_classifier_handles_switch_desktop_params() -> None:
    with patch("aether.intent_router.llm_classifier.genai.Client") as mock_genai:
        mock_genai.return_value.aio.models.generate_content = AsyncMock(
            return_value=_make_response(
                '{"rule": "switch_desktop", "params": {"n": "3"}, "confidence": 0.95}'
            )
        )
        classifier = LLMClassifier(api_key="fake", model="lite", threshold=0.7)
        result = await classifier.classify("vou pro terceiro workspace")
    assert result is not None
    assert result.rule_name == "switch_desktop"
    assert result.captured == {"n": "3"}


# --- Integração IntentRouter + N3 ---------------------------------------


@pytest.fixture
def n3_mock() -> AsyncMock:
    """Mock que simula classify() do LLMClassifier."""
    return AsyncMock()


async def test_router_uses_n3_when_n2_misses(n3_mock: AsyncMock) -> None:
    from aether.intent_router.base import MatchResult

    n3_mock.classify = AsyncMock(
        return_value=MatchResult(
            rule_name="open_app_by_name",
            confidence=0.9,
            captured={"name": "obsidian"},
            normalized_text="quero um app pra notas",
            via_classifier=True,
        )
    )
    router = IntentRouter(ALL_RULES, llm_classifier=n3_mock)
    decision = await router.classify("quero um app pra notas")
    assert isinstance(decision, ShortcutHit)
    assert decision.match.via_classifier is True
    assert isinstance(decision.spec, OpenAppAction)
    assert decision.spec.name == "obsidian"


async def test_router_skips_n3_when_n2_hits(n3_mock: AsyncMock) -> None:
    # "abre firefox" bate no N2 antes de tentar N3 — classifier não deve ser chamado.
    n3_mock.classify = AsyncMock()
    router = IntentRouter(ALL_RULES, llm_classifier=n3_mock)
    decision = await router.classify("abre firefox")
    assert isinstance(decision, ShortcutHit)
    n3_mock.classify.assert_not_called()


async def test_router_escalates_when_both_miss(n3_mock: AsyncMock) -> None:
    n3_mock.classify = AsyncMock(return_value=None)
    router = IntentRouter(ALL_RULES, llm_classifier=n3_mock)
    decision = await router.classify("explica REST pra mim")
    assert isinstance(decision, Escalate)


async def test_router_works_without_n3() -> None:
    # Compat: instância sem classifier funciona como Slice 3 (só N2).
    router = IntentRouter(ALL_RULES)
    decision = await router.classify("explica REST pra mim")
    assert isinstance(decision, Escalate)


async def test_router_caches_n3_result(n3_mock: AsyncMock) -> None:
    from aether.intent_router.base import MatchResult

    n3_mock.classify = AsyncMock(
        return_value=MatchResult(
            rule_name="switch_desktop",
            confidence=0.9,
            captured={"n": "3"},
            normalized_text="vou pro terceiro workspace",
            via_classifier=True,
        )
    )
    router = IntentRouter(ALL_RULES, llm_classifier=n3_mock)
    await router.classify("vou pro terceiro workspace")
    await router.classify("vou pro terceiro workspace")  # cache hit
    # N3 só rodou 1x; a 2ª chamada veio do cache.
    assert n3_mock.classify.call_count == 1


async def test_router_hit_dispatches_via_n3_to_correct_action(n3_mock: AsyncMock) -> None:
    from aether.intent_router.base import MatchResult

    n3_mock.classify = AsyncMock(
        return_value=MatchResult(
            rule_name="switch_desktop",
            confidence=0.85,
            captured={"n": "2"},
            normalized_text="vou pro segundo workspace",
            via_classifier=True,
        )
    )
    router = IntentRouter(ALL_RULES, llm_classifier=n3_mock)
    decision = await router.classify("vou pro segundo workspace")
    assert isinstance(decision, ShortcutHit)
    assert isinstance(decision.spec, SwitchDesktopAction)
    assert decision.spec.n == 2
