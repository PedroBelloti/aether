"""Testes unitários para o módulo de controle de sistema e ferramentas (Slice 2)."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest

from aether.cognition.tools import AetherTools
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

    tools = AetherTools(
        system_control=system_control,
        audit_logger=audit_logger,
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
