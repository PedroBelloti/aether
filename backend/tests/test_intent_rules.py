"""Testes do Intent Router N2 (Slice 3).

Cobre:
- Os 10 cenários do E2E real rodado por Belloti em 2026-05-27 (incluindo
  os que motivaram o patch coloquial — `va para`, `foque na janela do`,
  `feche todas, menos as`).
- Cobertura paramétrica de cada uma das 6 regras Fase 0.
- Comportamento do router: normalização, cache, escalation.

Esses testes são determinísticos — não tocam Gemini nem SQLite nem D-Bus.
"""

from __future__ import annotations

import pytest

from aether.intent_router import (
    ALL_RULES,
    CloseAppAction,
    Escalate,
    FocusWindowAction,
    IntentRouter,
    ListWindowsAction,
    OpenAppAction,
    OpenUrlAction,
    ShortcutHit,
    SwitchDesktopAction,
)


@pytest.fixture
def router() -> IntentRouter:
    return IntentRouter(ALL_RULES)


# --- 10 cenários do E2E real (2026-05-27) -----------------------------


async def test_e2e_abre_google_com_open_url(router: IntentRouter) -> None:
    d = await router.classify("abre google.com")
    assert isinstance(d, ShortcutHit)
    assert isinstance(d.spec, OpenUrlAction)
    assert d.spec.url == "https://google.com"


async def test_e2e_agora_va_para_desktop_2(router: IntentRouter) -> None:
    d = await router.classify("agora va para o desktop 2")
    assert isinstance(d, ShortcutHit)
    assert isinstance(d.spec, SwitchDesktopAction)
    assert d.spec.n == 2


async def test_e2e_va_para_desktop_1(router: IntentRouter) -> None:
    d = await router.classify("va para o desktop 1")
    assert isinstance(d, ShortcutHit)
    assert isinstance(d.spec, SwitchDesktopAction)
    assert d.spec.n == 1


async def test_e2e_foque_na_janela_do_terminal_strips_filler(router: IntentRouter) -> None:
    d = await router.classify("foque na janela do terminal")
    assert isinstance(d, ShortcutHit)
    assert isinstance(d.spec, FocusWindowAction)
    assert d.spec.query.title_contains == "terminal"


async def test_e2e_foque_na_janela_do_google_strips_filler(router: IntentRouter) -> None:
    d = await router.classify("foque na janela do google")
    assert isinstance(d, ShortcutHit)
    assert isinstance(d.spec, FocusWindowAction)
    assert d.spec.query.title_contains == "google"


async def test_e2e_foque_o_google_simple(router: IntentRouter) -> None:
    d = await router.classify("foque o google")
    assert isinstance(d, ShortcutHit)
    assert isinstance(d.spec, FocusWindowAction)
    assert d.spec.query.title_contains == "google"


async def test_e2e_lista_as_janelas(router: IntentRouter) -> None:
    d = await router.classify("lista as janelas")
    assert isinstance(d, ShortcutHit)
    assert isinstance(d.spec, ListWindowsAction)


async def test_e2e_feche_todas_menos_konsole_escalates(router: IntentRouter) -> None:
    d = await router.classify("feche todas as janelas, menos as Konsole")
    assert isinstance(d, Escalate)


async def test_e2e_agora_abra_zen_no_site_escalates(router: IntentRouter) -> None:
    d = await router.classify("agora abra o zen no site do gemini")
    assert isinstance(d, Escalate)


async def test_e2e_open_app_simple(router: IntentRouter) -> None:
    # 10º caso do E2E — Belloti rodou `abre firefox` na primeira sessão e
    # esperamos atalho instantâneo.
    d = await router.classify("abre firefox")
    assert isinstance(d, ShortcutHit)
    assert isinstance(d.spec, OpenAppAction)
    assert d.spec.name == "firefox"


# --- Cobertura paramétrica das 6 regras -------------------------------


@pytest.mark.parametrize(
    ("text", "expected_name"),
    [
        ("abre firefox", "firefox"),
        ("abrir o krita", "krita"),
        ("inicia terminal", "terminal"),
        ("abra um navegador", "navegador"),
        ("abre visual studio code", "visual studio code"),
        ("agora abre firefox", "firefox"),
    ],
)
async def test_open_app_variants(router: IntentRouter, text: str, expected_name: str) -> None:
    d = await router.classify(text)
    assert isinstance(d, ShortcutHit), f"expected hit for {text!r}"
    assert isinstance(d.spec, OpenAppAction)
    assert d.spec.name == expected_name


@pytest.mark.parametrize(
    "text",
    [
        "abre todos os apps",
        "fecha tudo",
        "abre todas as abas",
    ],
)
async def test_open_close_composite_targets_escalate(router: IntentRouter, text: str) -> None:
    d = await router.classify(text)
    assert isinstance(d, Escalate), f"expected escalate for {text!r}"


@pytest.mark.parametrize(
    ("text", "expected_name"),
    [
        ("fecha firefox", "firefox"),
        ("encerra o spotify", "spotify"),
        ("mata krita", "krita"),
        ("feche o terminal", "terminal"),
    ],
)
async def test_close_app_variants(router: IntentRouter, text: str, expected_name: str) -> None:
    d = await router.classify(text)
    assert isinstance(d, ShortcutHit)
    assert isinstance(d.spec, CloseAppAction)
    assert d.spec.name == expected_name


@pytest.mark.parametrize(
    ("text", "expected_url"),
    [
        ("abre google.com", "https://google.com"),
        ("abrir https://github.com/foo", "https://github.com/foo"),
        ("abra example.co.uk/path", "https://example.co.uk/path"),
    ],
)
async def test_open_url_variants(router: IntentRouter, text: str, expected_url: str) -> None:
    d = await router.classify(text)
    assert isinstance(d, ShortcutHit)
    assert isinstance(d.spec, OpenUrlAction)
    assert d.spec.url == expected_url


@pytest.mark.parametrize(
    ("text", "expected_n"),
    [
        ("vai pra desktop 2", 2),
        ("desktop 3", 3),
        ("troca pra desktop 1", 1),
        ("va para o desktop 4", 4),
        ("vá para o desktop 5", 5),
        ("agora va para o desktop 6", 6),
        ("então vai pro desktop 7", 7),
        ("muda pra desktop 8", 8),
    ],
)
async def test_switch_desktop_variants(router: IntentRouter, text: str, expected_n: int) -> None:
    d = await router.classify(text)
    assert isinstance(d, ShortcutHit), f"expected hit for {text!r}"
    assert isinstance(d.spec, SwitchDesktopAction)
    assert d.spec.n == expected_n


@pytest.mark.parametrize(
    ("text", "expected_title"),
    [
        ("vai pro terminal", "terminal"),
        ("foca o firefox", "firefox"),
        ("foque na janela do google", "google"),
        ("foque na janela do terminal", "terminal"),
        ("foque em janela do editor", "editor"),
    ],
)
async def test_focus_window_variants(router: IntentRouter, text: str, expected_title: str) -> None:
    d = await router.classify(text)
    assert isinstance(d, ShortcutHit)
    assert isinstance(d.spec, FocusWindowAction)
    assert d.spec.query.title_contains == expected_title


async def test_focus_window_rejects_desktop_target(router: IntentRouter) -> None:
    # "vai pra desktop 2" deve cair em switch_desktop, não focus_window.
    d = await router.classify("vai pra desktop 2")
    assert isinstance(d, ShortcutHit)
    assert isinstance(d.spec, SwitchDesktopAction)


@pytest.mark.parametrize(
    "text",
    [
        "que janelas tao abertas",
        "quais janelas estão abertas",
        "lista janelas",
        "lista as janelas",
        "mostra as janelas abertas",
        "janelas abertas",
        "agora lista as janelas",
    ],
)
async def test_list_windows_variants(router: IntentRouter, text: str) -> None:
    d = await router.classify(text)
    assert isinstance(d, ShortcutHit), f"expected hit for {text!r}"
    assert isinstance(d.spec, ListWindowsAction)


# --- Comportamento do router ------------------------------------------


async def test_empty_input_escalates(router: IntentRouter) -> None:
    d = await router.classify("")
    assert isinstance(d, Escalate)
    assert d.reason == "empty_input"


async def test_only_punctuation_escalates(router: IntentRouter) -> None:
    # Pontuação terminal é stripada pela normalização; sobra string vazia.
    d = await router.classify("?!")
    assert isinstance(d, Escalate)


async def test_normalization_collapses_case_and_spaces(router: IntentRouter) -> None:
    a = await router.classify("abre firefox")
    b = await router.classify("  Abre   FIREFOX!!  ")
    assert isinstance(a, ShortcutHit)
    assert isinstance(b, ShortcutHit)
    assert isinstance(a.spec, OpenAppAction)
    assert isinstance(b.spec, OpenAppAction)
    assert a.spec.name == b.spec.name == "firefox"


async def test_cache_hit_on_repeat(router: IntentRouter) -> None:
    # Mesma entrada normalizada deve produzir mesma decisão sem efeito colateral.
    first = await router.classify("abre firefox")
    second = await router.classify("abre firefox")
    assert isinstance(first, ShortcutHit)
    assert isinstance(second, ShortcutHit)
    assert first.spec == second.spec


async def test_unknown_text_escalates(router: IntentRouter) -> None:
    d = await router.classify("explica REST pra mim")
    assert isinstance(d, Escalate)


async def test_register_normalization_does_not_match_below_threshold(router: IntentRouter) -> None:
    # Garante que entradas sem nenhuma regra disparada não cacheam um falso hit.
    d = await router.classify("oi tudo bem com você")
    assert isinstance(d, Escalate)
