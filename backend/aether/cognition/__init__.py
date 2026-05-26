"""Motor cognitivo (Gemini). Ver ARCHITECTURE seção 6.3."""

from aether.cognition.base import CognitionInput, CognitionOutput, ICognitiveEngine
from aether.cognition.llm_client import LLMClient, LLMClientError

__all__ = [
    "CognitionInput",
    "CognitionOutput",
    "ICognitiveEngine",
    "LLMClient",
    "LLMClientError",
]
