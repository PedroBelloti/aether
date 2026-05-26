"""Hierarquia de exceções da Aether.

Toda exceção custom herda de `AetherError`. Nunca usar `raise Exception(...)` direto.
"""

from __future__ import annotations


class AetherError(Exception):
    """Exceção raiz de todo erro originado dentro da Aether."""

    code: str = "aether.unknown"

    def __init__(self, message: str, *, code: str | None = None) -> None:
        super().__init__(message)
        if code is not None:
            self.code = code


class ConfigError(AetherError):
    """Configuração inválida ou ausente."""

    code = "aether.config.invalid"


class ServerError(AetherError):
    """Falha no servidor HTTP/WS."""

    code = "aether.server.error"


class InvalidPayloadError(AetherError):
    """Payload recebido do frontend não passou na validação."""

    code = "aether.payload.invalid"


class PersistenceError(AetherError):
    """Falha em operação de persistência (SQLite, IO de arquivos)."""

    code = "aether.persistence.error"
