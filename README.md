# Aether

Assistente virtual local com persona feminina pra Fedora KDE Plasma.

> **Status:** Fase 0 / Slice 0 em andamento (Walking Skeleton). Apenas modo `development` (Claude API + CLI texto). Gemini Live e voz entram na Fase 1.

Documentação:
- [`ARCHITECTURE.md`](./ARCHITECTURE.md) — fonte da verdade da arquitetura (17 seções)
- [`CLAUDE.md`](./CLAUDE.md) — briefing operacional pro Claude Code

## Setup

```bash
bash scripts/install.sh   # cria venv backend + instala frontend + copia .env.example
```

Edite `.env` com sua `ANTHROPIC_API_KEY` (necessário a partir do Slice 1).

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

- [x] **Slice 0 — Walking Skeleton (em andamento)** — backend Python + frontend TS conversando via Socket.IO, resposta hardcoded
- [ ] Slice 1 — Cognition (Claude) + Identity básica
- [ ] Slice 2 — System Control + Tool Use
- [ ] Slice 3 — Intent Router N1 + N2
- [ ] Slice 4 — Memory completa + Modos
- [ ] Slice 5 — Polish + N3 + Telemetry

## Stack

Backend Python 3.11+ (FastAPI + python-socketio + pydantic + structlog), frontend TypeScript strict (socket.io-client + zod), SQLite local, comunicação Socket.IO.

Inspirado em [ADA V2](https://github.com/nazirlouis/ada_v2).
