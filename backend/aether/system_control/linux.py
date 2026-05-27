"""Implementação concreta de ISystemControl para Linux (Fedora KDE Plasma sob Wayland)."""

from __future__ import annotations

import asyncio
import os
import re
import tempfile
import time
from typing import TYPE_CHECKING

from aether.system_control.base import (
    ActionResult,
    AppInfo,
    BatteryStatus,
    NetworkStatus,
    SystemResources,
    WindowInfo,
)

if TYPE_CHECKING:
    from aether.system_control.base import WindowQuery


# Mapeamento para nomes de aplicativos comuns que podem diferir do binário real
APP_MAP = {
    "firefox": "firefox",
    "chrome": "google-chrome",
    "google chrome": "google-chrome",
    "vscode": "code",
    "vs code": "code",
    "code": "code",
    "konsole": "konsole",
    "terminal": "konsole",
    "dolphin": "dolphin",
    "arquivos": "dolphin",
}

# Mapeamento para identificadores Flatpak correspondentes
FLATPAK_MAP = {
    "firefox": "org.mozilla.firefox",
    "chrome": "com.google.Chrome",
    "google-chrome": "com.google.Chrome",
    "google chrome": "com.google.Chrome",
    "zen": "app.zen_browser.zen",
    "zen-browser": "app.zen_browser.zen",
    "zen browser": "app.zen_browser.zen",
    "spotify": "com.spotify.Client",
    "vscode": "com.visualstudio.code",
    "code": "com.visualstudio.code",
    "vs code": "com.visualstudio.code",
    "postman": "com.getpostman.Postman",
    "dbeaver": "io.dbeaver.DBeaverCommunity",
}

# Caminhos absolutos para evitar avisos S607 do ruff
QDBUS_BIN = "/usr/bin/qdbus-qt6"
XDG_OPEN_BIN = "/usr/bin/xdg-open"
PKILL_BIN = "/usr/bin/pkill"
FLATPAK_BIN = "/usr/bin/flatpak"
KONSOLE_BIN = "/usr/bin/konsole"

# Ambient Awareness (v0.7.0): leitura de estado vivo do host
_BATTERY_BASES = ("/sys/class/power_supply/BAT0", "/sys/class/power_supply/BAT1")
_LOADAVG_PATH = "/proc/loadavg"
_MEMINFO_PATH = "/proc/meminfo"
# DNS do Google na 53/TCP — open_connection no DNS é mais leve que ICMP e
# não precisa de privilégio. Timeout de 1s é generoso pra rede saudável.
_NET_PROBE_HOST = "8.8.8.8"
_NET_PROBE_PORT = 53
_NET_PROBE_TIMEOUT = 1.0


class LinuxSystemControl:
    """Controla o sistema Fedora KDE Plasma via D-Bus (qdbus-qt6) e chamadas do SO."""

    async def open_app(self, name: str) -> ActionResult:
        try:
            import shutil

            binary = APP_MAP.get(name.lower(), name)

            # 1. Se o binário nativo existe no PATH, executa-o
            if shutil.which(binary):
                await asyncio.create_subprocess_exec(
                    binary,
                    stdout=asyncio.subprocess.DEVNULL,
                    stderr=asyncio.subprocess.DEVNULL,
                    start_new_session=True,
                )
                return ActionResult(success=True, summary=f"Aplicativo '{name}' iniciado.")

            # 2. Caso contrário, verifica se existe correspondência Flatpak
            flatpak_id = FLATPAK_MAP.get(binary.lower()) or FLATPAK_MAP.get(name.lower())

            # Se não há mapeamento explícito, mas o nome parece com um ID Flatpak
            if not flatpak_id and "." in name and not os.path.exists(name):  # noqa: ASYNC240
                flatpak_id = name

            if flatpak_id:
                # Verifica se o flatpak está de fato instalado no sistema
                check_proc = await asyncio.create_subprocess_exec(
                    FLATPAK_BIN, "info", flatpak_id,
                    stdout=asyncio.subprocess.DEVNULL,
                    stderr=asyncio.subprocess.DEVNULL
                )
                exit_code = await check_proc.wait()
                if exit_code == 0:
                    await asyncio.create_subprocess_exec(
                        FLATPAK_BIN, "run", flatpak_id,
                        stdout=asyncio.subprocess.DEVNULL,
                        stderr=asyncio.subprocess.DEVNULL,
                        start_new_session=True,
                    )
                    return ActionResult(
                        success=True,
                        summary=f"Aplicativo '{name}' iniciado via Flatpak ({flatpak_id})."
                    )

            # 3. Se for um caminho absoluto que existe, tenta executar direto
            if os.path.isabs(binary):
                await asyncio.create_subprocess_exec(
                    binary,
                    stdout=asyncio.subprocess.DEVNULL,
                    stderr=asyncio.subprocess.DEVNULL,
                    start_new_session=True,
                )
                return ActionResult(success=True, summary=f"Aplicativo '{name}' iniciado.")

            # Dispara erro para cair no except se nenhuma das opções deu certo
            raise FileNotFoundError()

        except FileNotFoundError:
            return ActionResult(
                success=False,
                summary=(
                    f"Falha ao iniciar '{name}': comando ou Flatpak "
                    "correspondente não encontrado."
                ),
                error="command_not_found",
            )
        except Exception as e:
            return ActionResult(
                success=False,
                summary=f"Falha ao iniciar '{name}': {e}",
                error=str(e),
            )

    async def close_app(self, name: str) -> ActionResult:
        try:
            # Tenta fechar as janelas do aplicativo primeiro
            windows = await self.list_windows()
            matching_windows = [
                w
                for w in windows
                if name.lower() in w.app.lower() or name.lower() in w.title.lower()
            ]

            if not matching_windows:
                # Se não houver janelas, tenta pkill
                proc = await asyncio.create_subprocess_exec(
                    PKILL_BIN, "-f", name,
                    stdout=asyncio.subprocess.DEVNULL,
                    stderr=asyncio.subprocess.DEVNULL
                )
                await proc.wait()
                return ActionResult(
                    success=True,
                    summary=f"Processo '{name}' encerrado via pkill (sem janelas ativas).",
                )

            closed_count = 0
            for win in matching_windows:
                res = await self._close_window_by_id(win.id, win.title)
                if res.success:
                    closed_count += 1

            return ActionResult(
                success=True,
                summary=f"Fechada(s) {closed_count} janela(s) do aplicativo '{name}'.",
            )
        except Exception as e:
            return ActionResult(
                success=False,
                summary=f"Falha ao fechar aplicativo '{name}': {e}",
                error=str(e),
            )

    async def list_running_apps(self) -> list[AppInfo]:
        try:
            windows = await self.list_windows()
            apps = {}
            for w in windows:
                if w.app and w.app not in apps:
                    apps[w.app] = AppInfo(name=w.app, pid=0)
            return list(apps.values())
        except Exception:
            return []

    async def focus_window(self, query: WindowQuery) -> ActionResult:
        try:
            windows = await self.list_windows()
            target_win = None

            # Procura por correspondência no título ou no nome do app
            for w in windows:
                if query.title_contains and query.title_contains.lower() in w.title.lower():
                    target_win = w
                    break
                if query.app_name and query.app_name.lower() in w.app.lower():
                    target_win = w
                    break

            if not target_win:
                return ActionResult(success=False, summary="Janela correspondente não encontrada.")

            # Executa o match ID do KRunner para focar a janela
            proc = await asyncio.create_subprocess_exec(
                QDBUS_BIN, "org.kde.KWin", "/WindowsRunner",
                "org.kde.krunner1.Run", f"0_{target_win.id}", "",
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.DEVNULL
            )
            await proc.wait()
            return ActionResult(success=True, summary=f"Janela '{target_win.title}' focada.")
        except Exception as e:
            return ActionResult(success=False, summary=f"Falha ao focar janela: {e}", error=str(e))

    async def close_window(self, query: WindowQuery) -> ActionResult:
        try:
            windows = await self.list_windows()
            target_win = None

            for w in windows:
                if query.title_contains and query.title_contains.lower() in w.title.lower():
                    target_win = w
                    break
                if query.app_name and query.app_name.lower() in w.app.lower():
                    target_win = w
                    break

            if not target_win:
                return ActionResult(success=False, summary="Janela correspondente não encontrada.")

            return await self._close_window_by_id(target_win.id, target_win.title)
        except Exception as e:
            return ActionResult(success=False, summary=f"Falha ao fechar janela: {e}", error=str(e))

    async def list_windows(self) -> list[WindowInfo]:
        try:
            # Consulta KRunner de forma assíncrona
            proc = await asyncio.create_subprocess_exec(
                QDBUS_BIN, "--literal", "org.kde.KWin", "/WindowsRunner",
                "org.kde.krunner1.Match", "",
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE
            )
            stdout, _ = await proc.communicate()
            out = stdout.decode()

            # Parseia os resultados do KRunner. Formato:
            # [Argument: (sssida{sv}) "0_ID", "TITLE", "ICON", TYPE, RELEVANCE, properties_map]
            matches = re.finditer(
                r'\"0_([^\"]+)\",\s*\"([^\"]+)\",\s*\"([^\"]+)\"',
                out
            )

            windows = []
            for m in matches:
                win_id = m.group(1)
                title = m.group(2)
                icon = m.group(3)

                # Infere o nome do app a partir do título (geralmente após o último "—" ou "-")
                app_name = "Desconhecido"
                if " — " in title:
                    app_name = title.split(" — ")[-1].strip()
                elif " - " in title:
                    app_name = title.split(" - ")[-1].strip()
                elif icon and icon != "user-desktop" and icon != "utilities-terminal":
                    app_name = icon.capitalize()

                # Tenta inferir a área de trabalho a partir do subtext correspondente
                # na resposta literal
                desktop_num = None
                subtext_match = re.search(
                    rf'\"0_{re.escape(win_id)}\"[^\]]+Variant\(QString\):\s*\"([^\"]+)\"',
                    out
                )
                if subtext_match:
                    subtext = subtext_match.group(1)
                    num_match = re.search(r'\d+', subtext)
                    if num_match:
                        desktop_num = int(num_match.group(0))

                windows.append(
                    WindowInfo(
                        id=win_id,
                        title=title,
                        app=app_name,
                        desktop=desktop_num,
                    )
                )
            return windows
        except Exception:
            return []

    async def switch_desktop(self, n: int) -> ActionResult:
        try:
            # Lista os desktops cadastrados
            proc = await asyncio.create_subprocess_exec(
                QDBUS_BIN, "--literal", "org.kde.KWin", "/VirtualDesktopManager",
                "org.freedesktop.DBus.Properties.Get",
                "org.kde.KWin.VirtualDesktopManager", "desktops",
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE
            )
            stdout, _ = await proc.communicate()
            out = stdout.decode()

            # Padrão: (uss) index, "id", "name"
            desktops = re.findall(r'\((?:uss|iss)\)\s*(\d+),\s*"([^"]+)",\s*"([^"]+)"', out)
            if not desktops:
                return ActionResult(
                    success=False,
                    summary="Nenhuma área de trabalho virtual cadastrada."
                )

            target_desktop = None
            for pos_str, d_id, name in desktops:
                if int(pos_str) == n - 1:
                    target_desktop = (d_id, name)
                    break

            if not target_desktop:
                return ActionResult(success=False, summary=f"Área de trabalho {n} não encontrada.")

            desktop_id, name = target_desktop
            set_proc = await asyncio.create_subprocess_exec(
                QDBUS_BIN, "org.kde.KWin", "/VirtualDesktopManager",
                "org.freedesktop.DBus.Properties.Set", "org.kde.KWin.VirtualDesktopManager",
                "current", desktop_id,
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.DEVNULL
            )
            await set_proc.wait()

            return ActionResult(
                success=True,
                summary=f"Mudou para a área de trabalho '{name}' (Posição {n}).",
            )
        except Exception as e:
            return ActionResult(
                success=False,
                summary=f"Falha ao mudar de área de trabalho: {e}",
                error=str(e),
            )

    async def open_file(self, path: str) -> ActionResult:
        try:
            # Verifica se o arquivo existe localmente
            expanded_path = os.path.expanduser(path)  # noqa: ASYNC240
            if not os.path.exists(expanded_path):  # noqa: ASYNC240
                return ActionResult(
                    success=False,
                    summary=f"Arquivo '{path}' não encontrado.",
                    error="file_not_found",
                )

            # Inicia de forma assíncrona
            await asyncio.create_subprocess_exec(
                XDG_OPEN_BIN, expanded_path,
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.DEVNULL,
                start_new_session=True,
            )
            return ActionResult(success=True, summary=f"Arquivo '{path}' aberto.")
        except Exception as e:
            return ActionResult(
                success=False,
                summary=f"Falha ao abrir arquivo '{path}': {e}",
                error=str(e),
            )

    async def open_url(self, url: str) -> ActionResult:
        try:
            # Se não tiver esquema de protocolo, assume HTTPS
            target_url = url
            if not (url.startswith("http://") or url.startswith("https://") or url.startswith("file://")):
                target_url = "https://" + url

            # Inicia de forma assíncrona
            await asyncio.create_subprocess_exec(
                XDG_OPEN_BIN, target_url,
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.DEVNULL,
                start_new_session=True,
            )
            return ActionResult(success=True, summary=f"URL '{url}' aberta.")
        except Exception as e:
            return ActionResult(
                success=False,
                summary=f"Falha ao abrir URL '{url}': {e}",
                error=str(e),
            )

    # --- Ambient Awareness (v0.7.0) ------------------------------------

    async def open_terminal_at(self, path: str) -> ActionResult:
        try:
            expanded = os.path.expanduser(path)  # noqa: ASYNC240
            if not os.path.isdir(expanded):  # noqa: ASYNC240
                return ActionResult(
                    success=False,
                    summary=f"Diretório '{path}' não encontrado ou não é um diretório.",
                    error="dir_not_found",
                )
            import shutil

            konsole = shutil.which("konsole") or KONSOLE_BIN
            await asyncio.create_subprocess_exec(
                konsole,
                "--workdir",
                expanded,
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.DEVNULL,
                start_new_session=True,
            )
            return ActionResult(
                success=True,
                summary=f"Konsole aberto em '{expanded}'.",
            )
        except Exception as exc:
            return ActionResult(
                success=False,
                summary=f"Falha ao abrir terminal em '{path}': {exc}",
                error=str(exc),
            )

    async def check_network_status(self) -> NetworkStatus:
        """Probe rápido: TCP 8.8.8.8:53 com timeout 1s.

        Fecha o transport imediatamente após o handshake feliz pra não vazar
        file descriptors no event loop. Em qualquer falha (timeout, OSError),
        retorna offline com latency_ms=None.
        """
        started = time.perf_counter()
        try:
            _, writer = await asyncio.wait_for(
                asyncio.open_connection(_NET_PROBE_HOST, _NET_PROBE_PORT),
                timeout=_NET_PROBE_TIMEOUT,
            )
        except (TimeoutError, OSError):
            return NetworkStatus(online=False, latency_ms=None)

        latency_ms = int((time.perf_counter() - started) * 1000)
        # Cleanup imediato — o probe foi só pro handshake.
        writer.close()
        try:
            await writer.wait_closed()
        except Exception:  # noqa: S110 - peer pode ter dropado; fd já foi liberado
            pass
        return NetworkStatus(online=True, latency_ms=latency_ms)

    async def get_battery_status(self) -> BatteryStatus | None:
        """Lê `/sys/class/power_supply/BAT{0,1}`. Retorna None em desktops fixos."""
        for base in _BATTERY_BASES:
            capacity_path = f"{base}/capacity"
            if not os.path.exists(capacity_path):  # noqa: ASYNC240
                continue
            try:
                with open(capacity_path, encoding="utf-8") as f:  # noqa: ASYNC230
                    capacity = int(f.read().strip())
                status_path = f"{base}/status"
                raw_status = "Unknown"
                if os.path.exists(status_path):  # noqa: ASYNC240
                    with open(status_path, encoding="utf-8") as f:  # noqa: ASYNC230
                        raw_status = f.read().strip()
                # "Charging" ou "Full" → carregando; "Discharging"/"Not charging" → não.
                charging = raw_status.lower() in ("charging", "full")
                return BatteryStatus(percent=capacity, charging=charging)
            except (OSError, ValueError):
                continue
        return None

    async def get_system_resources(self) -> SystemResources:
        """Snapshot de mem% (`/proc/meminfo`) e load avg 1min (`/proc/loadavg`)."""
        # /proc é virtual: leitura instantânea, sem disco real.
        with open(_LOADAVG_PATH, encoding="utf-8") as f:  # noqa: ASYNC230
            loadavg_text = f.read()
        load_avg_1min = float(loadavg_text.split()[0])

        mem_total_kb = 0
        mem_available_kb = 0
        with open(_MEMINFO_PATH, encoding="utf-8") as f:  # noqa: ASYNC230
            for line in f:
                parts = line.split()
                if line.startswith("MemTotal:"):
                    mem_total_kb = int(parts[1])
                elif line.startswith("MemAvailable:"):
                    mem_available_kb = int(parts[1])

        mem_percent = (
            0.0 if mem_total_kb == 0
            else round(100.0 * (1.0 - mem_available_kb / mem_total_kb), 1)
        )
        return SystemResources(
            mem_percent=mem_percent,
            load_avg_1min=load_avg_1min,
        )

    # --- Helpers internos ----------------------------------------------

    async def _close_window_by_id(self, win_id: str, win_title: str) -> ActionResult:
        """Helper para fechar uma janela injetando um script JavaScript temporário no KWin."""
        # Código JS compatível com KWin Plasma 5 e 6
        js_code = (
            "var windows = (typeof workspace.windowList === 'function') "
            "? workspace.windowList() : workspace.clientList();\n"
            "for (var i = 0; i < windows.length; i++) {\n"
            "    var win = windows[i];\n"
            f'    if (win.internalId === "{win_id}" || win.caption === "{win_title}") {{\n'
            "        win.closeWindow();\n"
            "        break;\n"
            "    }\n"
            "}"
        )

        # NamedTemporaryFile e remoções locais são I/O síncronos mínimos, silenciados via noqa
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".js", delete=False, encoding="utf-8"
        ) as f:
            f.write(js_code)
            temp_path = f.name

        try:
            # Carrega o script e obtém o ID correspondente
            load_proc = await asyncio.create_subprocess_exec(
                QDBUS_BIN, "org.kde.KWin", "/Scripting",
                "org.kde.kwin.Scripting.loadScript", temp_path,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE
            )
            stdout, _ = await load_proc.communicate()
            script_id = stdout.decode().strip()

            # Executa o script
            run_proc = await asyncio.create_subprocess_exec(
                QDBUS_BIN, "org.kde.KWin", f"/Scripting/Script{script_id}",
                "org.kde.kwin.Script.run",
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.DEVNULL
            )
            await run_proc.wait()

            # Descarrega o script (remove a D-Bus interface /Scripting/ScriptX)
            stop_proc = await asyncio.create_subprocess_exec(
                QDBUS_BIN, "org.kde.KWin", f"/Scripting/Script{script_id}",
                "org.kde.kwin.Script.stop",
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.DEVNULL
            )
            await stop_proc.wait()

            return ActionResult(success=True, summary=f"Janela '{win_title}' fechada.")
        except Exception as e:
            return ActionResult(
                success=False,
                summary=f"Falha ao fechar janela '{win_title}': {e}",
                error=str(e),
            )
        finally:
            if os.path.exists(temp_path):  # noqa: ASYNC240
                os.unlink(temp_path)
