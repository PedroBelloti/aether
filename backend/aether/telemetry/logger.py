"""Configuração de logs estruturados via structlog.

- `setup_logging(level)` configura o renderer (console legível em debug, JSON caso contrário).
- `get_logger(name)` devolve um logger pronto.

Nunca usar `print()` em código de produção. Sempre passar pelo logger.
"""

from __future__ import annotations

import logging
import sys
from typing import Any, cast

import structlog
from structlog.typing import Processor

from aether.shared.config import LogLevel


def _level_to_int(level: LogLevel) -> int:
    return cast(int, getattr(logging, level.upper()))


def setup_logging(level: LogLevel = "info") -> None:
    """Configura structlog globalmente. Idempotente."""
    log_level = _level_to_int(level)

    shared_processors: list[Processor] = [
        structlog.contextvars.merge_contextvars,
        structlog.processors.add_log_level,
        structlog.processors.TimeStamper(fmt="iso", utc=True),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
    ]

    # Em debug usamos renderer colorido pro terminal; caso contrário JSON estruturado.
    renderer: Processor
    if log_level <= logging.DEBUG:
        renderer = structlog.dev.ConsoleRenderer(colors=sys.stderr.isatty())
    else:
        renderer = structlog.processors.JSONRenderer()

    structlog.configure(
        processors=[*shared_processors, renderer],
        wrapper_class=structlog.make_filtering_bound_logger(log_level),
        logger_factory=structlog.PrintLoggerFactory(file=sys.stderr),
        cache_logger_on_first_use=True,
    )


def get_logger(name: str | None = None, **initial_values: Any) -> structlog.stdlib.BoundLogger:
    """Retorna um logger estruturado. Aceita contexto inicial via kwargs."""
    logger = cast(structlog.stdlib.BoundLogger, structlog.get_logger(name))
    if initial_values:
        logger = logger.bind(**initial_values)
    return logger
