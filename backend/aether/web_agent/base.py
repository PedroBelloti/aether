"""Interface do Web Agent (Fase 3) — navegação dirigida por LLM via Playwright.

Espelha o padrão de `system_control/base.py`: um `Protocol` como porta de troca
e um result model pydantic na fronteira. O concreto (`PlaywrightWebAgent`) dirige
um browser headed anônimo; as web tools (`cognition/tools.py`) chamam estes métodos
e gravam audit, igual fazem com o `SystemControl`.
"""

from __future__ import annotations

from typing import Protocol

from pydantic import BaseModel


class WebActionResult(BaseModel):
    """Resultado de uma ação no browser.

    `content` carrega texto extraído (só em `extract`); nas demais ações fica None.
    `url` é a URL corrente após a ação, útil pro Gemini saber onde está.
    """

    success: bool
    summary: str
    content: str | None = None
    url: str | None = None
    error: str | None = None


class IWebAgent(Protocol):
    async def navigate(self, url: str) -> WebActionResult:
        """Abre `url` numa page anônima (lazy: sobe o browser no primeiro uso)."""
        ...

    async def extract(self, query: str) -> WebActionResult:
        """Extrai texto da page corrente. `query` descreve o que interessa."""
        ...

    async def fill(self, fields: dict[str, str], submit: bool) -> WebActionResult:
        """Preenche campos (mapa seletor/label → valor). `submit=True` envia o form."""
        ...

    async def click(self, description: str) -> WebActionResult:
        """Clica num elemento descrito por texto/role (link, botão)."""
        ...

    async def aclose(self) -> None:
        """Fecha page/contexto/browser e encerra o Playwright. Idempotente."""
        ...
