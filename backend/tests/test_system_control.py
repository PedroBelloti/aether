"""Testes unitários do AetherTools (Slice 2 + extensão de facts no Slice 4)."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest

from aether.cognition.tools import AetherTools
from aether.memory.models import Fact
from aether.system_control import ActionResult


@pytest.mark.asyncio
async def test_aether_tools_open_app() -> None:
    system_control = MagicMock()
    system_control.open_app = AsyncMock(
        return_value=ActionResult(success=True, summary="Firefox opened")
    )

    audit_logger = MagicMock()
    audit_logger.record_audit = AsyncMock()

    on_status_change = AsyncMock()

    memory = MagicMock()

    tools = AetherTools(
        system_control=system_control,
        audit_logger=audit_logger,
        memory=memory,
        on_status_change=on_status_change,
        cognitive_engine="test_engine",
    )

    res = await tools.open_app("firefox")
    assert res == "Firefox opened"

    # Verifica se os status corretos foram emitidos na ordem correta
    on_status_change.assert_any_call("executing")
    on_status_change.assert_any_call("thinking")

    # Verifica se a auditoria foi registrada com os parâmetros corretos
    audit_logger.record_audit.assert_called_once()
    _args, kwargs = audit_logger.record_audit.call_args
    assert kwargs.get("action_type") == "open_app"
    assert kwargs.get("target") == "firefox"
    assert kwargs.get("success") is True
    assert kwargs.get("triggered_by") == "llm_tool_use"


def _build_tools(memory: MagicMock) -> tuple[AetherTools, MagicMock]:
    """Factory pra ficar enxuto nos testes de fact tools."""
    audit_logger = MagicMock()
    audit_logger.record_audit = AsyncMock()
    tools = AetherTools(
        system_control=MagicMock(),
        audit_logger=audit_logger,
        memory=memory,
        on_status_change=AsyncMock(),
        cognitive_engine="test_engine",
    )
    return tools, audit_logger


@pytest.mark.asyncio
async def test_remember_fact_calls_set_fact_and_audits() -> None:
    memory = MagicMock()
    memory.set_fact = AsyncMock()
    tools, audit_logger = _build_tools(memory)

    res = await tools.remember_fact("prefers_language", "Python", "preference")

    assert "prefers_language" in res
    assert "Python" in res
    memory.set_fact.assert_awaited_once_with("prefers_language", "Python", "preference")

    audit_logger.record_audit.assert_awaited_once()
    kwargs = audit_logger.record_audit.call_args.kwargs
    assert kwargs["action_type"] == "remember_fact"
    assert kwargs["target"] == "prefers_language"
    assert kwargs["success"] is True
    assert kwargs["triggered_by"] == "llm_tool_use"


@pytest.mark.asyncio
async def test_remember_fact_rejects_empty_inputs() -> None:
    memory = MagicMock()
    memory.set_fact = AsyncMock()
    tools, audit_logger = _build_tools(memory)

    res = await tools.remember_fact("", "value", "preference")
    assert res.startswith("Erro")
    memory.set_fact.assert_not_called()
    audit_logger.record_audit.assert_not_called()


@pytest.mark.asyncio
async def test_remember_fact_uses_default_category() -> None:
    memory = MagicMock()
    memory.set_fact = AsyncMock()
    tools, _ = _build_tools(memory)

    await tools.remember_fact("k", "v")  # category default
    memory.set_fact.assert_awaited_once_with("k", "v", "preference")


@pytest.mark.asyncio
async def test_forget_fact_removes_when_exists() -> None:
    memory = MagicMock()
    memory.get_facts = AsyncMock(
        return_value=[
            Fact(
                key="prefers_language",
                value="Python",
                category="preference",
                created_at=0,
                updated_at=0,
            ),
        ]
    )
    memory.remove_fact = AsyncMock()
    tools, audit_logger = _build_tools(memory)

    res = await tools.forget_fact("prefers_language")
    assert "Esqueci" in res
    memory.remove_fact.assert_awaited_once_with("prefers_language")
    kwargs = audit_logger.record_audit.call_args.kwargs
    assert kwargs["action_type"] == "forget_fact"
    assert kwargs["success"] is True


@pytest.mark.asyncio
async def test_forget_fact_reports_missing_key() -> None:
    memory = MagicMock()
    memory.get_facts = AsyncMock(return_value=[])
    memory.remove_fact = AsyncMock()
    tools, audit_logger = _build_tools(memory)

    res = await tools.forget_fact("nada")
    assert "Não havia" in res
    memory.remove_fact.assert_not_called()
    kwargs = audit_logger.record_audit.call_args.kwargs
    assert kwargs["action_type"] == "forget_fact"
    assert kwargs["success"] is False
