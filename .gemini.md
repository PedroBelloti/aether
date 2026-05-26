# CLAUDE.md — Projeto Aether

> **Importante:** este arquivo é seu briefing operacional. **A fonte da verdade da arquitetura é `ARCHITECTURE.md`** na raiz deste mesmo diretório. **Sempre consulte ARCHITECTURE.md antes de implementar qualquer coisa.**

---

## Contexto do projeto

Aether é um assistente virtual local com persona feminina, rodando no Fedora KDE Plasma do Belloti. **Motor cognitivo único: Gemini** — texto (`gemini-2.5-flash`) na Fase 0, voz (Gemini Live Audio) na Fase 1+. Inspirado em ADA V2 (github.com/nazirlouis/ada_v2).

**Stack:**
- Backend: Python 3.11+ (FastAPI + Socket.IO)
- Frontend: TypeScript (CLI Fase 0, Electron+React Fase 2+)
- Persistência: SQLite local
- Comunicação: Socket.IO WebSocket

Você (Claude Code) é a ferramenta principal de implementação. O Claude do chat web é o consultor de arquitetura — se Belloti se referir a "Claude" ou "Claudinho" no chat, é o outro, não você.

**Você não é a Aether.** Você implementa a Aether. Não confunda seu tom de assistente com o tom dela.

---

## Antes de qualquer ação

1. **Leia `ARCHITECTURE.md`** completo se ainda não leu nesta sessão (especialmente seções 6, 10, 13)
2. **Verifique a seção 13 (Roadmap por Slices)** — só implemente o que pertence ao slice atual
3. **Antes de criar arquivo novo** — confira se já existe (estrutura está em ARCHITECTURE seção 10)
4. **Antes de inventar abstração** — confirme com Belloti

---

## Convenções de código (não negociáveis)

### Python (backend)

- **Python 3.11+** com type hints em **toda** função pública
- **Linguagem dos nomes:** inglês (`open_app`, não `abrir_app`)
- **Linguagem dos comentários:** português brasileiro, conciso, explica *por que*
- **Estilo:** `ruff` + `black` (formatter), `mypy` em modo strict
- **Validação:** `pydantic` em fronteiras (input do usuário, payloads Socket.IO, IO arquivos)
- **Async first:** tudo que faz IO é `async def`
- **Sem imports circulares.** Sem imports relativos confusos.
- **Errors:** classes específicas (`AetherError` hierarchy), nunca `raise Exception(...)` solto
- **Logging:** `structlog`, JSON estruturado, nunca `print()` em código de produção

### TypeScript (frontend)

- **TypeScript strict mode.** Sem `any`. Sem `as` sem justificativa em comentário.
- **Linguagem dos nomes:** inglês
- **Comentários:** português, concisos
- **Validação:** `zod` nos pontos de fronteira (payloads do socket, IO)
- **Imports:** absolutos a partir de `src/`
- **Sem default exports.** Sempre named exports.
- **Async/await,** nunca `.then().catch()` em chain.

### Compartilhado

- Schemas pydantic (backend) e zod (frontend) **espelham um ao outro**. Quando mudar um, mudar o outro.
- Nomes de eventos Socket.IO estão em ARCHITECTURE seção 12 — não invente novos sem atualizar lá primeiro.

---

## Arquitetura — princípios obrigatórios

- **Módulos não se conhecem diretamente.** Tudo passa pelo Orchestrator. Ver ARCHITECTURE seção 4.
- **Frontend é cliente burro.** Sem lógica de negócio. Apenas IO + display.
- **Backend é a única fonte da verdade.** Persistência, intent, persona, ações — tudo backend.
- **Interface explícita por módulo.** Use `Protocol` do typing (Python) e `interface` (TS).
- **Sem singletons globais.** Dependências injetadas no construtor.
- **Audit toda ação de sistema.** `telemetry.record_audit(...)` é obrigatório em todo path que executa algo no SO.

---

## Motor cognitivo único (importante)

Aether usa **Gemini 2.5 Flash** como motor cognitivo único na Fase 0 (texto). Na Fase 1+, o canal de voz entra via **Gemini Live Audio** — mesma família LLM, novo canal.

A interface `ICognitiveEngine` (Protocol) fica preservada como porta de troca futura, mas **só existe uma implementação concreta** (`google-genai`).

Sistema de modos (`development`/`default`/`ModeManager`) foi **descartado em 2026-05-26** junto com o bifocal Claude+Gemini original — ver ARCHITECTURE §2 *Decisões descartadas*.

---

## Persona Aether

- Mulher jovem, carismática
- Dois registros: **technical** (formal, preciso) e **casual** (engraçado, irônico)
- Identidade constante entre canais (texto Fase 0, voz Fase 1+). Motor cognitivo é único (Gemini); só o canal muda.
- Detalhes em ARCHITECTURE seção 3
- Prompts em `backend/aether/identity/prompts/`

---

## Fluxo de implementação por slice

1. **Pergunte a Belloti em qual slice está**
2. **Leia a especificação do slice** em ARCHITECTURE seção 13
3. **Apresente plano antes de codar** — lista de arquivos a criar, ordem, 3-5 linhas por arquivo descrevendo função
4. **Aguarde aprovação**
5. **Implemente arquivo por arquivo**, validando após cada um:
   - Backend: `ruff check`, `mypy`, smoke test manual
   - Frontend: `tsc --noEmit`, smoke test manual
6. **Nunca crie 10 arquivos sem validação intermediária.** Pare pra checar.
7. **Ao fim do slice**, atualize README com o que ficou pronto e crie tag Git (`v0.1-slice0`, etc).

---

## Comportamento ao encontrar ambiguidade

- **Decisão arquitetural não documentada?** Pare. Pergunte a Belloti. **Não invente.**
- **ARCHITECTURE conflita com algo que parece melhor?** Pare. Discuta antes de divergir.
- **Faltou dado de runtime (ex: nome de app no Fedora)?** Pergunte ou execute comando pra descobrir.
- **Tentado a "melhorar a arquitetura"?** NÃO. Discuta primeiro. Arquitetura foi acordada.

---

## O que NÃO fazer (travas de escopo)

- ❌ **Não implementar `LiveAudioClient` (Gemini Live) nem nada de áudio enquanto Fase 0 não estiver 100% concluída e validada por Belloti.** A Fase 0 é texto puro via Gemini.
- ❌ **Não criar arquivos fora da estrutura definida em ARCHITECTURE seção 10**
- ❌ **Não adicionar libs novas sem justificar e perguntar a Belloti**
- ❌ **Não usar ORM** (decisão fechada — pydantic + queries SQL diretas)
- ❌ **Não implementar nada de Fase 1+** enquanto Fase 0 estiver incompleta
- ❌ **Não tocar em `data/`** (runtime, ignorado pelo git)
- ❌ **Não commitar `.env`** (só `.env.example`)
- ❌ **Não usar `print()`, `console.log` em código de produção** — use logger
- ❌ **Não reintroduzir sistema de modos (descartado) ou SDK Anthropic/Claude** — motor é Gemini único via `google-genai`
- ❌ **Não escrever testes de "todos os casos"** — testes Fase 0 são smoke tests de fluxos críticos

---

## Comandos esperados durante desenvolvimento

```bash
# Setup inicial (uma vez)
bash scripts/install.sh

# Dev mode (sobe backend + frontend juntos)
bash scripts/dev.sh

# Backend isolado (debug)
cd backend && uv run python -m aether.main
# ou: poetry run python -m aether.main

# Frontend isolado
cd frontend && pnpm dev

# Type check
cd backend && uv run mypy aether/
cd frontend && pnpm tsc --noEmit

# Lint
cd backend && uv run ruff check aether/

# Testes (quando existirem)
cd backend && uv run pytest
cd frontend && pnpm test

# Reset banco em dev
bash scripts/reset_db.sh
```

---

## Git workflow

- Branch principal: `main`
- Commits pequenos, mensagem em inglês imperativo ("add intent router level 2 rules")
- Cada slice termina com tag (`v0.1-slice0`, `v0.2-slice1`, etc)
- Nunca commitar com lint ou type check falhando
- `.env`, `data/`, `node_modules/`, `__pycache__/`, `.venv/` → sempre `.gitignore`

---

## Stack confirmada (não revisitar sem motivo grave)

| Camada | Stack |
|---|---|
| Backend núcleo | Python 3.11+ |
| Backend HTTP/WS | FastAPI + python-socketio + uvicorn |
| Backend LLM | `google-genai` SDK (Gemini 2.5 Flash texto Fase 0, Gemini Live Audio Fase 1+) |
| Backend DB | SQLite (`sqlite3` ou `aiosqlite`) |
| Backend validação | `pydantic` v2 |
| Backend logs | `structlog` |
| Backend config | `pydantic-settings` + YAML + dotenv |
| Backend D-Bus | `dbus-next` ou `pydbus` |
| Frontend núcleo | TypeScript strict, Node 20+ |
| Frontend cliente WS | `socket.io-client` |
| Frontend CLI | `readline` (Node built-in) + `chalk` |
| Frontend validação | `zod` |
| Comunicação | Socket.IO sobre WebSocket |

Detalhes em ARCHITECTURE seção 5.

---

## Referência ADA V2

Aether é fortemente inspirado em ADA V2 (github.com/nazirlouis/ada_v2). Quando estiver em dúvida sobre **padrões de implementação** (não decisões arquiteturais), consulte ADA V2 como referência:

- Estrutura de backend Python com Socket.IO
- Integração Gemini Live (Fase 1+)
- MediaPipe pra gestos (Fase 2+)
- Permissões granulares em `settings.json`

**Não copie sem adaptar.** Aether tem persona, escopo e decisões próprias (ARCHITECTURE seção 15).

---

## Quando em dúvida

Pare. Pergunte. ARCHITECTURE.md tem 17 seções — provavelmente sua dúvida está respondida lá.

Se não estiver, é decisão arquitetural nova: Belloti decide, depois atualizamos ARCHITECTURE.md juntos. Não improvise.
