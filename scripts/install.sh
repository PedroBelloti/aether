#!/usr/bin/env bash
# scripts/install.sh — setup inicial do Aether (backend + frontend).
#
# Idempotente: pode rodar várias vezes sem efeito colateral.

set -euo pipefail

# Raiz do projeto = diretório pai deste script.
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

# Cores básicas (sem tput pra não depender de TERM).
BOLD=$'\033[1m'; DIM=$'\033[2m'; RED=$'\033[31m'; GREEN=$'\033[32m'; RESET=$'\033[0m'

log()  { printf "%s==>%s %s\n" "$BOLD" "$RESET" "$*"; }
info() { printf "%s   %s%s\n" "$DIM" "$*" "$RESET"; }
ok()   { printf "%s   ✓ %s%s\n" "$GREEN" "$*" "$RESET"; }
die()  { printf "%s   ✗ %s%s\n" "$RED" "$*" "$RESET" >&2; exit 1; }

# ---------------------------------------------------------------------------
# 1. Verifica toolchain
# ---------------------------------------------------------------------------
log "Verificando toolchain"

command -v uv >/dev/null 2>&1 || die "uv não encontrado. Instale com: curl -LsSf https://astral.sh/uv/install.sh | sh"
ok "uv $(uv --version | awk '{print $2}')"

command -v pnpm >/dev/null 2>&1 || die "pnpm não encontrado. Instale com: npm i -g pnpm"
ok "pnpm $(pnpm --version)"

NODE_MAJOR="$(node --version | sed 's/^v\([0-9]*\).*/\1/')"
[[ "$NODE_MAJOR" -ge 20 ]] || die "Node $NODE_MAJOR detectado; precisa de 20+."
ok "node $(node --version)"

# ---------------------------------------------------------------------------
# 2. .env
# ---------------------------------------------------------------------------
log "Configurando .env"

NEW_ENV=0
if [[ ! -f "$ROOT/.env" ]]; then
  cp "$ROOT/.env.example" "$ROOT/.env"
  NEW_ENV=1
  ok "criado .env a partir de .env.example"
else
  info ".env já existe — mantido"
fi

# Checa se GOOGLE_API_KEY foi efetivamente preenchida. O backend mata o boot
# com ConfigError se ela faltar, então sinalizamos cedo aqui também.
KEY_LINE="$(grep -E '^GOOGLE_API_KEY=' "$ROOT/.env" 2>/dev/null || true)"
KEY_VALUE="${KEY_LINE#GOOGLE_API_KEY=}"
KEY_VALUE="${KEY_VALUE//\"/}"
KEY_MISSING=0
if [[ -z "$KEY_VALUE" || "$KEY_VALUE" == "API_KEY_HERE" ]]; then
  KEY_MISSING=1
fi

# ---------------------------------------------------------------------------
# 3. Backend
# ---------------------------------------------------------------------------
log "Instalando backend (uv sync)"
( cd "$ROOT/backend" && uv sync )
ok "backend pronto"

# Browser do Web Agent (Fase 3). Idempotente; ~150MB no primeiro download
# (fica em ~/.cache/ms-playwright). Só o Chromium — não baixamos firefox/webkit.
log "Instalando browser do Playwright (Web Agent — Chromium)"
( cd "$ROOT/backend" && uv run playwright install chromium )
ok "Chromium do Playwright pronto"

# ---------------------------------------------------------------------------
# 4. Frontend
# ---------------------------------------------------------------------------
log "Instalando frontend (pnpm install)"
( cd "$ROOT/frontend" && pnpm install )
ok "frontend pronto"

# ---------------------------------------------------------------------------
# Fim
# ---------------------------------------------------------------------------
printf "\n%sInstall concluído.%s\n" "$GREEN" "$RESET"

if [[ "$KEY_MISSING" -eq 1 ]]; then
  printf "\n%s>>> AÇÃO NECESSÁRIA <<<%s\n" "$BOLD" "$RESET"
  printf "GOOGLE_API_KEY ainda não está setada em .env.\n"
  printf "1. Pegue uma chave grátis em: %shttps://aistudio.google.com/apikey%s\n" "$BOLD" "$RESET"
  printf "2. Edite %s%s/.env%s e cole no campo GOOGLE_API_KEY=...\n" "$BOLD" "$ROOT" "$RESET"
  printf "3. Rode: %sbash scripts/dev.sh%s\n\n" "$BOLD" "$RESET"
elif [[ "$NEW_ENV" -eq 1 ]]; then
  printf "%s   ✓ GOOGLE_API_KEY parece preenchida%s\n" "$GREEN" "$RESET"
  printf "Pronto pra rodar: %sbash scripts/dev.sh%s\n" "$BOLD" "$RESET"
else
  printf "Suba os dois com: %sbash scripts/dev.sh%s\n" "$BOLD" "$RESET"
fi
