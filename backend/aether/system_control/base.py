"""Interface de controle de sistema (ações) + leituras de ambiente.

Slice 2: ações no Fedora KDE (apps, janelas, desktops, URLs).
Bundle v0.7.0 (Ambient Awareness): adiciona open_terminal_at + leituras de
estado vivo (rede, bateria, recursos) que dão ao Gemini contexto sem custar
turno cognitivo desnecessário.
"""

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


# --- Ambient Awareness models (v0.7.0) -----------------------------------


class NetworkStatus(BaseModel):
    """Snapshot da conectividade. `latency_ms=None` quando offline."""

    online: bool
    latency_ms: int | None = None


class BatteryStatus(BaseModel):
    """Estado da bateria (laptops). Desktops fixos retornam None do método."""

    percent: int  # 0-100
    charging: bool


class SystemResources(BaseModel):
    """Uso de memória e load average (1min) do host."""

    mem_percent: float       # 0.0-100.0
    load_avg_1min: float     # /proc/loadavg coluna 0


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

    # Arquivos / URLs / Terminal
    async def open_file(self, path: str) -> ActionResult: ...

    async def open_url(self, url: str) -> ActionResult: ...

    async def open_terminal_at(self, path: str) -> ActionResult: ...

    # Leituras de ambiente (sem side-effect no host)
    async def check_network_status(self) -> NetworkStatus: ...

    async def get_battery_status(self) -> BatteryStatus | None: ...

    async def get_system_resources(self) -> SystemResources: ...
