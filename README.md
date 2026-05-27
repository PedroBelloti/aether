# Aether

Assistente virtual local com persona feminina pra Fedora KDE Plasma.

> **Status:** Fase 0 / Slice 2 concluído (System Control + Tool Use). Texto puro via Gemini 2.5 Flash + CLI TypeScript, com Gemini disparando ações no SO via tool calling. Voz (Gemini Live Audio) entra na Fase 1.

Documentação:
- [`ARCHITECTURE.md`](./ARCHITECTURE.md) — fonte da verdade da arquitetura (17 seções)
- [`CLAUDE.md`](./CLAUDE.md) — briefing operacional pro Claude Code

## Setup

```bash
bash scripts/install.sh   # cria venv backend + instala frontend + copia .env.example
```

Edite `.env` com sua `GOOGLE_API_KEY` (necessário a partir do Slice 1).

## Dev

```bash
bash scripts/dev.sh       # sobe backend + frontend juntos
```

Backend isolado:
```bash
cd backend && uv run python -m aether.main
```

Frontend isolado (com backend já no ar):
```bash
cd frontend && pnpm dev
```

## Status por slice

- [x] **Slice 0 — Walking Skeleton** — backend Python + frontend TS conversando via Socket.IO, resposta hardcoded
- [x] **Slice 1 — Cognition (Gemini) + Identity básica** — Orchestrator + Persona + LLMClient (Gemini 2.5 Flash) + Memory append-only
- [x] **Slice 2 — System Control + Tool Use** — SystemControl (D-Bus/wmctrl/kioclient5) + tool calling Gemini (open/close app, urls, janelas, desktops) + AuditLogger
- [ ] Slice 3 — Intent Router N1 + N2
- [ ] Slice 4 — Memory completa
- [ ] Slice 5 — Polish + N3 + Telemetry

## Stack

Backend Python 3.11+ (FastAPI + python-socketio + pydantic + structlog + google-genai + aiosqlite), frontend TypeScript strict (socket.io-client + zod), SQLite local, comunicação Socket.IO.

Inspirado em [ADA V2](https://github.com/nazirlouis/ada_v2).
