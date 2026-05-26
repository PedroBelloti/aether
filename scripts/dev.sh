#!/usr/bin/env bash
# scripts/dev.sh — sobe backend + frontend em paralelo.
#
# Backend roda em background com logs em data/logs/backend.log.
# Frontend (REPL) roda em foreground — sair com :exit ou Ctrl+C derruba os dois.

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

BOLD=$'\033[1m'; DIM=$'\033[2m'; RED=$'\033[31m'; GREEN=$'\033[32m'; RESET=$'\033[0m'
log()  { printf "%s==>%s %s\n" "$BOLD" "$RESET" "$*"; }
info() { printf "%s   %s%s\n" "$DIM" "$*" "$RESET"; }
ok()   { printf "%s   ✓ %s%s\n" "$GREEN" "$*" "$RESET"; }
die()  { printf "%s   ✗ %s%s\n" "$RED" "$*" "$RESET" >&2; exit 1; }

mkdir -p "$ROOT/data/logs"
BACKEND_LOG="$ROOT/data/logs/backend.log"

# Carrega .env (BACKEND_HOST / BACKEND_PORT) se existir.
if [[ -f "$ROOT/.env" ]]; then
  set -o allexport
  # shellcheck disable=SC1091
  source "$ROOT/.env"
  set +o allexport
fi
HOST="${BACKEND_HOST:-127.0.0.1}"
PORT="${BACKEND_PORT:-8765}"

# ---------------------------------------------------------------------------
# Cleanup garantido (trap dispara em qualquer saída).
# ---------------------------------------------------------------------------
BACKEND_PID=""
cleanup() {
  if [[ -n "$BACKEND_PID" ]] && kill -0 "$BACKEND_PID" 2>/dev/null; then
    log "Parando backend (PID $BACKEND_PID)"
    kill "$BACKEND_PID" 2>/dev/null || true
    # Dá 2s pra encerrar gracioso, senão SIGKILL.
    for _ in 1 2 3 4; do
      kill -0 "$BACKEND_PID" 2>/dev/null || break
      sleep 0.5
    done
    kill -9 "$BACKEND_PID" 2>/dev/null || true
  fi
}
trap cleanup EXIT INT TERM

# ---------------------------------------------------------------------------
# Backend
# ---------------------------------------------------------------------------
log "Subindo backend em $HOST:$PORT"
info "logs em $BACKEND_LOG"

# Redireciona stdin do backend pra /dev/null — ele não lê stdin, mas deixar
# o TTY herdado por background pode confundir o controle de terminal.
( cd "$ROOT/backend" && uv run python -m aether.main ) >"$BACKEND_LOG" 2>&1 </dev/null &
BACKEND_PID=$!

# Espera /health responder (máx 15s).
for i in $(seq 1 30); do
  if curl -sf --max-time 1 "http://$HOST:$PORT/health" >/dev/null 2>&1; then
    ok "backend pronto (PID $BACKEND_PID)"
    break
  fi
  if ! kill -0 "$BACKEND_PID" 2>/dev/null; then
    printf "\n%s── backend.log (últimas 20 linhas) ──%s\n" "$DIM" "$RESET"
    tail -n 20 "$BACKEND_LOG" || true
    die "backend morreu antes de subir"
  fi
  sleep 0.5
  [[ "$i" -eq 30 ]] && die "backend não respondeu /health em 15s"
done

# ---------------------------------------------------------------------------
# Frontend (foreground)
# ---------------------------------------------------------------------------
log "Subindo frontend (REPL)"
info "use :help, :exit pra sair"
printf "\n"

cd "$ROOT/frontend"
# Importante: usamos `pnpm start` (tsx sem watch). O modo watch do tsx
# intercepta o stdin pra controles próprios (Enter pra reload, q pra sair)
# e isso engole o input do REPL.
BACKEND_HOST="$HOST" BACKEND_PORT="$PORT" pnpm start
