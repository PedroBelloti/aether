"""Parseia a resposta do Gemini em CognitionOutput.

Slice 1: extrai texto + token usage. Tool calls ficam stub (`[]`) — Slice 2 implementa.
"""

from __future__ import annotations

from google.genai import types as genai_types

from aether.cognition.base import CognitionOutput
from aether.shared.types import TokenUsage


def parse_response(response: genai_types.GenerateContentResponse) -> CognitionOutput:
    tool_calls = []
    if response.function_calls:
        for fc in response.function_calls:
            # Converte os argumentos (que são structs) para dicionário
            args = dict(fc.args) if fc.args else {}
            tool_calls.append({"name": fc.name, "args": args})

    return CognitionOutput(
        text=response.text,
        tool_calls=tool_calls,
        usage=_parse_usage(response.usage_metadata),
    )


def _parse_usage(
    meta: genai_types.GenerateContentResponseUsageMetadata | None,
) -> TokenUsage | None:
    if meta is None:
        return None
    input_tokens = meta.prompt_token_count
    output_tokens = meta.candidates_token_count
    if input_tokens is None or output_tokens is None:
        return None
    return TokenUsage(input_tokens=input_tokens, output_tokens=output_tokens)
