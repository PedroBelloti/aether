"""Controle do sistema operacional (Fedora KDE). Ver ARCHITECTURE seção 6.6."""

from aether.system_control.base import (
    ActionResult,
    AppInfo,
    ISystemControl,
    WindowInfo,
    WindowQuery,
)
from aether.system_control.linux import LinuxSystemControl

__all__ = [
    "ActionResult",
    "AppInfo",
    "ISystemControl",
    "LinuxSystemControl",
    "WindowInfo",
    "WindowQuery",
]
