# Aether

Assistente virtual local com persona feminina pra Fedora KDE Plasma. Texto via CLI no Slice atual, voz (Gemini Live) na Fase 1+.

> **Status:** Fase 0 + bundle v0.7.0 (Ambient Awareness). Intent Router de 3 níveis (N1 local + N2 regex + N3 LLM classifier), memória persistente (facts + FTS5), telemetria estruturada, contexto temporal injetado no prompt, e o Gemini agora tem 4 tools de leitura do ambiente: terminal posicionado, ping de rede, status de hardware/bateria, clima via Open-Meteo. Tudo single-engine Gemini.

Documentação:
- [`ARCHITECTURE.md`](./ARCHITECTURE.md) — fonte da verdade da arquitetura (17 seções)
- [`CLAUDE.md`](./CLAUDE.md) — briefing operacional pro Claude Code

## Setup

Pré-requisitos: **Python 3.11+**, **Node 20+**, **uv** ([astral.sh/uv](https://astral.sh/uv/install.sh)), **pnpm** (`npm i -g pnpm`).

```bash
bash scripts/install.sh
```

O `install.sh` cria `.env` a partir de `.env.example`, instala backend (uv sync) e frontend (pnpm install). Ele detecta se `GOOGLE_API_KEY` está vazia e imprime instruções pra preencher.

Pegue uma chave Gemini grátis em https://aistudio.google.com/apikey e cole no `.env`:

```bash
GOOGLE_API_KEY=sua_chave_aqui
```

## Dev

```bash
bash scripts/dev.sh
```

Sobe backend e frontend juntos. Backend escuta em `127.0.0.1:8765`; o CLI conecta via Socket.IO.

Isolado, pra debug:

```bash
cd backend && uv run python -m aether.main   # só backend
cd frontend && pnpm dev                      # só CLI (precisa do backend rodando)
```

## Comandos do CLI

Tudo que começa com `:` é interceptado localmente (N1 do Intent Router) ou roteado pro backend via `system:query`. O resto vai como mensagem normal pra Aether.

| Comando | O que faz |
|---|---|
| `:help` | Lista todos os comandos disponíveis |
| `:clear` | Limpa a tela |
| `:exit` | Encerra a sessão (Ctrl+C também serve) |
| `:facts` | Lista fatos memorizados sobre você, agrupados por categoria |
| `:recall <query>` | Busca FTS5 em conversas passadas; snippet vem com highlight em rosa |
| `:metrics` | Agregado de counters/timings desde o primeiro turno |
| `:audit recent` | 10 últimas ações executadas no SO (open_app, switch_desktop, remember_fact, etc) |

Conversa normal:
- `abre firefox` → atalho instantâneo via N2 (zero tokens)
- `agora va para o desktop 2` → atalho instantâneo via N2 (PT-BR coloquial coberto)
- `quero um app pra notas` → N3 (Gemini Flash Lite) classifica como `open_app` se confidence ≥ 0.7
- `explica REST` → escala pro Gemini full com tools + facts no system prompt
- `que horas são?` → responde direto do bloco "Contexto de Execução Atual" no prompt (zero tool calling)
- `como tá o tempo?` → Gemini chama `get_weather` com fact `user_city` resolvido automaticamente
- `tá pesado aqui?` / `qual a bateria?` → `get_system_status` lê `/sys` e `/proc`
- `abre terminal no projeto aether` (com fact `aether_path=~/code/aether`) → `open_terminal_at(...)` posiciona o Konsole

## Arquitetura em uma frase

Backend Python (FastAPI + Socket.IO + SQLite) orquestra Identity + Cognition (Gemini) + Memory + SystemControl + IntentRouter; frontend TypeScript é CLI burro que só faz I/O e renderização.

Detalhes em [`ARCHITECTURE.md`](./ARCHITECTURE.md). Resumo das camadas:

```
CLI TS (readline)  ──Socket.IO──▶  FastAPI + Socket.IO
                                          │
                                   ┌──────┴──────┐
                                   │ Orchestrator │
                                   └┬────┬───┬───┬┘
                                    │    │   │   │
                              ┌─────▼┐ ┌─▼─┐ ▼ ┌─▼────┐
                              │Intent│ │Cog│ │ │System│
                              │Rtr   │ │ni │ │ │Ctl   │
                              │N1/N2/│ │tn │ │ │D-Bus │
                              │N3    │ │   │ │ │wmctrl│
                              └──────┘ └───┘ │ └──────┘
                                          ┌──▼────┐
                                          │Memory │  SQLite
                                          │+ FTS5 │  episodes/facts/
                                          └───────┘  audit_log/metrics
```

## Status por slice

- [x] **Slice 0 — Walking Skeleton** — backend Python + frontend TS conversando via Socket.IO, resposta hardcoded
- [x] **Slice 1 — Cognition (Gemini) + Identity básica** — Orchestrator + Persona + LLMClient (Gemini 2.5 Flash) + Memory append-only
- [x] **Slice 2 — System Control + Tool Use** — SystemControl (D-Bus/wmctrl/kioclient5) + tool calling Gemini (open/close app, urls, janelas, desktops) + AuditLogger
- [x] **Slice 3 — Intent Router N1 + N2** — 6 regras de pattern matching + LRU cache + dispatch direto no SystemControl com zero tokens
- [x] **Slice 4 — Memory completa** — `facts` + `episodes_fts` (FTS5) + seed de profile + `remember_fact`/`forget_fact` no Gemini + facts no system prompt + `:facts`/`:recall <q>` no CLI
- [x] **Slice 5 — Polish + N3 + Telemetry** — Intent Router N3 (Gemini Flash Lite via JSON estruturado) + tabela `metrics` (counter/timing/summary) + `audit.fetch_recent()` + `:metrics`/`:audit recent` + timeout Gemini configurável + emit defensivo no Socket.IO + install.sh guiado
- [x] **v0.6.1 — Patch contexto temporal** — bloco "Contexto de Execução Atual" no system prompt com horário PT-BR + OS + display server; Gemini responde tempo sem tool calling
- [x] **v0.7.0 — Ambient Awareness** — migration 004; 4 tools novas (`open_terminal_at`, `check_network`, `get_system_status`, `get_weather`); `_handle_network_offline` intercepta `LLMClientTimeout` e responde local; SystemControl lê `/sys/class/power_supply/BAT*`, `/proc/loadavg`, `/proc/meminfo`, socket TCP DNS

Fase 0 + Ambient Awareness fechados. Fases seguintes (voz, câmera, web agent) em [ARCHITECTURE seção 14](./ARCHITECTURE.md).

## Troubleshooting

**`GOOGLE_API_KEY ausente em .env`** — preencha a chave; veja seção Setup. O `install.sh` faz esse check pra você.

**`sqlite3.OperationalError: no such module: fts5`** — o SQLite do sistema não tem FTS5 compilado. No Fedora: `sudo dnf install sqlite` da versão default já vem com FTS5; em distros minimalistas, recompile com `--enable-fts5`.

**`timeout aguardando system:query_result`** — backend não respondeu o `:facts`/`:recall`/`:metrics` em 5s. Cheque os logs do backend (rede ruim, SQLite travado).

**`aether.cognition.timeout`** — Gemini não respondeu em `GEMINI_TIMEOUT_SECONDS` (default 30s). Aumente no `.env` ou cheque conectividade.

**Aether não está abrindo apps via N2** — confirma que o app responde a `kioclient5` (Fedora KDE). Pra usar via N3 (LLM), eleva o threshold ou inspeciona logs com `LOG_LEVEL=debug`.

**Reset do banco em dev:** apague `data/aether.db` (recriado no próximo boot via migrations).

## Stack

Backend Python 3.11+ (FastAPI + python-socketio + pydantic + structlog + google-genai + aiosqlite), frontend TypeScript strict (socket.io-client + zod + chalk), SQLite local com FTS5, comunicação Socket.IO.

Inspirado em [ADA V2](https://github.com/nazirlouis/ada_v2).
