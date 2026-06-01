"""PlaywrightWebAgent: implementação concreta de IWebAgent.

Mantém um browser Chromium anônimo (sem perfil logado) vivo entre ações de uma
mesma tarefa e o fecha por inatividade. Headed por default — Belloti acompanha a
navegação pela janela (via XWayland no KDE Wayland; ver discovery §14).

Concorrência: um `asyncio.Lock` serializa as ações e o fechamento, então o timer
de idle nunca corta o browser no meio de um goto/click. Cada ação reagenda o timer.
"""

from __future__ import annotations

import asyncio

from playwright.async_api import (
    Browser,
    BrowserContext,
    Locator,
    Page,
    Playwright,
    async_playwright,
)
from playwright.async_api import (
    Error as PlaywrightError,
)

from aether.telemetry import get_logger
from aether.web_agent.base import WebActionResult

logger = get_logger(__name__)

# Timeout padrão por operação no browser (goto, fill, click). Rede ruim não trava
# o turno indefinidamente — vira WebActionResult(success=False).
_OP_TIMEOUT_MS = 15_000
# Texto extraído é truncado: o Gemini não precisa da página inteira e tokens custam.
_EXTRACT_MAX_CHARS = 4_000


class PlaywrightWebAgent:
    """Dirige um Chromium anônimo headed via Playwright (lazy + idle close)."""

    def __init__(self, *, headless: bool = False, idle_timeout_seconds: float = 300.0) -> None:
        self._headless = headless
        self._idle_timeout = idle_timeout_seconds
        self._pw: Playwright | None = None
        self._browser: Browser | None = None
        self._context: BrowserContext | None = None
        self._page: Page | None = None
        # Serializa ações + close; idle timer respeita o mesmo lock.
        self._lock = asyncio.Lock()
        self._idle_task: asyncio.Task[None] | None = None
        self._closed = False

    # --- ciclo de vida ----------------------------------------------------

    async def _ensure_page(self) -> Page:
        """Sobe browser/contexto/page se ainda não existirem (ou caíram)."""
        if self._pw is None:
            self._pw = await async_playwright().start()
        if self._browser is None or not self._browser.is_connected():
            self._browser = await self._pw.chromium.launch(headless=self._headless)
            self._context = None
            self._page = None
        if self._context is None:
            # Contexto fresco e anônimo — sem reusar perfil/cookies do Belloti.
            self._context = await self._browser.new_context()
        if self._page is None or self._page.is_closed():
            self._page = await self._context.new_page()
            self._page.set_default_timeout(_OP_TIMEOUT_MS)
        return self._page

    def _reset_idle(self) -> None:
        """(Re)agenda o fechamento por inatividade. Chamado ao fim de cada ação."""
        if self._idle_task is not None and not self._idle_task.done():
            self._idle_task.cancel()
        self._idle_task = asyncio.create_task(self._idle_close(), name="web-agent-idle")

    async def _idle_close(self) -> None:
        try:
            await asyncio.sleep(self._idle_timeout)
        except asyncio.CancelledError:
            return
        async with self._lock:
            await self._teardown_browser()
            logger.info("web_agent_idle_closed")

    async def _teardown_browser(self) -> None:
        """Fecha page/contexto/browser, mantendo o Playwright vivo pra relançar."""
        for closer in (self._page, self._context, self._browser):
            if closer is None:
                continue
            try:
                await closer.close()
            except PlaywrightError as exc:
                logger.debug("web_agent_close_partial", error=str(exc))
        self._page = None
        self._context = None
        self._browser = None

    async def aclose(self) -> None:
        """Encerra tudo, incluindo o Playwright. Idempotente (chamado no lifespan)."""
        async with self._lock:
            if self._closed:
                return
            self._closed = True
            if self._idle_task is not None and not self._idle_task.done():
                self._idle_task.cancel()
            await self._teardown_browser()
            if self._pw is not None:
                try:
                    await self._pw.stop()
                except PlaywrightError as exc:
                    logger.debug("web_agent_pw_stop_failed", error=str(exc))
                self._pw = None
        logger.info("web_agent_closed")

    # --- ações ------------------------------------------------------------

    async def navigate(self, url: str) -> WebActionResult:
        target = url if "://" in url else f"https://{url}"
        async with self._lock:
            try:
                page = await self._ensure_page()
                await page.goto(target, wait_until="domcontentloaded")
                title = await page.title()
                return WebActionResult(
                    success=True,
                    summary=f"Abri {page.url} (título: {title!r}).",
                    url=page.url,
                )
            except PlaywrightError as exc:
                return _fail(f"Não consegui abrir {target}", exc)
            finally:
                self._reset_idle()

    async def extract(self, query: str) -> WebActionResult:
        async with self._lock:
            if self._page is None or self._page.is_closed():
                return WebActionResult(
                    success=False,
                    summary="Nenhuma página aberta — navegue primeiro com web_navigate.",
                    error="no_page",
                )
            try:
                page = self._page
                text = (await page.locator("body").inner_text()) or ""
                clipped = text.strip()[:_EXTRACT_MAX_CHARS]
                return WebActionResult(
                    success=True,
                    summary=f"Texto extraído ({len(clipped)} chars) para: {query!r}.",
                    content=clipped,
                    url=page.url,
                )
            except PlaywrightError as exc:
                return _fail("Falha ao extrair conteúdo da página", exc)
            finally:
                self._reset_idle()

    async def fill(self, fields: dict[str, str], submit: bool) -> WebActionResult:
        async with self._lock:
            if self._page is None or self._page.is_closed():
                return WebActionResult(
                    success=False,
                    summary="Nenhuma página aberta — navegue primeiro com web_navigate.",
                    error="no_page",
                )
            page = self._page
            try:
                filled: list[str] = []
                last: Locator | None = None
                for key, value in fields.items():
                    located = await self._locate_input(page, key)
                    if located is None:
                        return WebActionResult(
                            success=False,
                            summary=f"Não achei o campo {key!r} na página.",
                            error="field_not_found",
                            url=page.url,
                        )
                    await located.fill(value)
                    filled.append(key)
                    last = located
                if submit and last is not None:
                    await self._submit(last)
                    await page.wait_for_load_state("domcontentloaded")
                action = "preenchi e enviei" if submit else "preenchi"
                return WebActionResult(
                    success=True,
                    summary=f"{action.capitalize()} os campos: {', '.join(filled)}.",
                    url=page.url,
                )
            except PlaywrightError as exc:
                return _fail("Falha ao preencher o formulário", exc)
            finally:
                self._reset_idle()

    async def click(self, description: str) -> WebActionResult:
        async with self._lock:
            if self._page is None or self._page.is_closed():
                return WebActionResult(
                    success=False,
                    summary="Nenhuma página aberta — navegue primeiro com web_navigate.",
                    error="no_page",
                )
            page = self._page
            try:
                target = await self._locate_clickable(page, description)
                if target is None:
                    return WebActionResult(
                        success=False,
                        summary=f"Não achei nada clicável com {description!r}.",
                        error="element_not_found",
                        url=page.url,
                    )
                await target.click()
                await page.wait_for_load_state("domcontentloaded")
                return WebActionResult(
                    success=True,
                    summary=f"Cliquei em {description!r}. Agora em {page.url}.",
                    url=page.url,
                )
            except PlaywrightError as exc:
                return _fail(f"Falha ao clicar em {description!r}", exc)
            finally:
                self._reset_idle()

    # --- localização de elementos ----------------------------------------

    async def _locate_input(self, page: Page, key: str) -> Locator | None:
        """Tenta casar `key` como seletor CSS, depois por label/placeholder/name."""
        candidates = [
            page.locator(key),
            page.get_by_label(key),
            page.get_by_placeholder(key),
            page.locator(f'[name="{key}"]'),
        ]
        for loc in candidates:
            try:
                if await loc.count() > 0:
                    return loc.first
            except PlaywrightError:
                continue
        return None

    async def _locate_clickable(self, page: Page, description: str) -> Locator | None:
        """Procura botão/link por nome acessível, com fallback pra texto visível."""
        candidates = [
            page.get_by_role("button", name=description),
            page.get_by_role("link", name=description),
            page.get_by_text(description, exact=False),
        ]
        for loc in candidates:
            try:
                if await loc.count() > 0:
                    return loc.first
            except PlaywrightError:
                continue
        return None

    async def _submit(self, field: Locator) -> None:
        """Envia o form que CONTÉM o campo preenchido (escopo seguro), ou Enter.

        Evita clicar num `<button>` aleatório da página (fatal em SPAs como o
        YouTube): procura o form ancestral do campo e clica o submit DELE, ou o
        submete programaticamente. Sem form (barra de busca solta em SPA),
        pressiona Enter no próprio campo.
        """
        form = field.locator("xpath=ancestor::form[1]")
        if await form.count() > 0:
            # `button:not([type="button"])` cobre <button> sem type (default submit).
            btn = form.locator(
                'button[type="submit"], input[type="submit"], button:not([type="button"])'
            )
            if await btn.count() > 0:
                await btn.first.click()
            else:
                await form.first.evaluate(
                    "f => (f.requestSubmit ? f.requestSubmit() : f.submit())"
                )
            return
        await field.press("Enter")


def _fail(prefix: str, exc: PlaywrightError) -> WebActionResult:
    """Monta um WebActionResult de erro amigável a partir de uma falha do Playwright."""
    detail = str(exc).splitlines()[0] if str(exc) else exc.__class__.__name__
    logger.warning("web_agent_action_failed", prefix=prefix, error=detail)
    return WebActionResult(success=False, summary=f"{prefix}: {detail}", error=detail)
