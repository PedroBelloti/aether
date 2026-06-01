#!/usr/bin/env python3
"""Smoke do Slice 3.0 — exercita o PlaywrightWebAgent real (não o PoC cru).

    cd backend && uv run python ../scripts/web_agent_smoke.py
    # headless: HEADLESS=1 uv run python ../scripts/web_agent_smoke.py

Valida navigate → extract → fill(submit) → aclose contra httpbin.org/forms/post
(eco, zero efeito colateral). Imprime ✅/❌ por passo.
"""

from __future__ import annotations

import asyncio
import os

from aether.web_agent import PlaywrightWebAgent

HEADLESS = os.environ.get("HEADLESS", "0") == "1"
FORM_URL = "https://httpbin.org/forms/post"


def _step(label: str, res: object) -> None:
    ok = getattr(res, "success", False)
    summary = getattr(res, "summary", str(res))
    print(f"{'✅' if ok else '❌'} {label} — {summary}")


async def run() -> None:
    print(f"\n=== Web Agent smoke (Slice 3.0) · headless={HEADLESS} ===\n")
    agent = PlaywrightWebAgent(headless=HEADLESS, idle_timeout_seconds=60.0)
    try:
        _step("navigate(example.com)", await agent.navigate("example.com"))
        extracted = await agent.extract("título e parágrafo principal")
        _step("extract", extracted)

        _step("navigate(httpbin form)", await agent.navigate(FORM_URL))
        fill_res = await agent.fill(
            {
                "custname": "Aether Smoke",
                "custtel": "41999999999",
                "custemail": "aether@example.com",
                "comments": "slice 3.0 — módulo real",
            },
            submit=True,
        )
        _step("fill+submit", fill_res)

        echo = await agent.extract("eco do POST")
        ok_echo = echo.content is not None and "Aether Smoke" in echo.content
        print(f"{'✅' if ok_echo else '❌'} echo confere — eco contém o nome enviado={ok_echo}")
    finally:
        await agent.aclose()
        print("\n✅ aclose ok\n")


if __name__ == "__main__":
    asyncio.run(run())
