"""Intent Router — N1 (frontend) + N2 (pattern matching) + N3 (LLM classifier).

Ver ARCHITECTURE seção 8. N2 entrou no Slice 3; N3 no Slice 5.
"""

from aether.intent_router.base import (
    ActionSpec,
    CloseAppAction,
    Escalate,
    FocusWindowAction,
    IntentRule,
    ListWindowsAction,
    MatchResult,
    OpenAppAction,
    OpenUrlAction,
    RouterDecision,
    ShortcutHit,
    SwitchDesktopAction,
)
from aether.intent_router.cache import IntentCache
from aether.intent_router.llm_classifier import LLMClassifier
from aether.intent_router.router import IntentRouter
from aether.intent_router.rules import ALL_RULES

__all__ = [
    "ALL_RULES",
    "ActionSpec",
    "CloseAppAction",
    "Escalate",
    "FocusWindowAction",
    "IntentCache",
    "IntentRouter",
    "IntentRule",
    "LLMClassifier",
    "ListWindowsAction",
    "MatchResult",
    "OpenAppAction",
    "OpenUrlAction",
    "RouterDecision",
    "ShortcutHit",
    "SwitchDesktopAction",
]
