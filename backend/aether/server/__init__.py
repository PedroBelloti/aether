"""Camada de servidor — FastAPI + Socket.IO. Ver ARCHITECTURE seção 6.1."""

from aether.server.app import build_asgi_app

__all__ = ["build_asgi_app"]
