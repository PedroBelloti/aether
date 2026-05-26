"""Interface comum aos motores cognitivos (Claude no Slice 1, Gemini na Fase 1+).

Os campos `Any` são stubs deliberados — tipagem concreta entra no slice que usa cada um:
- `history` → Slice 1 define `Turn`
- `memory_context` → Slice 4 define a estrutura
- `available_tools` / `tool_calls` → Slice 2 define `ToolDefinition` / `ToolCall`
- `usage` → Slice 1 define `TokenUsage`
"""

from __future__ import annotations

from typing import Any, Protocol

from pydantic import BaseModel, ConfigDict


class CognitionInput(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    text: str | None = None
    audio_chunk: bytes | None = None  # Fase 1+ (Gemini Live)
    system_prompt: str = ""
    history: list[Any] = []
    memory_context: Any = None
    available_tools: list[Any] = []


class CognitionOutput(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    text: str | None = None
    audio_chunk: bytes | None = None
    tool_calls: list[Any] = []
    usage: Any = None


class ICognitiveEngine(Protocol):
    """Cliente de LLM (Claude SDK no dev, Gemini Live WS no default)."""

    async def process(self, input_: CognitionInput) -> CognitionOutput: ...

    async def connect(self) -> None: ...

    async def disconnect(self) -> None: ...
