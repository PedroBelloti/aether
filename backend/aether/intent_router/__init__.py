"""Intent Router — Nível 2 (pattern matching) do Slice 3.

Ver ARCHITECTURE seção 8.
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
    "ListWindowsAction",
    "MatchResult",
    "OpenAppAction",
    "OpenUrlAction",
    "RouterDecision",
    "ShortcutHit",
    "SwitchDesktopAction",
]
