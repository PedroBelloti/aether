#!/usr/bin/env python3
"""PoC de discovery da Fase 3 (Web Agent) — valida Playwright na máquina do Belloti.

NÃO faz parte do backend. Roda isolado, sem tocar no pyproject:

    cd backend && uv run --with playwright python ../scripts/web_agent_poc.py
    # (uma vez) baixa o Chromium bundled:
    cd backend && uv run --with playwright python -m playwright install chromium

O que este PoC responde (os desconhecidos reais da Fase 3):
  1. O Chromium bundled do Playwright sobe HEADED na sessão Wayland+XWayland do KDE?
  2. Dá pra navegar + extrair conteúdo (título, texto) de forma confiável?
  3. Dá pra preencher um formulário e enviar? (alvo sem efeito colateral: httpbin)
  4. Quanto custa em latência cada passo (subir browser, navegar, preencher)?

Headed por padrão (pra Belloti VER a janela subir). HEADLESS=1 roda invisível.
Alvo do form é httpbin.org/forms/post — submete pra própria httpbin e ela ecoa
de volta o que recebeu; zero efeito no mundo real.
"""

from __future__ import annotations

import asyncio
import os
import time

from playwright.async_api import async_playwright

HEADLESS = os.environ.get("HEADLESS", "0") == "1"

# Form de demonstração da httpbin: campos nomeados, POST que só ecoa o payload.
FORM_URL = "https://httpbin.org/forms/post"


def _ms(start: float) -> int:
    """Milissegundos decorridos desde `start`."""
    return int((time.perf_counter() - start) * 1000)


def _step(label: str, ok: bool, detail: str = "") -> None:
    mark = "✅" if ok else "❌"
    print(f"{mark} {label}{(' — ' + detail) if detail else ''}")


async def run() -> None:
    print(f"\n=== Web Agent PoC (Fase 3) · headless={HEADLESS} ===\n")
    t_total = time.perf_counter()

    async with async_playwright() as p:
        # 1. Subir o browser ----------------------------------------------
        t = time.perf_counter()
        browser = await p.chromium.launch(headless=HEADLESS)
        launch_ms = _ms(t)
        version = browser.version
        _step("Chromium subiu", True, f"v{version}, {launch_ms} ms")

        context = await browser.new_context()
        page = await context.new_page()

        # 2. Navegar + extrair --------------------------------------------
        t = time.perf_counter()
        await page.goto("https://example.com", wait_until="domcontentloaded")
        nav_ms = _ms(t)
        title = await page.title()
        h1 = (await page.locator("h1").first.text_content()) or ""
        ok_nav = "Example" in title
        _step("Navegou + extraiu", ok_nav, f"title={title!r} h1={h1.strip()!r} ({nav_ms} ms)")

        # 3. Preencher + enviar form (sem efeito colateral) ---------------
        t = time.perf_counter()
        await page.goto(FORM_URL, wait_until="domcontentloaded")
        # Campos do form padrão da httpbin: custname, custtel, custemail, comments.
        await page.fill('input[name="custname"]', "Aether PoC")
        await page.fill('input[name="custtel"]', "41999999999")
        await page.fill('input[name="custemail"]', "aether@example.com")
        await page.fill('textarea[name="comments"]', "discovery fase 3 — preenchimento automatizado")
        await page.click('button')  # submit
        await page.wait_for_load_state("domcontentloaded")
        fill_ms = _ms(t)
        # httpbin ecoa o POST como JSON; confirma que o que digitamos chegou.
        body = await page.locator("body").text_content() or ""
        ok_form = "Aether PoC" in body and "aether@example.com" in body
        _step("Preencheu + enviou form", ok_form, f"echo confere={ok_form} ({fill_ms} ms)")

        # 4. (opcional) screenshot pra inspeção visual --------------------
        shot = os.path.join(os.path.dirname(__file__), "web_agent_poc_shot.png")
        await page.screenshot(path=shot)
        _step("Screenshot salvo", True, shot)

        # Em headed, segura 3s pra Belloti ver antes de fechar.
        if not HEADLESS:
            await asyncio.sleep(3)

        await context.close()
        await browser.close()

    print(f"\n=== Total: {_ms(t_total)} ms ===\n")


if __name__ == "__main__":
    asyncio.run(run())
