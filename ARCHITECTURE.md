# PROJETO AETHER — Arquitetura Operacional

> **Versão:** 1.1 (motor único Gemini — bifocal descartado)
> **Data:** 2026-05-26
> **Status:** Aprovado, pronto pra implementação Fase 0
> **Substitui:** v1.0 (bifocal Claude+Gemini, abandonado por custo da Claude API)

---

## ÍNDICE

1. [Visão Geral](#1-visão-geral)
2. [Fundação — Decisões Imutáveis](#2-fundação--decisões-imutáveis)
3. [Persona Aether](#3-persona-aether)
4. [Arquitetura em Camadas](#4-arquitetura-em-camadas)
5. [Stack Técnica](#5-stack-técnica)
6. [Módulos — Especificação](#6-módulos--especificação)
7. [Sistema de Modos Bifocal](#7-sistema-de-modos-bifocal)
8. [Intent Router — 3 Níveis](#8-intent-router--3-níveis)
9. [Fluxos Canônicos](#9-fluxos-canônicos)
10. [Estrutura de Pastas](#10-estrutura-de-pastas)
11. [Schema de Dados](#11-schema-de-dados)
12. [Protocolo Frontend ↔ Backend](#12-protocolo-frontend--backend)
13. [Roadmap por Slices (Fase 0)](#13-roadmap-por-slices-fase-0)
14. [Roadmap de Fases (Pós-Fase 0)](#14-roadmap-de-fases-pós-fase-0)
15. [Referência ADA V2 — O que adotamos](#15-referência-ada-v2--o-que-adotamos)
16. [Decisões Pendentes](#16-decisões-pendentes)
17. [Glossário](#17-glossário)

---

## 1. Visão Geral

**Aether** é um assistente virtual local com persona feminina, rodando no Fedora KDE Plasma do Belloti. Sua função é manipular o sistema operacional de forma performática e produtiva, e eventualmente operar via voz, câmera e gestos.

**Inspiração funcional:** ADA V2 (github.com/nazirlouis/ada_v2) — projeto open source que resolveu o problema de latência em assistentes de voz adotando Gemini Native Audio em vez de pipeline Whisper+LLM+TTS.

### Motor cognitivo

Aether usa **Gemini 2.5 Flash** (texto) como único motor cognitivo na Fase 0. Na Fase 1+, o canal de voz entra via **Gemini Live Audio** (mesma família, mantendo coerência LLM end-to-end).

A interface `ICognitiveEngine` (Protocol) fica preservada como porta de troca futura, mas existe apenas uma implementação concreta. A persona Aether é **única em todos os canais** (texto Fase 0, voz Fase 1+); só o canal muda.

### Fase 0 (escopo atual)

- Texto puro via Gemini 2.5 Flash + CLI TypeScript
- Voz (Gemini Live Audio) entra apenas na Fase 1
- Fase 0 prova: persona, memória, controle de sistema, intent routing
- Walking Skeleton em 6 slices

### Visão de longo prazo

1. **Modo default operacional** (Fase 1) — Gemini Live Audio, voz em tempo real, interrupções fluidas
2. **Câmera e gestos** (Fase 2) — MediaPipe, "Minority Report UI"
3. **Web agent** (Fase 3) — Playwright, automação de browser
4. **Smart home** (Fase 4) — IoT via Home Assistant ou similar
5. **Refatoração pra microsserviços** quando o monolítico modular cobrar preço

---

## 2. Fundação — Decisões Imutáveis

Decisões cravadas. Não revisitar sem motivo grave.

| Eixo | Decisão | Racional |
|---|---|---|
| **Nome** | Aether | Quinto elemento, substância invisível entre estrelas |
| **Persona** | Mulher jovem, carismática, dois registros | Decisão de produto |
| **Arquitetura** | Modular monolítico (Caminho 2) com fronteira clara backend/frontend | Velocidade de entrega + extração futura |
| **Linguagem backend (núcleo)** | Python 3.11+ | Alinhado com ADA V2, ecossistema de IA/áudio/visão |
| **Linguagem frontend (cliente)** | TypeScript | Domínio do Belloti, futuro Electron |
| **Motor cognitivo** | Gemini 2.5 Flash (texto Fase 0) → Gemini Live Audio (voz Fase 1+) | Custo viável e mesma família LLM end-to-end |
| **Persistência** | SQLite local | Zero setup, suficiente pra escala pessoal, FTS5 nativo |
| **Comunicação backend↔frontend** | WebSocket (Socket.IO) | Bidirecional, real-time, padrão ADA V2 |
| **Interface Fase 0** | CLI TypeScript | Sem ambição de UI até validar comportamento |
| **Local do projeto** | `~/.aether/` | Convenção de dotdir |
| **Sistema alvo** | Fedora KDE Plasma | Plataforma do Belloti |
| **Versionamento** | Git desde dia 1, GitHub privado | Backup + histórico |
| **Estratégia de implementação** | Walking Skeleton (Slices 0-5) | Entrega cedo, refina por slices verticais |
| **Ferramenta de implementação** | Claude Code direto no Fedora | Velocidade + acesso real ao filesystem |

### Decisões descartadas (registradas pra evitar revisita)

- ~~Pipeline Whisper+Piper para voz~~ — descartado por latência alta. Gemini Live cobre.
- ~~Núcleo em TypeScript~~ — descartado em favor de Python pra alinhar com SDK Gemini Live e ecossistema de IA.
- ~~Persona "Claudinho"~~ — substituída por "Aether", persona feminina jovem.
- ~~Motor cognitivo bifocal Claude+Gemini~~ — descartado em 2026-05-26 por inviabilidade de custo da Claude API. Gemini cobre texto agora e voz na Fase 1+, mantendo coerência de família. Interface `ICognitiveEngine` preservada pra adições futuras.
- ~~Sistema de modos (`development`/`default`) com `ModeManager`~~ — descartado junto com o bifocal: perdeu razão de existir (era a chave da troca de motor). Registros tonais (`technical`/`casual`) continuam — são da persona, ortogonais.

---

## 3. Persona Aether

### Identidade

Mulher jovem, carismática, simpática e educada. Uma única pessoa com **dois registros tonais** ativados por contexto.

**Identidade é constante entre canais.** O motor cognitivo é único (Gemini); só o canal muda (texto Fase 0, voz Fase 1+). Aether é a mesma pessoa em qualquer canal.

### Registros

**Registro TÉCNICO** — projetos, trabalho, código, raciocínio complexo
- Formal, precisa, focada
- Linguagem técnica direta
- Respostas estruturadas
- Default em texto (Fase 0)

**Registro CASUAL** — tarefas triviais, comandos rápidos, conversa leve
- Engraçada, irônica, simpática
- Respostas curtas
- Variação natural ("Pronto", "Lá vai", "Aí está")
- Ativado por heurística/contexto (palavras curtas, tarefas triviais)

### Restrições da persona

- Não puxa saco
- Não pede desculpas em excesso
- Não usa entusiasmo performático
- Reconhece erro e segue

### Detecção do registro

Em texto (Fase 0): detector heurístico explícito (palavras-chave, contexto da sessão), default técnico.
Em voz (Fase 1+): Gemini Live gerencia naturalmente via system prompt único — não há detector separado.

---

## 4. Arquitetura em Camadas

```
┌─────────────────────────────────────────────────────────┐
│  FRONTEND (TypeScript)                                  │
│  CLI (Fase 0) → futuro Electron+React (Fase 2+)         │
└─────────────────────────────────────────────────────────┘
                          ↕  WebSocket (Socket.IO)
┌─────────────────────────────────────────────────────────┐
│  BACKEND (Python)                                       │
│                                                         │
│  ┌───────────────────────────────────────────────────┐  │
│  │  SERVER (FastAPI + Socket.IO)                     │  │
│  │  Endpoints WS, dispatcher de eventos              │  │
│  └────────────────────┬──────────────────────────────┘  │
│                       ▼                                 │
│  ┌───────────────────────────────────────────────────┐  │
│  │  ORCHESTRATOR                                     │  │
│  │  Roteador de intent + sessão                      │  │
│  └──┬──────────────┬──────────────┬───────────────┬──┘  │
│     │              │              │               │     │
│     ▼              ▼              ▼               ▼     │
│  ┌──────┐    ┌─────────┐    ┌─────────┐    ┌─────────┐ │
│  │COGNI-│    │ MEMORY  │    │IDENTITY │    │ SYSTEM  │ │
│  │TION  │    │(SQLite) │    │(persona)│    │CONTROL  │ │
│  │      │    │         │    │         │    │(D-Bus,  │ │
│  │Gemini│    │         │    │         │    │ wmctrl) │ │
│  └──────┘    └─────────┘    └─────────┘    └─────────┘ │
│                                                         │
│  ┌───────────────────────────────────────────────────┐  │
│  │  TELEMETRY (logs + audit + métricas)              │  │
│  └───────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────┘
```

**Princípio fundamental:** módulos não se conhecem diretamente. Tudo passa pelo Orchestrator. Isso permite extrair módulos pra microsserviços sem refatorar o resto.

---

## 5. Stack Técnica

### Backend (Python 3.11+)

| Lib | Função | Por quê |
|---|---|---|
| `fastapi` | Servidor HTTP/WS | Padrão moderno Python, async nativo |
| `python-socketio` | Socket.IO server | Mesmo padrão do ADA V2, melhor que WS cru pra reconexão |
| `uvicorn` | ASGI server | Roda FastAPI |
| `google-genai` | SDK Gemini | Texto Fase 0 + voz Fase 1+ |
| `pydantic` | Validação | Tipos + validação runtime |
| `pydantic-settings` | Config + env | Configuração estruturada |
| `aiosqlite` ou `sqlite3` + threading | SQLite | Persistência |
| `structlog` | Logger estruturado | JSON logs, padrão indústria |
| `pyyaml` | Parser YAML | Modos em YAML |
| `python-dotenv` | Env vars | API keys |
| `dbus-next` ou `pydbus` | D-Bus pra KDE | Controle de sistema |
| `psutil` | Processos | Listar/matar apps |

### Frontend (TypeScript, Node 20+)

| Lib | Função | Por quê |
|---|---|---|
| `socket.io-client` | Cliente Socket.IO | Espelha o servidor |
| `chalk` | Cores no terminal | CLI bonita |
| `readline` (built-in) | Input do usuário | Sem dep extra |
| `zod` | Validação | Validar payloads recebidos do backend |

### Build / Dev

| Ferramenta | Função |
|---|---|
| `uv` ou `poetry` | Package manager Python |
| `pnpm` | Package manager Node |
| `tsx` | Rodar TS direto em dev |
| `pytest` | Testes Python |
| `vitest` | Testes TS |

### Sistema (CLI tools que Python invoca)

- `kdotool` ou `xdotool` — manipulação de janelas
- `wmctrl` — listar janelas
- `gtk-launch` ou `kioclient5 exec` — abrir apps
- `xdg-open` — abrir arquivos/URLs
- `qdbus` — D-Bus CLI fallback

---

## 6. Módulos — Especificação

Cada módulo tem **responsabilidade única** e **interface explícita** (Python: ABC ou Protocol).

### 6.1 Server (Backend entry point)

**Responsabilidade:** receber conexões Socket.IO, autenticar (se aplicável), rotear eventos pro Orchestrator.

**Arquivos:** `backend/server.py`, `backend/socketio_handlers.py`

**Eventos Socket.IO Fase 0:**

| Evento | Direção | Payload |
|---|---|---|
| `user:message` | Frontend → Backend | `{text: string, sessionId: string}` |
| `aether:response` | Backend → Frontend | `{text: string, register: string, ...}` |
| `aether:status` | Backend → Frontend | `{status: 'thinking' | 'executing' | 'idle'}` |
| `aether:action` | Backend → Frontend | `{type: string, target: string, result: ...}` |
| `system:error` | Backend → Frontend | `{code: string, message: string}` |

Pra Fase 1+ entram eventos de áudio: `audio:chunk`, `audio:start`, `audio:interrupt`, `audio:end`.

---

### 6.2 Orchestrator

**Responsabilidade:** coordenar todos os outros módulos. Decidir o que fazer com cada input.

**Sub-componentes:**
- `Orchestrator` (principal)
- `IntentRouter` (ver seção 8)
- `Session` (estado volátil da conversa atual)

**Interface Python:**
```python
class IOrchestrator(Protocol):
    async def handle_user_message(self, text: str, session_id: str) -> AetherResponse: ...
```

---

### 6.3 Cognition (motor cognitivo)

**Responsabilidade:** falar com o LLM ativo. Montar prompt, parsear resposta, lidar com tool calling.

**Sub-componentes:**

- **`LLMClient`** — wrapper SDK `google-genai` (Gemini 2.5 Flash, texto, Fase 0)
- **`LiveAudioClient`** (Fase 1+) — gerenciador WebSocket com Gemini Live Audio
- **`PromptBuilder`** — monta prompt completo (system + history + memory + tools)
- **`ResponseParser`** — separa texto + tool_calls

**Interface Python comum:**
```python
class ICognitiveEngine(Protocol):
    async def process(self, input: CognitionInput) -> CognitionOutput: ...
    async def connect(self) -> None: ...    # relevante pro Gemini WS
    async def disconnect(self) -> None: ...

class CognitionInput:
    text: str | None
    audio_chunk: bytes | None    # Fase 1+
    system_prompt: str
    history: list[Turn]
    memory_context: MemoryFragments
    available_tools: list[ToolDefinition]

class CognitionOutput:
    text: str | None
    audio_chunk: bytes | None
    tool_calls: list[ToolCall]
    usage: TokenUsage | None
```

**LLMClient (Gemini) Fase 0:**
- Modelo padrão: `gemini-2.5-flash`
- Streaming via `generate_content_stream` (SSE-like)
- Tool use nativo do SDK `google-genai`

**LiveAudioClient (Gemini Live) Fase 1+:**
- Modelo: `gemini-2.5-flash-native-audio` (ou equivalente atual)
- WebSocket bidirecional persistente
- Áudio raw PCM 16-bit, mono
- Tool calling no mesmo stream

---

### 6.4 Memory

**Responsabilidade:** persistência entre sessões. Dois tipos na Fase 0.

**Tipos:**
- `facts` — informação estável sobre Belloti (key-value categorizado)
- `episodes` — log de turnos passados (append-only, unificado entre motores)
- ~~`procedures`~~ — adiado pra fase futura

**Princípio crítico do schema:** episodes é **uma linha do tempo única**, independente do motor cognitivo. Aether deve poder buscar "o que falamos por voz ontem" enquanto trabalha por texto no terminal hoje.

**Interface Python:**
```python
class IMemory(Protocol):
    # Facts
    async def get_facts(self, categories: list[str] | None = None) -> list[Fact]: ...
    async def set_fact(self, key: str, value: str, category: str) -> None: ...
    async def remove_fact(self, key: str) -> None: ...

    # Episodes
    async def record_episode(self, episode: Episode) -> None: ...
    async def get_recent_episodes(self, n: int) -> list[Episode]: ...
    async def search_episodes(self, query: str, limit: int) -> list[Episode]: ...
```

**Implementação:** `aiosqlite` ou `sqlite3` síncrono em thread separada. Sem ORM. Queries SQL com pydantic pra validação.

**Busca em episodes Fase 0:** SQLite FTS5. Embeddings semânticos viram fase futura.

---

### 6.5 Identity

**Responsabilidade:** definir quem Aether é e formatar respostas.

**Em texto (Fase 0):** identity é usada ativamente — detecta registro, formata respostas sem LLM, fornece templates pra confirmações de ação.

**Em voz (Fase 1+):** identity injeta system prompt único no WebSocket inicial. Gemini Live gerencia o tom em tempo real.

**Interface Python:**
```python
class IIdentity(Protocol):
    def detect_register(self, input: str, ctx: SessionContext) -> Register: ...
    def build_system_prompt(self, register: Register) -> str: ...
    def format_action_confirmation(self, action: ActionResult, register: Register) -> str: ...
    def format_error(self, error: AetherError, register: Register) -> str: ...
```

**Arquivos de prompt** (em `backend/identity/prompts/`):
- `system_base.md` — persona Aether base (válida pros dois canais)
- `register_technical.md` — fragmento técnico
- `register_casual.md` — fragmento casual
- `gemini_text_addendum.md` — instruções específicas pro canal texto Fase 0 (uso de tools, etc)
- `gemini_live_addendum.md` — instruções específicas pro canal voz Fase 1+

---

### 6.6 System Control

**Responsabilidade:** executar ações no Fedora KDE.

**Diferença vs v1:** agora é **Python nativo**, não subprocess. Sem JSON-RPC ponte. D-Bus direto via `dbus-next` ou `pydbus`. Subprocess shell quando necessário (wmctrl, xdg-open).

**Interface Python:**
```python
class ISystemControl(Protocol):
    # Apps
    async def open_app(self, name: str) -> ActionResult: ...
    async def close_app(self, name: str) -> ActionResult: ...
    async def list_running_apps(self) -> list[AppInfo]: ...

    # Janelas
    async def focus_window(self, query: WindowQuery) -> ActionResult: ...
    async def close_window(self, query: WindowQuery) -> ActionResult: ...
    async def list_windows(self) -> list[WindowInfo]: ...

    # Virtual desktops
    async def switch_desktop(self, n: int) -> ActionResult: ...

    # Arquivos / URLs
    async def open_file(self, path: str) -> ActionResult: ...
    async def open_url(self, url: str) -> ActionResult: ...
```

**Capacidades Fase 0 (ordem de implementação):**
1. `open_app(name)`
2. `open_url(url)`
3. `open_file(path)`
4. `list_windows()`
5. `focus_window(query)`
6. `close_window(query)`
7. `switch_desktop(n)`

---

### 6.7 Telemetry

**Responsabilidade:** logs estruturados, auditoria de ações, métricas.

**Sub-componentes:**
- `Logger` — `structlog` JSON estruturado, arquivo rotativo
- `Audit` — SQLite tabela `audit_log`
- `Metrics` — SQLite tabela `metrics`

**Métricas-chave Fase 0:**
- `intent.shortcut_hits` / `intent.classifier_hits` / `intent.main_llm_calls`
- `llm.tokens.input` / `llm.tokens.output`
- `llm.latency`

---

### 6.8 Frontend (TypeScript CLI Fase 0)

**Responsabilidade:** I/O com o Belloti. **Cliente burro** — sem lógica de negócio.

**O que NÃO faz:** decidir intent, chamar LLM, executar ações, persistir nada.

**Interface TS:**
```typescript
interface ICliClient {
  start(): Promise<void>
  display(response: AetherResponse): void
  showStatus(status: 'thinking' | 'executing' | 'idle'): void
  sendUserMessage(text: string): void
}
```

**Comandos especiais (prefixo `:`)** — interceptados no frontend, viram eventos especiais ou ações locais:
- `:help`, `:clear`, `:session`, `:exit` — locais
- `:facts`, `:recall`, `:metrics`, `:audit recent` — envia queries especiais pro backend

**Stack:** `socket.io-client`, `readline`, `chalk`. Sem framework.

**Áudio (Fase 1+) — shell-out PipeWire (decisão 2026-05-28):**

O CLI Node não captura nem reproduz PCM nativamente. Em vez de antecipar Electron (Fase 2) ou adicionar binding nativo, o I/O de áudio reusa **shell-out** pras ferramentas do PipeWire — mesmo padrão que o `SystemControl` já usa pra `wmctrl`/`kioclient5`. Sem dependência nativa nova.

- **Captura (mic → backend):** `pw-record --rate=16000 --channels=1 --format=s16 -` → stdout = PCM `s16le` 16 kHz mono → cada bloco vira evento `audio:chunk` (binário).
- **Playback (backend → speakers):** evento `audio:response_chunk` (PCM `s16le` 24 kHz mono) → escrito no stdin de `pw-play --rate=24000 --channels=1 --format=s16 -`.
- **Fallback:** `parec`/`pacat` (PulseAudio) quando `pw-*` ausente; `arecord`/`aplay` (ALSA) como último recurso.
- **Push-to-talk:** **Ctrl+Space** engata/desengata a captura (liga/desliga o `pw-record`). Fora do PTT, nada é enviado. Indicador visual de captura no REPL.
- **Sample rates** são os nativos do Gemini Live (**16 kHz in / 24 kHz out**) — o cliente não reamostra localmente, só repassa bytes.

Runtime de referência (Fedora KDE do Belloti, validado 2026-05-28): PulseAudio sobre PipeWire 1.4.11, pacote `pipewire-utils` (`pw-record`/`pw-play`/`pw-cat` presentes).

---

## 7. Sistema de Modos (descartado)

> **Status:** descartado em 2026-05-26 junto com o motor cognitivo bifocal (ver §2 *Decisões descartadas*).

O conceito original era trocar simultaneamente motor cognitivo, canal de interação e perfil de comportamento via modos nomeados (`development`/`default`). Como o motor agora é único (Gemini) e o canal evolui linearmente (texto Fase 0 → voz Fase 1+), o `ModeManager` perdeu razão de existir.

O que sobreviveu da ideia original:
- **Registros tonais** (`technical`/`casual`) — continuam ativos em §3, ortogonais a canal/motor.
- **Diferenciação Fase 0 (texto) vs Fase 1+ (voz)** — virou eixo de roadmap (§14), não eixo de configuração runtime.

Pasta `config/modes/` e arquivo `data/state.json` (campo `active_mode`) saem do escopo. Eventos `system:set_mode` e `system:mode_changed` também — ver §12.

---

## 8. Intent Router — 3 Níveis

### Por que existe

Decidir antes de cada input se vai por atalho ou pelo motor cognitivo. Sem isso, "abre firefox" custa tokens e leva segundos. Com isso, custa zero e leva ~100ms.

### Os 3 níveis (escalada progressiva)

```
Input
  ↓
┌─────────────────────────────────────┐
│ NÍVEL 1 — Comandos especiais        │
│ Prefixos `:` (interface, frontend)  │
│ 100% determinístico                 │
└─────────────────────────────────────┘
  ↓
┌─────────────────────────────────────┐
│ NÍVEL 2 — Pattern matching          │
│ Regras nomeadas com keywords/regex  │
│ Confidence-based                    │
└─────────────────────────────────────┘
  ↓ (se confidence < 0.85)
┌─────────────────────────────────────┐
│ NÍVEL 3 — LLM classificador         │
│ Modelo Gemini barato (a definir)    │
└─────────────────────────────────────┘
  ↓
Motor cognitivo principal (Gemini)
```

### Nível 1 — Comandos especiais

Capturados pelo frontend (CLI TS) antes de chegar ao backend. Lista em seção 6.8.

### Nível 2 — Pattern matching

**Estrutura de uma regra (Python):**
```python
class IntentRule(Protocol):
    name: str
    def matches(self, input: str) -> MatchResult | None: ...
    def build_action(self, match: MatchResult) -> ActionSpec: ...
```

**Regras Fase 0:**

| Regra | Trigger (exemplos) | Ação |
|---|---|---|
| `open_app_by_name` | "abre/abrir/inicia <app>" | `system.open_app(<app>)` |
| `close_app_by_name` | "fecha/fechar <app>" | `system.close_app(<app>)` |
| `focus_window_by_title` | "vai pra/foca <título>" | `system.focus_window(...)` |
| `open_url` | "abre <url-like>" | `system.open_url(<url>)` |
| `list_windows` | "que janelas tão abertas" | `system.list_windows()` |
| `switch_desktop` | "vai pra desktop N" | `system.switch_desktop(N)` |

**Threshold:** confidence ≥ 0.85 → dispara direto. < 0.85 → escala pro Nível 3.

### Nível 3 — LLM classificador

**Modelo:** modelo Gemini barato (ex.: `gemini-2.5-flash-lite`), a definir no Slice 5.

Retorna JSON com intent, confidence, params.

**Em voz (Fase 1+):** Gemini Live gerencia roteamento internamente via tool calling — Nível 3 não é necessário porque Gemini já decide se chama tool ou responde por voz. Nível 2 ainda existe pra economizar latência em comandos óbvios.

### Cache de classificação

LRU em memória, 100 entradas, TTL 1h. Mesma lógica da v1.

---

## 9. Fluxos Canônicos

### Fluxo A — Atalho de sistema (Fase 0, texto)

```
[Belloti] digita "abre firefox" no terminal
   ↓
[CLI TS] envia via Socket.IO: user:message {text: "abre firefox"}
   ↓
[Backend Server] dispatch pro Orchestrator
   ↓
[IntentRouter N1] (no backend agora): skip
[IntentRouter N2] regra "open_app_by_name" captura, confidence=0.95
   ↓ [pula LLM]
[Telemetry] metrics("intent.shortcut_hits")
[SystemControl.open_app("firefox")] → D-Bus / kioclient5
   ↓ (~80ms)
ActionResult success
   ↓
[Telemetry] audit.record(...)
[Identity.format_action_confirmation(result, 'technical')] → "Firefox aberto."
[Memory.record_episode(...)]
[Session.record_turn(...)]
   ↓
[Server] emit aether:response {text: "Firefox aberto.", ...}
   ↓
[CLI TS] display
```
**Custo:** 0 tokens. Latência ~150ms (rede WS local + ação).

### Fluxo B — Conversa técnica via Gemini (Fase 0)

```
[Belloti] "explica TypeORM vs Prisma"
   ↓ Socket.IO → Backend
[IntentRouter N1, N2]: skip
[IntentRouter N3 (Gemini Flash Lite)]: "conversation", confidence=0.92
   ↓
[Identity.detect_register]: 'technical'
[Memory] facts + episodes recentes + search "typeorm prisma"
[Identity.build_system_prompt('technical')]
[PromptBuilder] monta prompt completo + tools
[LLMClient (Gemini 2.5 Flash)] generate_content_stream()
   ↓ (~5s streaming)
[ResponseParser] text, sem tool_calls
[Memory.record_episode(...)]
   ↓
[Server] emit aether:response (pode ser em chunks pro frontend mostrar streaming)
   ↓
[CLI TS] display com markdown→ANSI
```
**Custo:** ~3-6k tokens Gemini. Latência ~5s.

### Fluxo C — LLM decide executar ações (tool use)

```
"organiza minha tela pra trabalhar no projeto Folgas"
   ↓
[IntentRouter] N1/N2 skip, N3 → 'conversation'
[Identity] 'technical'
[Memory] retrieves facts incluindo "projeto Folgas em ~/code/folgas"
[PromptBuilder] inclui tools=[open_app, open_file, focus_window, switch_desktop, ...]
[LLMClient] Gemini responde:
   text: "Vou organizar — abrindo VS Code no repo, DBeaver e dois terminais."
   tool_calls: [open_app("code", path=...), open_app("dbeaver"), open_app("konsole"), open_app("konsole")]
   ↓
[Orchestrator] executa cada tool_call via SystemControl
   ↓ resultados voltam pro Gemini
[LLMClient] segunda chamada com tool_results, stop_reason='end_turn'
   text final: "Pronto. Tela montada."
   ↓
[Memory.record_episode(...)]
[Server] emit aether:response + (opcional) aether:action por cada ação
```
**Custo:** ~8-12k tokens. Latência ~10s. Executa trabalho manual de 30s+.

### Fluxo D — Voz com Gemini Live (Fase 1+, REFERÊNCIA)

```
[Belloti] fala "abre firefox" ao microfone
   ↓
[Frontend (Electron/CLI)] captura chunks de áudio PCM
   ↓ Socket.IO audio:chunk
[Backend Server] repassa pra LiveAudioClient (Gemini)
   ↓
[Gemini Live] processa áudio em tempo real, decide tool_call
   ↓
[Orchestrator] recebe tool_call do stream, executa SystemControl.open_app("firefox")
   ↓
[Backend] envia tool_result de volta pro Gemini
   ↓
[Gemini Live] gera áudio de resposta: "Firefox aberto."
   ↓
[Backend] stream de áudio chunks → Frontend
   ↓
[Frontend] reproduz áudio
```
**Latência:** ~500ms total, ouvindo Aether falar quase em tempo real.

---

## 10. Estrutura de Pastas

```
~/.aether/
├── README.md
├── ARCHITECTURE.md             ← este documento
├── CLAUDE.md                   ← briefing operacional pro Claude Code
├── .gitignore
├── .env
├── .env.example
│
├── backend/                    ← PYTHON
│   ├── pyproject.toml
│   ├── README.md
│   ├── aether/
│   │   ├── __init__.py
│   │   ├── main.py             ← entry point
│   │   │
│   │   ├── server/
│   │   │   ├── __init__.py
│   │   │   ├── app.py          ← FastAPI + Socket.IO
│   │   │   └── handlers.py     ← event handlers
│   │   │
│   │   ├── orchestrator/
│   │   │   ├── __init__.py
│   │   │   ├── orchestrator.py
│   │   │   ├── session.py
│   │   │   └── intent_router/
│   │   │       ├── __init__.py
│   │   │       ├── level1_special.py
│   │   │       ├── level2_patterns.py
│   │   │       ├── level3_classifier.py
│   │   │       ├── cache.py
│   │   │       └── rules/
│   │   │           ├── open_app.py
│   │   │           ├── close_app.py
│   │   │           ├── windows.py
│   │   │           └── url.py
│   │   │
│   │   ├── cognition/
│   │   │   ├── __init__.py
│   │   │   ├── base.py         ← ICognitiveEngine
│   │   │   ├── llm_client.py   ← Gemini text (Fase 0)
│   │   │   ├── live_audio_client.py  ← Gemini (Fase 1+)
│   │   │   ├── prompt_builder.py
│   │   │   ├── response_parser.py
│   │   │   └── tool_definitions.py
│   │   │
│   │   ├── memory/
│   │   │   ├── __init__.py
│   │   │   ├── memory.py
│   │   │   ├── sqlite_store.py
│   │   │   ├── migrations/
│   │   │   │   └── 001_initial.sql
│   │   │   └── models.py       ← pydantic models
│   │   │
│   │   ├── identity/
│   │   │   ├── __init__.py
│   │   │   ├── persona.py
│   │   │   ├── register_detector.py
│   │   │   ├── responses.py
│   │   │   └── prompts/
│   │   │       ├── system_base.md
│   │   │       ├── register_technical.md
│   │   │       ├── register_casual.md
│   │   │       ├── gemini_text_addendum.md
│   │   │       └── gemini_live_addendum.md
│   │   │
│   │   ├── system_control/
│   │   │   ├── __init__.py
│   │   │   ├── system_control.py
│   │   │   ├── kde_adapter.py
│   │   │   ├── app_launcher.py
│   │   │   ├── window_manager.py
│   │   │   └── file_ops.py
│   │   │
│   │   ├── telemetry/
│   │   │   ├── __init__.py
│   │   │   ├── logger.py
│   │   │   ├── audit.py
│   │   │   └── metrics.py
│   │   │
│   │   └── shared/
│   │       ├── __init__.py
│   │       ├── types.py
│   │       ├── errors.py
│   │       └── config.py       ← pydantic-settings
│   │
│   └── tests/
│
├── frontend/                   ← TYPESCRIPT
│   ├── package.json
│   ├── tsconfig.json           ← CLI
│   ├── tsconfig.node.json      ← Electron main/preload (Fase 2)
│   ├── tsconfig.web.json       ← renderer React (Fase 2)
│   ├── electron.vite.config.ts ← build Electron (Fase 2)
│   ├── README.md
│   └── src/
│       ├── main.ts             ← entry point CLI
│       ├── client/
│       │   ├── socket-client.ts
│       │   └── types.ts
│       ├── cli/
│       │   ├── repl.ts
│       │   ├── special-commands.ts
│       │   ├── formatter.ts
│       │   ├── ansi.ts
│       │   └── keybindings.ts  ← Ctrl+Space PTT (Fase 1)
│       ├── audio/              ← canal de voz (Fase 1)
│       │   ├── pipe-audio.ts   ← shell-out PipeWire (mic/speaker)
│       │   └── voice-controller.ts ← máquina de estados da conversa
│       ├── electron/           ← Electron (Fase 2)
│       │   ├── main.ts         ← processo main (janela translúcida)
│       │   └── preload.ts
│       ├── renderer/           ← app React (Fase 2): overlay + câmera + gestos
│       │   ├── index.html
│       │   ├── main.tsx
│       │   ├── App.tsx
│       │   └── styles.css
│       └── shared/
│           ├── schemas.ts      ← Zod (espelha pydantic)
│           └── types.ts
│
├── data/                       ← runtime (gitignore)
│   ├── aether.db
│   ├── state.json
│   └── logs/
│
└── scripts/
    ├── install.sh
    ├── dev.sh                  ← roda backend + frontend juntos
    ├── reset_db.sh
    └── seed_facts.sh
```

---

## 11. Schema de Dados

### Tabela `facts`
```sql
CREATE TABLE facts (
  key TEXT PRIMARY KEY,
  value TEXT NOT NULL,
  category TEXT NOT NULL,
  created_at INTEGER NOT NULL,
  updated_at INTEGER NOT NULL
);

CREATE INDEX idx_facts_category ON facts(category);
```

### Tabela `episodes` (unificada entre canais)
```sql
CREATE TABLE episodes (
  id TEXT PRIMARY KEY,
  session_id TEXT NOT NULL,
  timestamp INTEGER NOT NULL,
  cognitive_engine TEXT NOT NULL,      -- 'gemini' (forward-compat pra futuras adições)
  input_modality TEXT NOT NULL,        -- 'text' | 'voice'
  user_input TEXT NOT NULL,            -- texto puro OU transcrição de áudio
  aether_response TEXT NOT NULL,
  intent_type TEXT,
  actions_json TEXT,                   -- JSON array de ActionResult
  tokens_used INTEGER,                 -- NULL pra Gemini live
  latency_ms INTEGER
);

CREATE INDEX idx_episodes_session ON episodes(session_id);
CREATE INDEX idx_episodes_timestamp ON episodes(timestamp);

CREATE VIRTUAL TABLE episodes_fts USING fts5(
  user_input, aether_response,
  content='episodes', content_rowid='rowid'
);
```

**Por que `cognitive_engine` e `input_modality` desde Fase 0:** `input_modality` garante que quando Fase 1 chegar a busca "o que falei com Aether ontem" funcione independente de ter sido voz ou texto. `cognitive_engine` fica como forward-compat pra reintroduzir múltiplos motores no futuro sem migration.

### Tabela `audit_log`
```sql
CREATE TABLE audit_log (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  timestamp INTEGER NOT NULL,
  action_type TEXT NOT NULL,
  target TEXT,
  params_json TEXT,
  success INTEGER NOT NULL,
  triggered_by TEXT NOT NULL,          -- 'rule_<name>' | 'llm_tool_use'
  cognitive_engine_at_time TEXT,       -- forward-compat
  duration_ms INTEGER
);

CREATE INDEX idx_audit_timestamp ON audit_log(timestamp);
```

### Tabela `metrics`
```sql
CREATE TABLE metrics (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  timestamp INTEGER NOT NULL,
  metric_name TEXT NOT NULL,
  metric_type TEXT NOT NULL,           -- 'counter' | 'timing'
  value REAL NOT NULL,
  tags_json TEXT                       -- JSON com tags (engine, model, mode, etc)
);

CREATE INDEX idx_metrics_name_time ON metrics(metric_name, timestamp);
```

### `data/state.json`
```json
{
  "last_session_id": "...",
  "last_updated": "2026-05-26T00:00:00Z"
}
```

---

## 12. Protocolo Frontend ↔ Backend

### Transport

**Socket.IO** sobre WebSocket. Servidor Python (`python-socketio`), cliente TS (`socket.io-client`).

### Eventos Fase 0

**Frontend → Backend:**

| Evento | Payload | Quando |
|---|---|---|
| `user:message` | `{text, sessionId?}` | Belloti digitou algo |
| `system:query` | `{type, params}` | `:facts`, `:recall`, `:metrics`, `:audit` |
| `connection:start` | `{clientVersion}` | Handshake inicial |
| `gesture:detected` | `{gesture, confidence}` | Gesto reconhecido no renderer (Fase 2). `gesture ∈ {palm,fist,pinch}`. Snake_case, espelha o pydantic `GestureDetected`. PALM é tratado local no renderer; FIST/PINCH roteados pelo N1. |

**Backend → Frontend:**

| Evento | Payload | Quando |
|---|---|---|
| `aether:response` | `{text, register, isStreaming?, chunkId?}` | Resposta pronta ou chunk |
| `aether:status` | `{status: 'thinking' \| 'executing' \| 'idle'}` | Estados visuais |
| `aether:action` | `{type, target, success, durationMs}` | Ação executada |
| `system:error` | `{code, message, context?}` | Erro estruturado |
| `system:query_result` | `{type, data}` | Resposta a `system:query` |

### Eventos Fase 1+ (Gemini Live)

Áudio trafega como **PCM `s16le` mono** cru (binário Socket.IO): mic em 16 kHz, resposta da Aether em 24 kHz — sample rates nativos do Gemini Live. Captura/playback no cliente via shell-out PipeWire (ver §6.8).

| Evento | Direção | Payload |
|---|---|---|
| `audio:start` | Frontend → Backend | `{sample_rate, channels, session_id?}` — abre o WS Live (lazy, na 1ª chegada). Campos snake_case (espelham o pydantic `AudioStart`); o frontend manda snake_case. |
| `audio:started` | Backend → Frontend | `{}` — handshake pronto; só então o cliente emite `audio:chunk` (evita race) |
| `audio:chunk` | Frontend → Backend | bytes (PCM `s16le` 16 kHz mono) |
| `audio:interrupt` | Frontend → Backend | `{}` — usuário falou por cima (barge-in) |
| `audio:response_chunk` | Backend → Frontend | bytes (PCM `s16le` 24 kHz mono) |
| `audio:response_end` | Backend → Frontend | `{}` — turno de fala da Aether terminou |

### Eventos Fase 3 (Web Agent)

Confirmação two-way das ações de escrita do web agent (fill+submit / click). Casadas por `request_id`; o backend bloqueia o turno numa Future até a resposta (ou nega por timeout, 120s). Campos snake_case (espelham os pydantic `WebConfirmRequest`/`WebConfirmResponse`).

| Evento | Direção | Payload |
|---|---|---|
| `web:confirm_request` | Backend → Frontend | `{request_id, description}` — Aether quer fazer uma ação de escrita; mostra `description` e pede OK |
| `web:confirm_response` | Frontend → Backend | `{request_id, approved}` — decisão do usuário (`approved=false` aborta a ação) |

### Reconexão

Socket.IO trata reconexão automaticamente. Backend deve manter sessão por session_id pra reconexões não perderem contexto.

---

## 13. Roadmap por Slices (Fase 0)

### Slice 0 — Walking Skeleton (Dias 1-4)

**Objetivo:** Aether rodando end-to-end texto puro. Backend Python + Frontend TS conversando.

**Inclui:**
- Backend Python: server FastAPI + Socket.IO mínimo
- Backend: handler `user:message` → resposta hardcoded "Aether ouvindo" (sem LLM ainda)
- Backend: estrutura de módulos vazia (interfaces criadas)
- Frontend TS: CLI REPL, socket-client, conecta no backend, envia/recebe mensagens
- Scripts: `install.sh` que cria venv + npm install + cria `.env.example`
- `dev.sh` que sobe os dois em paralelo

**Critério de aceitação:** você roda `bash scripts/dev.sh`, abre o frontend, digita "oi", e vê "Aether ouvindo" voltar via WebSocket.

### Slice 1 — Cognition com Gemini + Identity básica (Dias 5-7)

**Inclui:**
- `LLMClient` real chamando Gemini 2.5 Flash via `google-genai`
- `Identity.build_system_prompt()` carregando markdown de `prompts/`
- `PromptBuilder` montando estrutura básica
- Orchestrator chama Cognition pra todo input
- Memory grava episodes sem inteligência ainda (só log append)

**Critério:** "explica o que é REST" → Aether responde como Aether de verdade, em registro técnico, com persona aplicada.

### Slice 2 — System Control + Tool Use (Dias 8-10)

**Inclui:**
- `SystemControl` com `open_app`, `open_url`, `open_file`, `list_windows`
- Tool definitions injetadas no prompt do Claude
- Orchestrator processa tool_calls do Claude (loop tool_use até end_turn)
- Audit log gravando cada ação

**Critério:** "abre firefox" → Gemini decide chamar `open_app`, sistema abre Firefox, Aether confirma. Tudo via LLM ainda.

### Slice 3 — Intent Router N1 + N2 (Dias 11-12)

**Inclui:**
- Frontend: comandos especiais `:` interceptados
- Backend: pattern matching com 7 regras
- Cache LRU
- "abre firefox" agora é instantâneo, zero tokens
- (Pula N3 — fallback direto pro Gemini principal)

**Critério:** comandos óbvios não tocam o LLM. Métricas mostram >50% de hits no N2.

### Slice 4 — Memory completa (Dias 13-15)

**Inclui:**
- Tabela `facts` + interface + seed inicial
- FTS5 pra search em episodes
- Memory injetada no prompt builder corretamente
- Comandos `:facts`, `:recall <q>`

**Critério:** Aether lembra dos fatos entre sessões. `:facts` mostra base de conhecimento.

### Slice 5 — Polish + N3 + Telemetry (Dias 16-18)

**Inclui:**
- Intent Router N3 com modelo Gemini barato (`gemini-2.5-flash-lite` ou equivalente)
- Telemetry estruturada completa (audit, metrics, structlog)
- Comandos `:metrics`, `:audit recent`
- Tratamento robusto de erros em todos os módulos
- Edge cases (Gemini timeout, SQLite locked, frontend desconectou)
- README de uso
- Configuração inicial guiada (primeira execução)

**Critério:** você pode dar `git clone`, rodar `install.sh`, abrir a CLI e ter experiência completa sem dor.

**Tempo total Fase 0:** ~3 semanas calendário.

---

## 14. Roadmap de Fases (Pós-Fase 0)

### Fase 1 — Integração Gemini Live Audio (5-10 dias)

> **Status (2026-05-30):** canal de voz **funcionando ponta a ponta** na branch `phase-1-voice`. Conversa contínua validada no headset (captura → Gemini Live → playback automático). Falta polish de latência e validação dedicada do tool calling por voz.

**Entregáveis:**
- ✅ `LiveAudioClient` com WebSocket pro Gemini Live (sessão persistente, idle 300s, tool-call manual)
- ✅ Cliente de áudio no frontend (`frontend/src/audio/pipe-audio.ts`) — captura/playback via shell-out PipeWire (ver §6.8)
- ✅ Frontend: indicador visual (🔴 ouvindo / 🔊 falando) + toggle de conversa (Ctrl+Space e `:voice`)
- ✅ Canal de voz ativado (mesmo motor cognitivo do texto, novo canal) — conversa contínua multi-turno
- 🟡 Tool calling do Gemini Live reusando o mesmo SystemControl da Fase 0 — `tools_executed=1` já observado em log; falta teste E2E dedicado

**Decisões arquiteturais da Fase 1:**

- **Modelo:** `gemini-3.1-flash-live-preview` (família `*-live-*`). PoC de 2026-05-28 mostrou que a família `*-native-audio-*` só faz text→audio e engasga silenciosamente no audio-in; a `*-live-*` faz o **audio↔audio bidirecional** que a Aether precisa. Config: `gemini_live_model` em `shared/config.py`.
- **Áudio:** PCM `s16le` mono, **16 kHz na entrada / 24 kHz na saída** (sample rates nativos do Gemini Live; sem reamostragem local).
- **I/O do CLI: shell-out PipeWire** (`pw-record`/`pw-play`, fallback `parec`/`pacat`) — sem dependência nativa, sem antecipar Electron (que segue na Fase 2). Flags e detalhes em §6.8.
- **Modelo de interação: conversa contínua, não push-to-talk por turno.** Ctrl+Space (ou `:voice`) liga/desliga a conversa inteira; o mic fica aberto e o **VAD do Gemini Live (server-side)** gerencia os turnos. O usuário fala, a Aether responde, e ele continua sem reapertar nada.
- **Half-duplex (sem AEC):** o mic é silenciado enquanto a Aether fala e só reabre quando o playback **drena de fato** (`SpeakerPlayer.onPlaybackEnd`). Sem isso, o mic capta a própria voz dela, o VAD interpreta como fala do usuário e ela se interrompe num loop de feedback. Tradeoff: sem barge-in por voz — interromper = Ctrl+Space encerra a conversa. Barge-in real exigiria cancelamento de eco (futuro).
- **WS Live persistente** entre conversas, fechado após `gemini_live_idle_timeout_seconds` (300s) de inatividade — reabrir o WS é caro. O `_runner` do `LiveAudioClient` reabre `session.receive()` a cada turno (`while not closed`) mantendo a mesma conexão; `receive()` esgota ao fim de cada turno.
- **Protocolo:** eventos `audio:*` documentados em §12.

### Fase 2 — Câmera + Gestos (FECHADA — tag `v2.0.0-phase2`)

> **Status (2026-05-31):** Fase 2 **fechada**. Overlay Electron + React translúcido (2.0), MediaPipe no renderer reconhecendo PINCH/FIST/PALM (2.1), gestos fiados no Intent Router N1 do backend (2.2), voz no renderer via Web Audio (2.3), e polish final (2.4): overlay limpo e reativo ao estado de voz + toggle de debug Ctrl+D. Stack decidido em §16.

- ✅ **MediaPipe Hand Tracking no frontend** (`@mediapipe/tasks-vision`, renderer JS) — palm/fist do `GestureRecognizer` built-in; pinch via distância polegar↔indicador
- ✅ Gestos: pinch, palm, fist (referência ADA V2) — PINCH=toggle voz, FIST=barge-in, PALM=esconde overlay
- ✅ Gestos viram eventos no Intent Router N1 (frontend emite o gesto cru via `gesture:detected`; backend N1 decide a ação)
- ✅ **Casca de UI: Electron + React** (decidido §16) — o CLI continua existindo como modo alternativo
- ✅ Voz no overlay via Web Audio (mic 16k / playback 24k), espelhando o `VoiceController` do CLI
- 🟡 Herda o follow-up da Fase 1: latência do primeiro chunk (~5s vs alvo 500ms §9)

### Fase 3 — Web Agent (2-3 semanas)

> **Status (2026-05-31):** discovery validado (`scripts/web_agent_poc.py`) + **stack decidido**. PoC provou Playwright funcionando ponta a ponta na máquina do Belloti (Fedora 43 KDE / Wayland): subir Chromium headed, navegar, extrair e preencher+enviar form, tudo verde, latências sub-segundo. Próximo: implementação da Fase 3 propriamente.

**Decisões da Fase 3 (discovery 2026-05-31):**

- **Playwright Python no backend.** O web agent é lógica → mora no backend (fonte da verdade), reusando o mesmo pipeline de tool calling + audit + intent router dos outros módulos. Novo módulo `web_agent/` com `Protocol` `IWebAgent` + `ActionResult` (mesmo padrão do `system_control`).
- **Controle via tools semânticas, NÃO agente autônomo.** Gemini orquestra via tool calling (igual ao `SystemControl`): `web_navigate(url)`, `web_extract(query)`, `web_fill(campos)`, `web_click(descrição)`. Determinístico e auditável. Loop autônomo (ver→decidir→agir) fica como evolução futura, fora da primeira entrega.
- **Sessão: contexto fresco (anônimo) por tarefa.** Sem reusar o perfil logado do Belloti — o agente nunca age autenticado como ele. Tarefas que exigem login ficam pra uma decisão posterior (persistent context + confirmação rígida).
- **Headed (via XWayland).** Belloti vê a Aether navegando em tempo real — combina com a "presença" do overlay e com a confirmação por ação.
- **Permissão:** novo campo `run_web_agent: bool` em `Settings` (pydantic-settings, default `False`) + **confirmação obrigatória** antes de ações de escrita (fill/submit/click). Aether usa `settings`, não `settings.json` da ADA V2.

**Achados do PoC a lembrar na implementação:**

- **Fedora 43 não é "oficialmente suportado"** pelo Playwright → ele baixa o build de fallback do Ubuntu 24.04. Funcionou liso, mas monitorar em upgrades.
- Roda via **XWayland** (`User-Agent` reporta `X11`), não Wayland nativo — estável no KDE.
- Chromium bundled (~150MB) fica em `~/.cache/ms-playwright`; `playwright install chromium` é passo de setup (entra no `install.sh` na implementação).
- Latências sub-segundo por ação — sem o gargalo que a voz tem.

### Fase 4 — Procedures (memória procedural)

- Macros nomeadas pelo Belloti
- "Aether, quando eu disser 'modo trabalho', faz X Y Z"
- Procedures consultadas pelo Intent Router N2

### Fase 5 — Smart Home (se quiser)

- Home Assistant integration
- Voice control de luzes, tomadas

### Fase 6+ — Refatoração

- Quando o monolítico modular cobrar preço, extrair módulos pra serviços
- Provavelmente quando voz + visão + web agent rodarem simultaneamente

---

## 15. Referência ADA V2 — O que adotamos

Aether se inspira fortemente em [ADA V2 por Nazir Louis](https://github.com/nazirlouis/ada_v2). Esta seção documenta exatamente o que vem de lá:

### Adotamos

| Aspecto | ADA V2 | Aether |
|---|---|---|
| Backend | Python 3.11 + FastAPI + Socket.IO | ✓ idem |
| Frontend | TypeScript + Electron + React | ✓ TS desde Fase 0 (Electron Fase 2+) |
| LLM voz | Gemini 2.5 Native Audio | Gemini 3.1 Flash Live (`*-live-*`) — native-audio não faz audio-in bidirecional (ver §14) |
| Comunicação | Socket.IO WS | ✓ idem |
| Tool calling | Gemini tool calls → ações locais | ✓ idem |
| Tool permissions | `settings.json` granular | ✓ adaptado |
| Memória | JSON file | ✗ usamos SQLite (mais robusto) |
| MediaPipe (Fase 2+) | Gestos + face auth | ✓ adotaremos |

### Não adotamos (escopo diferente)

- CAD generation (`build123d`) — não faz sentido pro Belloti
- 3D printing integration — escopo distinto
- Smart home Kasa específico — vai ser Home Assistant se vier

### Onde Aether diverge intencionalmente

| Decisão | ADA V2 | Aether | Por quê |
|---|---|---|---|
| Memória | JSON | SQLite | Escala, FTS, audit |
| OS alvo | macOS + Windows | Fedora KDE | Plataforma do Belloti |
| Auth facial | MediaPipe local | Não na Fase 0 | Não é prioridade pessoal |

---

## 16. Decisões Pendentes

| Item | Quando decidir | Notas |
|---|---|---|
| Voice ID do Gemini Live | Fase 1 | Listar vozes femininas PT-BR disponíveis |
| Como invocar `aether` no PATH | Slice 0 | Symlink ou alias |
| Pyproject manager | Slice 0 | `uv` (rápido moderno) ou `poetry` |
| Repo GitHub público ou privado | Slice 0 | Recomendação: privado inicialmente |
| Usar `pytest` desde Slice 0? | Slice 0 | Recomendação: sim, smoke tests pelo menos |
| Sentry/error tracking | Pós Fase 0 | Provavelmente over-engineering pessoal |
| Backup do `data/aether.db` | Pós Fase 0 | Importante se memória ficar valiosa |
| ~~Tauri vs Electron pra UI Fase 2+~~ | **DECIDIDO 2026-05-30: Electron** | Reusa ecossistema TS/React, sem toolchain Rust novo, espelha ADA V2 (§15). |
| ~~Onde roda o MediaPipe~~ | **DECIDIDO 2026-05-30: frontend (renderer JS)** | `@mediapipe/tasks-vision` no renderer com acesso à câmera; frontend detecta o gesto cru (IO) e emite evento, backend N1 decide a ação (lógica). Validado em discovery PoC (`scripts/gesture_poc.html`): palm/fist/pinch reconhecidos em tempo real na webcam Microdia Vitade AF. |

---

## 17. Glossário

- **Aether** — o assistente; persona feminina jovem
- **Belloti** — o usuário, dono do sistema
- **Motor cognitivo** — o LLM que processa input e gera resposta (Gemini na Fase 0; interface `ICognitiveEngine` aberta pra adições futuras)
- **Registro** — modulação tonal da persona (technical / casual)
- **Slice** — entrega vertical fina, atravessa todos os módulos com versão simples
- **Walking Skeleton** — primeira versão end-to-end ainda mínima
- **Intent** — classificação do que o input do usuário pretende
- **Tool calling / Tool use** — capacidade do LLM de chamar ações estruturadas
- **Episode** — um turno de conversa completo (input + resposta + ações)
- **Fact** — informação estável sobre o usuário (key-value categorizado)
- **ADA V2** — projeto de referência funcional (nazirlouis/ada_v2)
- **Native Audio** — capacidade do Gemini de processar áudio sem etapas intermediárias
- **Socket.IO** — biblioteca de comunicação bidirecional sobre WebSocket
- **FTS5** — full-text search engine built-in do SQLite
