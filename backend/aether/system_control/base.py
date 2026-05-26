"""Interface de controle de sistema. Implementação concreta entra no Slice 2."""

from __future__ import annotations

from typing import Protocol

from pydantic import BaseModel


class ActionResult(BaseModel):
    success: bool
    summary: str
    error: str | None = None
    duration_ms: int | None = None


class AppInfo(BaseModel):
    name: str
    pid: int


class WindowInfo(BaseModel):
    id: str
    title: str
    app: str
    desktop: int | None = None


class WindowQuery(BaseModel):
    title_contains: str | None = None
    app_name: str | None = None


class ISystemControl(Protocol):
    # Apps
    async def open_app(self, name: str) -> ActionResult: ...

    async def close_app(self, name: str) -> ActionResult: ...

    async def list_running_apps(self) -> list[AppInfo]: ...

    # Janelas
    async def focus_window(self, query: WindowQuery) -> ActionResult: ...

    async def close_window(self, query: WindowQuery) -> ActionResult: ...

    async def list_windows(self) -> list[WindowInfo]: ...

    # Desktops virtuais
    async def switch_desktop(self, n: int) -> ActionResult: ...

    # Arquivos / URLs
    async def open_file(self, path: str) -> ActionResult: ...

    async def open_url(self, url: str) -> ActionResult: ...
