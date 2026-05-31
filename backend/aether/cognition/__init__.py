"""Motor cognitivo (Gemini). Ver ARCHITECTURE seção 6.3."""

from aether.cognition.base import CognitionInput, CognitionOutput, ICognitiveEngine
from aether.cognition.live_audio_client import LiveAudioClient, LiveAudioClientError
from aether.cognition.live_base import (
    ILiveAudioEngine,
    LiveAudioOut,
    LiveEvent,
    LiveSession,
    LiveToolCall,
    LiveTranscriptDelta,
    LiveTurnComplete,
)
from aether.cognition.llm_client import LLMClient, LLMClientError

__all__ = [
    "CognitionInput",
    "CognitionOutput",
    "ICognitiveEngine",
    "ILiveAudioEngine",
    "LLMClient",
    "LLMClientError",
    "LiveAudioClient",
    "LiveAudioClientError",
    "LiveAudioOut",
    "LiveEvent",
    "LiveSession",
    "LiveToolCall",
    "LiveTranscriptDelta",
    "LiveTurnComplete",
]
