"""Modelos pydantic de payloads e tipos compartilhados.

Espelhados em `frontend/src/shared/schemas.ts` (zod). Quando alterar um, alterar o outro.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Register = Literal["technical", "casual"]
StatusKind = Literal["thinking", "executing", "idle"]
TurnRole = Literal["user", "model"]


# --------------------------------------------------------------------------
# Tipos internos (não vão no wire Socket.IO)
# --------------------------------------------------------------------------


class Turn(BaseModel):
    """Turno único na história da conversa (entrada do usuário ou resposta da Aether)."""

    role: TurnRole
    content: str


class TokenUsage(BaseModel):
    """Contagem de tokens reportada pelo LLM em uma chamada."""

    input_tokens: int
    output_tokens: int


# --------------------------------------------------------------------------
# Payloads (wire) — base imutável
# --------------------------------------------------------------------------


class _FrozenModel(BaseModel):
    """Base imutável — payloads não devem ser mutados após criação."""

    model_config = ConfigDict(frozen=True, extra="forbid", populate_by_name=True)

    def to_wire(self) -> dict[str, object]:
        """Serializa pro formato que vai no Socket.IO (respeita aliases de campo)."""
        return self.model_dump(by_alias=True)


# --------------------------------------------------------------------------
# Payloads Frontend → Backend
# --------------------------------------------------------------------------


class UserMessage(_FrozenModel):
    """Mensagem digitada pelo usuário (evento `user:message`)."""

    text: str = Field(min_length=1, max_length=10_000)
    session_id: str | None = None


class SystemQuery(_FrozenModel):
    """Pedido de leitura da memória/telemetry (evento `system:query`).

    - `facts` / `recall` (Slice 4) lêem da Memory
    - `metrics` / `audit_recent` (Slice 5) lêem da Telemetry
    """

    type: Literal["facts", "recall", "metrics", "audit_recent"]
    params: dict[str, str] = Field(default_factory=dict)


# Fase 1 — eventos do canal de voz (ARCHITECTURE §12).
# Chunks binários (`audio:chunk` FE→BE, `audio:response_chunk` BE→FE) trafegam
# como `bytes` direto pelo Socket.IO — não passam por pydantic. Aqui ficam só
# os envelopes JSON (start/interrupt/response_end).


class AudioStart(_FrozenModel):
    """Início de captura no frontend (evento `audio:start`).

    Sample rate e canais informados pelo cliente, mas o backend assume os
    valores de `Settings.audio_input_sample_rate` se divergir — `arecord` no
    CLI sempre vai bater com a config.
    """

    sample_rate: int = Field(default=16_000, ge=8_000, le=48_000)
    channels: int = Field(default=1, ge=1, le=2)
    session_id: str | None = None


class AudioInterrupt(_FrozenModel):
    """Usuário cortou a fala da Aether (evento `audio:interrupt`).

    Payload vazio — o sid já identifica a sessão.
    """


class AudioResponseEnd(_FrozenModel):
    """Fim do turno de voz (evento `audio:response_end`).

    Campos opcionais carregam o transcript bruto pro frontend exibir e
    métricas de latência grossa pro CLI logar.
    """

    transcript_in: str | None = None
    transcript_out: str | None = None
    latency_ms: int | None = None


# Fase 2 — gesto detectado no frontend (evento `gesture:detected`). A perceção
# (qual gesto) é IO do renderer; a decisão da ação é do N1 (orchestrator).
Gesture = Literal["palm", "fist", "pinch"]


class GestureDetected(_FrozenModel):
    """Gesto reconhecido pelo MediaPipe no renderer (evento `gesture:detected`)."""

    gesture: Gesture
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)


class WebConfirmResponse(_FrozenModel):
    """Resposta do usuário a um pedido de confirmação (evento `web:confirm_response`).

    Fase 3: o frontend devolve se autoriza a ação de escrita (fill+submit/click)
    proposta pela Aether, casada por `request_id`.
    """

    request_id: str = Field(min_length=1)
    approved: bool


# --------------------------------------------------------------------------
# Payloads Backend → Frontend
# --------------------------------------------------------------------------


class AetherResponse(_FrozenModel):
    """Resposta de texto da Aether (evento `aether:response`)."""

    text: str
    # `register_` evita conflito com `BaseModel.register` herdado da ModelMetaclass.
    # No wire (Socket.IO + frontend) o campo continua sendo "register".
    register_: Register = Field(
        default="technical",
        alias="register",
        serialization_alias="register",
    )
    is_streaming: bool = False
    chunk_id: str | None = None


class AetherStatus(_FrozenModel):
    """Mudança de estado visual (evento `aether:status`)."""

    status: StatusKind


class SystemError(_FrozenModel):
    """Erro estruturado pro frontend (evento `system:error`)."""

    code: str
    message: str


class WebConfirmRequest(_FrozenModel):
    """Pedido de confirmação de uma ação de escrita no web agent (evento
    `web:confirm_request`). Fase 3 — o frontend mostra `description` e responde
    com `web:confirm_response` casado por `request_id`."""

    request_id: str
    description: str


class SystemQueryResult(_FrozenModel):
    """Resposta de leitura da memória (evento `system:query_result`).

    `data` é uma lista de dicts cuja shape depende de `type`:
    - "facts" -> [{key, value, category, updated_at}, ...]
    - "recall" -> [{id, timestamp, user_input, aether_response, snippet}, ...]
    """

    type: str
    data: list[dict[str, object]]
