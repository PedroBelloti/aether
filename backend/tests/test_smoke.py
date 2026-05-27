"""Smoke tests do servidor (Slice 1).

Usa um `FakeOrchestrator` pra não depender da Gemini API nos testes. Garante que:
- A app ASGI é construída com um orchestrator injetado.
- O endpoint /health responde.
- Um cliente Socket.IO conecta e recebe a resposta retornada pelo orchestrator.
- Payloads inválidos disparam `system:error`.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from typing import Any

import httpx
import pytest
import socketio
import uvicorn

from aether.memory.models import Episode, Fact
from aether.server import build_asgi_app
from aether.shared.types import AetherResponse
from aether.telemetry import AuditEntry, AuditLogger, MetricsLogger, MetricSummary


class FakeOrchestrator:
    """Orchestrator de teste — retorna texto determinístico, sem tocar Gemini ou SQLite."""

    def __init__(self, response_text: str = "ok") -> None:
        self._response_text = response_text

    async def handle_user_message(
        self,
        text: str,
        session_id: str,
        on_status_change: Callable[[str], Awaitable[None]] | None = None,
    ) -> AetherResponse:
        # Eco simples — o teste assegura que o backend chegou até aqui.
        return AetherResponse(text=f"{self._response_text}: {text}", register_="technical")


class FakeMemory:
    """IMemory stub — retorna listas vazias; suficiente pros smoke tests do server."""

    async def get_facts(self, categories: list[str] | None = None) -> list[Fact]:
        return []

    async def set_fact(self, key: str, value: str, category: str) -> None:
        return None

    async def remove_fact(self, key: str) -> None:
        return None

    async def ensure_seed(self) -> None:
        return None

    async def record_episode(self, episode: Episode) -> None:
        return None

    async def get_recent_episodes(self, n: int) -> list[Episode]:
        return []

    async def search_episodes(self, query: str, limit: int) -> list[Episode]:
        return []


class FakeMetricsLogger(MetricsLogger):
    """Sobrescreve __init__ pra não exigir SqliteStore — não persiste nada."""

    def __init__(self) -> None:
        pass

    async def increment(
        self, name: str, value: float = 1.0, tags: dict[str, str] | None = None
    ) -> None:
        return None

    async def timing(
        self, name: str, value_ms: float, tags: dict[str, str] | None = None
    ) -> None:
        return None

    async def fetch_summary(
        self, since_ms: int | None = None
    ) -> list[MetricSummary]:
        return []


class FakeAuditLogger(AuditLogger):
    """Idem `FakeMetricsLogger` — stub que não toca SQLite."""

    def __init__(self) -> None:
        pass

    async def record_audit(self, **_kw: object) -> None:  # type: ignore[override]
        return None

    async def fetch_recent(self, limit: int = 10) -> list[AuditEntry]:
        return []


def test_app_builds() -> None:
    app = build_asgi_app(FakeOrchestrator(), FakeMemory(), FakeMetricsLogger(), FakeAuditLogger())
    assert app is not None


# Set global pra reter referência das tasks de servidor sem que sejam coletadas.
_SERVER_TASKS: set[asyncio.Task[None]] = set()


async def _run_server(app: Any, host: str, port: int) -> uvicorn.Server:
    config = uvicorn.Config(app, host=host, port=port, log_config=None, access_log=False)
    server = uvicorn.Server(config)
    task = asyncio.create_task(server.serve())
    _SERVER_TASKS.add(task)
    task.add_done_callback(_SERVER_TASKS.discard)
    for _ in range(50):
        if server.started:
            return server
        await asyncio.sleep(0.05)
    raise RuntimeError("uvicorn não iniciou a tempo")


async def test_health_endpoint() -> None:
    app = build_asgi_app(FakeOrchestrator(), FakeMemory(), FakeMetricsLogger(), FakeAuditLogger())
    host, port = "127.0.0.1", 8771
    server = await _run_server(app, host, port)
    try:
        async with httpx.AsyncClient(base_url=f"http://{host}:{port}") as client:
            resp = await client.get("/health")
            assert resp.status_code == 200
            body = resp.json()
            assert body["status"] == "ok"
    finally:
        server.should_exit = True
        await asyncio.sleep(0.1)


async def test_socketio_user_message_roundtrip() -> None:
    app = build_asgi_app(
        FakeOrchestrator(response_text="pong"),
        FakeMemory(),
        FakeMetricsLogger(),
        FakeAuditLogger(),
    )
    host, port = "127.0.0.1", 8772
    server = await _run_server(app, host, port)

    client = socketio.AsyncClient()
    received: list[dict[str, Any]] = []

    @client.on("aether:response")
    async def on_response(data: dict[str, Any]) -> None:
        received.append(data)

    try:
        await client.connect(f"http://{host}:{port}", socketio_path="/socket.io")
        await client.emit("user:message", {"text": "oi"})

        for _ in range(50):
            if received:
                break
            await asyncio.sleep(0.05)

        assert received, "nenhuma resposta recebida"
        assert received[0]["text"] == "pong: oi"
        assert received[0]["register"] == "technical"
    finally:
        if client.connected:
            await client.disconnect()
        server.should_exit = True
        await asyncio.sleep(0.1)


@pytest.mark.parametrize("bad_payload", [{}, {"text": ""}, {"foo": "bar"}])
async def test_socketio_invalid_payload_returns_error(bad_payload: dict[str, Any]) -> None:
    app = build_asgi_app(FakeOrchestrator(), FakeMemory(), FakeMetricsLogger(), FakeAuditLogger())
    host, port = "127.0.0.1", 8773
    server = await _run_server(app, host, port)

    client = socketio.AsyncClient()
    errors: list[dict[str, Any]] = []

    @client.on("system:error")
    async def on_error(data: dict[str, Any]) -> None:
        errors.append(data)

    try:
        await client.connect(f"http://{host}:{port}", socketio_path="/socket.io")
        await client.emit("user:message", bad_payload)

        for _ in range(50):
            if errors:
                break
            await asyncio.sleep(0.05)

        assert errors, f"nenhum erro emitido pra payload {bad_payload!r}"
        assert errors[0]["code"] == "aether.payload.invalid"
    finally:
        if client.connected:
            await client.disconnect()
        server.should_exit = True
        await asyncio.sleep(0.1)
