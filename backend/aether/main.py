"""Entry point do backend: carrega config, sobe uvicorn com o app ASGI.

Uso: `uv run python -m aether.main`
"""

from __future__ import annotations

import uvicorn

from aether.server import build_asgi_app
from aether.shared.config import get_settings
from aether.telemetry import get_logger, setup_logging


def main() -> None:
    settings = get_settings()
    setup_logging(settings.log_level)

    logger = get_logger(__name__)
    logger.info(
        "backend_starting",
        host=settings.backend_host,
        port=settings.backend_port,
        log_level=settings.log_level,
    )

    app = build_asgi_app()

    # `log_config=None` deixa o structlog cuidar dos logs sem o uvicorn reconfigurar.
    uvicorn.run(
        app,
        host=settings.backend_host,
        port=settings.backend_port,
        log_config=None,
        access_log=False,
    )


if __name__ == "__main__":
    main()
