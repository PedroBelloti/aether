# Aether Frontend (CLI Fase 0)

CLI TypeScript pra conversar com o backend da Aether. **Cliente burro:** só I/O + Socket.IO.

## Requisitos

- Node 20+
- pnpm

## Setup

```bash
pnpm install
```

## Rodar

Com o backend de pé (`cd backend && uv run python -m aether.main`):

```bash
pnpm dev
```

Digite mensagens, use `:help` pra ver comandos locais, `:exit` pra sair.

## Variáveis de ambiente

- `BACKEND_HOST` — default `127.0.0.1`
- `BACKEND_PORT` — default `8765`

## Type check

```bash
pnpm typecheck
```
