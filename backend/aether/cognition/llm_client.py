"""LLMClient: implementação concreta de ICognitiveEngine pra Gemini text (Fase 0).

Non-streaming — `generate_content` retorna a resposta inteira de uma vez.
Slice 5 adiciona timeout configurável pra evitar trava infinita em rede ruim.
"""

from __future__ import annotations

import asyncio

from google import genai
from google.genai import types

from aether.cognition.base import CognitionInput, CognitionOutput
from aether.cognition.prompt_builder import build_contents
from aether.cognition.response_parser import parse_response
from aether.shared.errors import AetherError
from aether.telemetry import get_logger

logger = get_logger(__name__)


class LLMClientError(AetherError):
    """Falha na chamada ao Gemini."""

    code = "aether.cognition.llm_error"


class LLMClientTimeout(LLMClientError):
    """Chamada ao Gemini excedeu o `timeout_seconds` configurado."""

    code = "aether.cognition.timeout"


class LLMClient:
    """Cliente Gemini text via `google-genai` (non-streaming)."""

    def __init__(self, api_key: str, model: str, timeout_seconds: float = 30.0) -> None:
        self._client = genai.Client(api_key=api_key)
        self._model = model
        self._timeout_seconds = timeout_seconds

    async def connect(self) -> None:
        # Gemini text é stateless — sem conexão persistente. LiveAudioClient (Fase 1+) usa WS.
        return None

    async def disconnect(self) -> None:
        return None

    async def process(self, input_: CognitionInput) -> CognitionOutput:
        if input_.text is None:
            raise LLMClientError("CognitionInput.text é obrigatório no canal texto (Fase 0).")
        contents = build_contents(input_.text, input_.history)
        config = types.GenerateContentConfig(
            system_instruction=input_.system_prompt,
            tools=input_.available_tools if input_.available_tools else None,
        )
        try:
            response = await asyncio.wait_for(
                self._client.aio.models.generate_content(
                    model=self._model,
                    contents=contents,
                    config=config,
                ),
                timeout=self._timeout_seconds,
            )
        except TimeoutError as exc:
            logger.warning(
                "gemini_call_timeout", model=self._model, timeout=self._timeout_seconds
            )
            raise LLMClientTimeout(
                f"Gemini não respondeu em {self._timeout_seconds}s"
            ) from exc
        except Exception as exc:
            logger.error("gemini_call_failed", error=str(exc))
            raise LLMClientError(f"Falha na chamada Gemini: {exc}") from exc
        output = parse_response(response)
        logger.debug(
            "gemini_response",
            tokens_in=output.usage.input_tokens if output.usage else None,
            tokens_out=output.usage.output_tokens if output.usage else None,
        )
        return output
