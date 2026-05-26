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

if [[ ! -f "$ROOT/.env" ]]; then
  cp "$ROOT/.env.example" "$ROOT/.env"
  ok "criado .env a partir de .env.example (edite pra adicionar chaves)"
else
  info ".env já existe — mantido"
fi

# ---------------------------------------------------------------------------
# 3. Backend
# ---------------------------------------------------------------------------
log "Instalando backend (uv sync)"
( cd "$ROOT/backend" && uv sync )
ok "backend pronto"

# ---------------------------------------------------------------------------
# 4. Frontend
# ---------------------------------------------------------------------------
log "Instalando frontend (pnpm install)"
( cd "$ROOT/frontend" && pnpm install )
ok "frontend pronto"

# ---------------------------------------------------------------------------
# Fim
# ---------------------------------------------------------------------------
printf "\n%sInstall concluído.%s Suba os dois com: %sbash scripts/dev.sh%s\n" \
  "$GREEN" "$RESET" "$BOLD" "$RESET"
