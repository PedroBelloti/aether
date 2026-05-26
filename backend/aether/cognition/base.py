"""Interface comum ao motor cognitivo (Gemini text Fase 0; Gemini Live Fase 1+).

`ICognitiveEngine` fica preservada como porta de troca futura para outros provedores,
mas a única implementação concreta planejada é Gemini via `google-genai`.

Tipagem por slice:
- `history` → `Turn` (definido no Slice 1)
- `usage` → `TokenUsage` (definido no Slice 1)
- `memory_context` → Slice 4 refina (hoje `Any`)
- `available_tools` / `tool_calls` → Slice 2 define `ToolDefinition` / `ToolCall` (hoje `Any`)
"""

from __future__ import annotations

from typing import Any, Protocol

from pydantic import BaseModel, ConfigDict

from aether.shared.types import TokenUsage, Turn


class CognitionInput(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    text: str | None = None
    audio_chunk: bytes | None = None  # Fase 1+ (Gemini Live)
    system_prompt: str = ""
    history: list[Turn] = []
    memory_context: Any = None  # Slice 4
    available_tools: list[Any] = []  # Slice 2


class CognitionOutput(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    text: str | None = None
    audio_chunk: bytes | None = None
    tool_calls: list[Any] = []  # Slice 2
    usage: TokenUsage | None = None


class ICognitiveEngine(Protocol):
    """Cliente de LLM (Gemini text Fase 0; Gemini Live WS Fase 1+)."""

    async def process(self, input_: CognitionInput) -> CognitionOutput: ...

    async def connect(self) -> None: ...

    async def disconnect(self) -> None: ...
