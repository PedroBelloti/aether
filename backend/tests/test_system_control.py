"""Testes unitários do AetherTools (Slice 2 + facts Slice 4 + Ambient v0.7.0)."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest

from aether.cognition.tools import AetherTools
from aether.memory.models import Fact
from aether.system_control import ActionResult
from aether.system_control.base import (
    BatteryStatus,
    NetworkStatus,
    SystemResources,
)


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


# --- Ambient Awareness (v0.7.0) -----------------------------------------


def _build_aw_tools(
    system_control: MagicMock, memory: MagicMock | None = None
) -> tuple[AetherTools, MagicMock]:
    """Factory pros testes de Ambient Awareness — SystemControl mockado por completo."""
    audit_logger = MagicMock()
    audit_logger.record_audit = AsyncMock()
    mem = memory or MagicMock()
    tools = AetherTools(
        system_control=system_control,
        audit_logger=audit_logger,
        memory=mem,
        on_status_change=AsyncMock(),
        cognitive_engine="test_engine",
    )
    return tools, audit_logger


@pytest.mark.asyncio
async def test_open_terminal_at_success() -> None:
    sc = MagicMock()
    sc.open_terminal_at = AsyncMock(
        return_value=ActionResult(success=True, summary="Konsole aberto em '/home/user'.")
    )
    tools, audit_logger = _build_aw_tools(sc)

    res = await tools.open_terminal_at("~")
    assert "Konsole aberto" in res
    sc.open_terminal_at.assert_awaited_once_with("~")
    kwargs = audit_logger.record_audit.call_args.kwargs
    assert kwargs["action_type"] == "open_terminal"
    assert kwargs["success"] is True


@pytest.mark.asyncio
async def test_open_terminal_at_rejects_empty_path() -> None:
    sc = MagicMock()
    sc.open_terminal_at = AsyncMock()
    tools, audit_logger = _build_aw_tools(sc)

    res = await tools.open_terminal_at("")
    assert res.startswith("Erro")
    sc.open_terminal_at.assert_not_called()
    audit_logger.record_audit.assert_not_called()


@pytest.mark.asyncio
async def test_check_network_online() -> None:
    sc = MagicMock()
    sc.check_network_status = AsyncMock(
        return_value=NetworkStatus(online=True, latency_ms=15)
    )
    tools, audit_logger = _build_aw_tools(sc)

    res = await tools.check_network()
    assert "Online" in res
    assert "15" in res
    kwargs = audit_logger.record_audit.call_args.kwargs
    assert kwargs["action_type"] == "check_network"
    assert kwargs["success"] is True


@pytest.mark.asyncio
async def test_check_network_offline() -> None:
    sc = MagicMock()
    sc.check_network_status = AsyncMock(
        return_value=NetworkStatus(online=False, latency_ms=None)
    )
    tools, audit_logger = _build_aw_tools(sc)

    res = await tools.check_network()
    assert "Offline" in res
    kwargs = audit_logger.record_audit.call_args.kwargs
    assert kwargs["action_type"] == "check_network"
    assert kwargs["success"] is False


@pytest.mark.asyncio
async def test_get_system_status_with_battery() -> None:
    sc = MagicMock()
    sc.get_battery_status = AsyncMock(
        return_value=BatteryStatus(percent=78, charging=True)
    )
    sc.get_system_resources = AsyncMock(
        return_value=SystemResources(mem_percent=61.5, load_avg_1min=1.2)
    )
    tools, audit_logger = _build_aw_tools(sc)

    res = await tools.get_system_status()
    assert "78%" in res
    assert "carregando" in res
    assert "61.5%" in res
    assert "1.2" in res
    kwargs = audit_logger.record_audit.call_args.kwargs
    assert kwargs["action_type"] == "get_system_status"
    assert kwargs["success"] is True


@pytest.mark.asyncio
async def test_get_system_status_no_battery() -> None:
    sc = MagicMock()
    sc.get_battery_status = AsyncMock(return_value=None)
    sc.get_system_resources = AsyncMock(
        return_value=SystemResources(mem_percent=42.0, load_avg_1min=0.8)
    )
    tools, _ = _build_aw_tools(sc)

    res = await tools.get_system_status()
    assert "sem bateria" in res
    assert "42.0%" in res


@pytest.mark.asyncio
async def test_get_system_status_discharging() -> None:
    sc = MagicMock()
    sc.get_battery_status = AsyncMock(
        return_value=BatteryStatus(percent=15, charging=False)
    )
    sc.get_system_resources = AsyncMock(
        return_value=SystemResources(mem_percent=50.0, load_avg_1min=1.0)
    )
    tools, _ = _build_aw_tools(sc)

    res = await tools.get_system_status()
    assert "15%" in res
    assert "na bateria" in res


# --- get_weather (Open-Meteo via httpx mock) ----------------------------


def _mock_httpx_responses(*responses: object) -> MagicMock:
    """Monta AsyncClient mock que retorna `responses` em sequência nos .get(...).

    Cada item em `responses` pode ser:
    - MagicMock (com .raise_for_status e .json prontos)
    - Exception (lançada quando o .get for chamado)
    """
    client_instance = MagicMock()
    client_instance.get = AsyncMock(side_effect=list(responses))
    ctx_manager = MagicMock()
    ctx_manager.__aenter__ = AsyncMock(return_value=client_instance)
    ctx_manager.__aexit__ = AsyncMock(return_value=None)
    return ctx_manager


def _ok_response(payload: dict[str, object]) -> MagicMock:
    resp = MagicMock()
    resp.raise_for_status = MagicMock()
    resp.json = MagicMock(return_value=payload)
    return resp


@pytest.mark.asyncio
async def test_get_weather_happy_path_explicit_city() -> None:
    geo = _ok_response({
        "results": [{
            "latitude": -23.5,
            "longitude": -46.6,
            "name": "São Paulo",
            "country": "Brasil",
        }]
    })
    forecast = _ok_response({
        "current_weather": {"temperature": 17.4, "windspeed": 9.7}
    })

    sc = MagicMock()
    memory = MagicMock()
    memory.get_facts = AsyncMock(return_value=[])
    tools, audit_logger = _build_aw_tools(sc, memory)

    mock_client = _mock_httpx_responses(geo, forecast)
    with patch("aether.cognition.tools.httpx.AsyncClient", return_value=mock_client):
        res = await tools.get_weather("São Paulo")

    assert "São Paulo" in res
    assert "Brasil" in res
    assert "17.4" in res
    kwargs = audit_logger.record_audit.call_args.kwargs
    assert kwargs["action_type"] == "get_weather"
    assert kwargs["target"] == "São Paulo"
    assert kwargs["success"] is True


@pytest.mark.asyncio
async def test_get_weather_falls_back_to_user_city_fact() -> None:
    geo = _ok_response({
        "results": [{
            "latitude": -25.4,
            "longitude": -49.3,
            "name": "Curitiba",
            "country": "Brasil",
        }]
    })
    forecast = _ok_response({
        "current_weather": {"temperature": 18.0, "windspeed": 4.3}
    })

    sc = MagicMock()
    memory = MagicMock()
    memory.get_facts = AsyncMock(return_value=[
        Fact(key="user_city", value="Curitiba", category="profile",
             created_at=0, updated_at=0),
    ])
    tools, _ = _build_aw_tools(sc, memory)

    mock_client = _mock_httpx_responses(geo, forecast)
    with patch("aether.cognition.tools.httpx.AsyncClient", return_value=mock_client):
        res = await tools.get_weather()  # sem city explícito

    assert "Curitiba" in res
    assert "18.0" in res


@pytest.mark.asyncio
async def test_get_weather_no_city_no_fact_returns_instruction() -> None:
    sc = MagicMock()
    memory = MagicMock()
    memory.get_facts = AsyncMock(return_value=[])  # sem user_city
    tools, audit_logger = _build_aw_tools(sc, memory)

    # NÃO patcha httpx — esse caminho deve sair antes de qualquer rede.
    res = await tools.get_weather()
    assert "Não sei sua cidade" in res
    audit_logger.record_audit.assert_not_called()


@pytest.mark.asyncio
async def test_get_weather_city_not_found_returns_friendly() -> None:
    geo = _ok_response({"results": []})  # geocoding vazio

    sc = MagicMock()
    memory = MagicMock()
    memory.get_facts = AsyncMock(return_value=[])
    tools, audit_logger = _build_aw_tools(sc, memory)

    with patch("aether.cognition.tools.httpx.AsyncClient", return_value=_mock_httpx_responses(geo)):
        res = await tools.get_weather("XyZpDQ123")

    assert "Não consegui localizar" in res
    # success=True porque a chamada HTTP teve sucesso; só não achou cidade.
    kwargs = audit_logger.record_audit.call_args.kwargs
    assert kwargs["action_type"] == "get_weather"


@pytest.mark.asyncio
async def test_get_weather_request_error_returns_friendly() -> None:
    sc = MagicMock()
    memory = MagicMock()
    memory.get_facts = AsyncMock(return_value=[])
    tools, audit_logger = _build_aw_tools(sc, memory)

    err = httpx.RequestError("connection refused")

    with patch("aether.cognition.tools.httpx.AsyncClient", return_value=_mock_httpx_responses(err)):
        res = await tools.get_weather("São Paulo")

    assert "não consegui consultar" in res.lower()
    kwargs = audit_logger.record_audit.call_args.kwargs
    assert kwargs["action_type"] == "get_weather"
    assert kwargs["success"] is False


@pytest.mark.asyncio
async def test_get_weather_http_status_error_returns_friendly() -> None:
    bad_resp = MagicMock()
    bad_resp.raise_for_status = MagicMock(
        side_effect=httpx.HTTPStatusError("503", request=MagicMock(), response=MagicMock())
    )
    bad_resp.json = MagicMock(return_value={})

    sc = MagicMock()
    memory = MagicMock()
    memory.get_facts = AsyncMock(return_value=[])
    tools, audit_logger = _build_aw_tools(sc, memory)

    mock_client = _mock_httpx_responses(bad_resp)
    with patch("aether.cognition.tools.httpx.AsyncClient", return_value=mock_client):
        res = await tools.get_weather("São Paulo")

    assert "não consegui consultar" in res.lower()
    kwargs = audit_logger.record_audit.call_args.kwargs
    assert kwargs["success"] is False
