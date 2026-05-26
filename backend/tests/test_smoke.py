"""Smoke tests do Slice 0.

Garante que:
- A app ASGI é construída sem erro.
- O endpoint /health responde.
- Um cliente Socket.IO conecta e recebe "Aether ouvindo." pra `user:message`.
"""

from __future__ import annotations

import asyncio
from typing import Any

import httpx
import pytest
import socketio
import uvicorn

from aether.server import build_asgi_app


def test_app_builds() -> None:
    app = build_asgi_app()
    assert app is not None


# Set global pra reter referência das tasks de servidor sem que sejam coletadas.
_SERVER_TASKS: set[asyncio.Task[None]] = set()


async def _run_server(app: Any, host: str, port: int) -> uvicorn.Server:
    config = uvicorn.Config(app, host=host, port=port, log_config=None, access_log=False)
    server = uvicorn.Server(config)
    task = asyncio.create_task(server.serve())
    _SERVER_TASKS.add(task)
    task.add_done_callback(_SERVER_TASKS.discard)
    # Espera o uvicorn iniciar o listener.
    for _ in range(50):
        if server.started:
            return server
        await asyncio.sleep(0.05)
    raise RuntimeError("uvicorn não iniciou a tempo")


async def test_health_endpoint() -> None:
    app = build_asgi_app()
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
    app = build_asgi_app()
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
        assert received[0]["text"] == "Aether ouvindo."
        assert received[0]["register"] == "technical"
    finally:
        if client.connected:
            await client.disconnect()
        server.should_exit = True
        await asyncio.sleep(0.1)


@pytest.mark.parametrize("bad_payload", [{}, {"text": ""}, {"foo": "bar"}])
async def test_socketio_invalid_payload_returns_error(bad_payload: dict[str, Any]) -> None:
    app = build_asgi_app()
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
