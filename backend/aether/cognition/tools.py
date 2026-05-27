"""Mapeamento de ferramentas do sistema operacional (KDE Plasma) e memória de
longo prazo (facts) para Function Calling no Gemini."""

import time
from collections.abc import Awaitable, Callable

from aether.memory.base import IMemory
from aether.system_control.base import ISystemControl, WindowQuery
from aether.telemetry.audit import AuditLogger


class AetherTools:
    """Ferramentas expostas ao Gemini para controlar o sistema operacional Fedora KDE
    e gerenciar a memória de longo prazo (facts persistentes entre sessões)."""

    def __init__(
        self,
        system_control: ISystemControl,
        audit_logger: AuditLogger,
        memory: IMemory,
        on_status_change: Callable[[str], Awaitable[None]] | None = None,
        cognitive_engine: str = "gemini",
    ) -> None:
        self._system_control = system_control
        self._audit_logger = audit_logger
        self._memory = memory
        self._on_status_change = on_status_change
        self._engine = cognitive_engine

    async def open_app(self, name: str) -> str:
        """Opens a graphical application on the computer.

        Args:
            name: The name of the application to open
                  (e.g., 'firefox', 'code', 'dolphin', 'konsole').
        """
        await self._set_status("executing")
        started = int(time.time() * 1000)
        res = await self._system_control.open_app(name)
        duration = int(time.time() * 1000) - started

        await self._audit_logger.record_audit(
            action_type="open_app",
            success=res.success,
            triggered_by="llm_tool_use",
            target=name,
            params={"name": name},
            cognitive_engine=self._engine,
            duration_ms=duration,
        )
        await self._set_status("thinking")
        return res.summary

    async def close_app(self, name: str) -> str:
        """Closes a running application by closing its windows or process.

        Args:
            name: The name of the application to close (e.g., 'firefox', 'code').
        """
        await self._set_status("executing")
        started = int(time.time() * 1000)
        res = await self._system_control.close_app(name)
        duration = int(time.time() * 1000) - started

        await self._audit_logger.record_audit(
            action_type="close_app",
            success=res.success,
            triggered_by="llm_tool_use",
            target=name,
            params={"name": name},
            cognitive_engine=self._engine,
            duration_ms=duration,
        )
        await self._set_status("thinking")
        return res.summary

    async def open_url(self, url: str) -> str:
        """Opens a website URL in the default web browser.

        Args:
            url: The URL of the website to open (e.g., 'google.com', 'github.com').
        """
        await self._set_status("executing")
        started = int(time.time() * 1000)
        res = await self._system_control.open_url(url)
        duration = int(time.time() * 1000) - started

        await self._audit_logger.record_audit(
            action_type="open_url",
            success=res.success,
            triggered_by="llm_tool_use",
            target=url,
            params={"url": url},
            cognitive_engine=self._engine,
            duration_ms=duration,
        )
        await self._set_status("thinking")
        return res.summary

    async def open_file(self, path: str) -> str:
        """Opens a local file or directory with the system's default application.

        Args:
            path: The absolute or relative path to the file or folder to open
                  (e.g., '~/Documents/file.txt').
        """
        await self._set_status("executing")
        started = int(time.time() * 1000)
        res = await self._system_control.open_file(path)
        duration = int(time.time() * 1000) - started

        await self._audit_logger.record_audit(
            action_type="open_file",
            success=res.success,
            triggered_by="llm_tool_use",
            target=path,
            params={"path": path},
            cognitive_engine=self._engine,
            duration_ms=duration,
        )
        await self._set_status("thinking")
        return res.summary

    async def list_windows(self) -> str:
        """Lists all open graphical windows currently active in the user session.

        Includes window titles and application names.
        """
        await self._set_status("executing")
        started = int(time.time() * 1000)
        windows = await self._system_control.list_windows()
        duration = int(time.time() * 1000) - started

        if not windows:
            summary = "Nenhuma janela gráfica aberta encontrada."
        else:
            lines = []
            for w in windows:
                desktop_str = (
                    f" (Área de trabalho {w.desktop})" if w.desktop is not None else ""
                )
                lines.append(f"- ID: {w.id} | App: {w.app} | Título: {w.title}{desktop_str}")
            summary = "\n".join(lines)

        await self._audit_logger.record_audit(
            action_type="list_windows",
            success=True,
            triggered_by="llm_tool_use",
            target="window_list",
            cognitive_engine=self._engine,
            duration_ms=duration,
        )
        await self._set_status("thinking")
        return summary

    async def focus_window(
        self, title_contains: str = "", app_name: str = ""
    ) -> str:
        """Brings an open window to focus/foreground using its title or application name.

        Args:
            title_contains: A substring of the window title to match (e.g., 'Konsole').
            app_name: The application name to match (e.g., 'Firefox').
        """
        await self._set_status("executing")
        started = int(time.time() * 1000)
        query = WindowQuery(
            title_contains=title_contains if title_contains else None,
            app_name=app_name if app_name else None,
        )
        res = await self._system_control.focus_window(query)
        duration = int(time.time() * 1000) - started

        target = title_contains or app_name or "unknown"
        await self._audit_logger.record_audit(
            action_type="focus_window",
            success=res.success,
            triggered_by="llm_tool_use",
            target=target,
            params={"title_contains": title_contains, "app_name": app_name},
            cognitive_engine=self._engine,
            duration_ms=duration,
        )
        await self._set_status("thinking")
        return res.summary

    async def close_window(
        self, title_contains: str = "", app_name: str = ""
    ) -> str:
        """Closes a specific open window graciosly matching its title or application name.

        Args:
            title_contains: A substring of the window title to close.
            app_name: The application name to close.
        """
        await self._set_status("executing")
        started = int(time.time() * 1000)
        query = WindowQuery(
            title_contains=title_contains if title_contains else None,
            app_name=app_name if app_name else None,
        )
        res = await self._system_control.close_window(query)
        duration = int(time.time() * 1000) - started

        target = title_contains or app_name or "unknown"
        await self._audit_logger.record_audit(
            action_type="close_window",
            success=res.success,
            triggered_by="llm_tool_use",
            target=target,
            params={"title_contains": title_contains, "app_name": app_name},
            cognitive_engine=self._engine,
            duration_ms=duration,
        )
        await self._set_status("thinking")
        return res.summary

    async def switch_desktop(self, number: float) -> str:
        """Switches the active virtual desktop workspace of the computer to the given position.

        Args:
            number: The 1-based index of the target virtual desktop (e.g., 1, 2, 3).
        """
        await self._set_status("executing")
        started = int(time.time() * 1000)
        int_num = int(number)
        res = await self._system_control.switch_desktop(int_num)
        duration = int(time.time() * 1000) - started

        await self._audit_logger.record_audit(
            action_type="switch_desktop",
            success=res.success,
            triggered_by="llm_tool_use",
            target=str(int_num),
            params={"number": int_num},
            cognitive_engine=self._engine,
            duration_ms=duration,
        )
        await self._set_status("thinking")
        return res.summary

    async def remember_fact(
        self, key: str, value: str, category: str = "preference"
    ) -> str:
        """Remember a stable, long-term fact about Belloti (the user) for future sessions.

        Use this when Belloti shares a lasting preference, profile detail, or
        project context that should survive across conversations. Examples:
        - "I prefer Python" -> key='prefers_language', value='Python', category='preference'
        - "my main project is Aether" -> key='main_project', value='Aether', category='project'
        - "I use KDE Plasma" -> key='desktop_env', value='KDE Plasma', category='profile'

        Do NOT use for ephemeral state ("I'm tired today"), system actions, or
        information already obvious from context. If a fact with the same `key`
        already exists, its value is overwritten (upsert).

        Args:
            key: short snake_case identifier, e.g. 'prefers_language', 'main_project'.
            value: the value to store, free-form text.
            category: bucket like 'preference', 'profile', 'project'. Default 'preference'.
        """
        if not key.strip() or not value.strip():
            return "Erro: 'key' e 'value' não podem ser vazios."

        clean_key = key.strip()
        clean_value = value.strip()
        clean_category = category.strip() or "preference"

        await self._set_status("executing")
        started = int(time.time() * 1000)
        await self._memory.set_fact(clean_key, clean_value, clean_category)
        duration = int(time.time() * 1000) - started

        await self._audit_logger.record_audit(
            action_type="remember_fact",
            success=True,
            triggered_by="llm_tool_use",
            target=clean_key,
            params={"key": clean_key, "value": clean_value, "category": clean_category},
            cognitive_engine=self._engine,
            duration_ms=duration,
        )
        await self._set_status("thinking")
        return f"Memorizado: {clean_key} = {clean_value} (categoria: {clean_category})."

    async def forget_fact(self, key: str) -> str:
        """Forget a previously remembered fact about Belloti.

        Use only when Belloti explicitly asks to forget something, or corrects a
        stored fact ("on second thought, I don't prefer Python — drop that").
        Never use to silently rewrite memory; use `remember_fact` for updates.

        Args:
            key: the snake_case identifier of the fact to remove.
        """
        if not key.strip():
            return "Erro: 'key' não pode ser vazia."

        clean_key = key.strip()
        await self._set_status("executing")
        started = int(time.time() * 1000)

        existing = await self._memory.get_facts()
        existed = any(f.key == clean_key for f in existing)
        if existed:
            await self._memory.remove_fact(clean_key)
            summary = f"Esqueci o fact '{clean_key}'."
        else:
            summary = f"Não havia nenhum fact com key '{clean_key}'."

        duration = int(time.time() * 1000) - started
        await self._audit_logger.record_audit(
            action_type="forget_fact",
            success=existed,
            triggered_by="llm_tool_use",
            target=clean_key,
            params={"key": clean_key},
            cognitive_engine=self._engine,
            duration_ms=duration,
        )
        await self._set_status("thinking")
        return summary

    async def _set_status(self, status: str) -> None:
        if self._on_status_change:
            await self._on_status_change(status)
