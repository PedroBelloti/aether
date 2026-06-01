"""Mapeamento de ferramentas do sistema operacional (KDE Plasma), memória de
longo prazo (facts) e leituras de ambiente (rede, hardware, clima) para
Function Calling no Gemini."""

import json
import time
from collections.abc import Awaitable, Callable
from urllib.parse import quote_plus

import httpx

from aether.memory.base import IMemory
from aether.system_control.base import ISystemControl, WindowQuery
from aether.telemetry.audit import AuditLogger
from aether.web_agent.base import IWebAgent, WebActionResult

# Open-Meteo APIs (sem chave, free tier).
_OPEN_METEO_GEOCODING = "https://geocoding-api.open-meteo.com/v1/search"
_OPEN_METEO_FORECAST = "https://api.open-meteo.com/v1/forecast"
_OPEN_METEO_TIMEOUT = 5.0

# TomTom — geocoding + routing com tráfego real-time. Exige chave free
# (developer.tomtom.com, 2500 req/dia). Sem chave, get_traffic_info devolve
# mensagem amigável sem nem tentar HTTP.
_TOMTOM_GEOCODING = "https://api.tomtom.com/search/2/geocode/{query}.json"
_TOMTOM_ROUTING = (
    "https://api.tomtom.com/routing/1/calculateRoute/"
    "{origin_lat},{origin_lon}:{dest_lat},{dest_lon}/json"
)
_TOMTOM_TIMEOUT = 6.0
# Razão travelTimeInSeconds / noTrafficTravelTimeInSeconds — limiares
# empíricos. Refinar quando tivermos dados reais de Curitiba/SP.
_TRAFFIC_LIGHT_RATIO = 1.10
_TRAFFIC_HEAVY_RATIO = 1.30

# Resultado do gate de confirmação das ações de escrita do web agent.
# "approved" executa; "denied" aborta (texto, usuário negou no [s/N]);
# "needs_spoken" é o canal de voz pedindo confirmação falada (modelo rechama
# com confirmed=true após o Belloti dizer sim).
_CONFIRM_APPROVED = "approved"
_CONFIRM_DENIED = "denied"
_CONFIRM_NEEDS_SPOKEN = "needs_spoken"


async def _fetch_weather(city: str) -> str:
    """Encadeia Geocoding → Forecast no Open-Meteo. Boundary contra RequestError
    fica no caller (get_weather) pra atribuir success=False na auditoria."""
    async with httpx.AsyncClient(timeout=_OPEN_METEO_TIMEOUT) as client:
        # 1. Geocoding: cidade → lat/lon
        geo_resp = await client.get(
            _OPEN_METEO_GEOCODING,
            params={"name": city, "count": 1, "language": "pt", "format": "json"},
        )
        geo_resp.raise_for_status()
        geo_data = geo_resp.json()
        results = geo_data.get("results") or []
        if not results:
            return f"Não consegui localizar geograficamente a cidade '{city}'."
        loc = results[0]
        lat = loc["latitude"]
        lon = loc["longitude"]
        nice_name = loc.get("name", city)
        country = loc.get("country", "")

        # 2. Forecast: lat/lon → tempo atual
        weather_resp = await client.get(
            _OPEN_METEO_FORECAST,
            params={
                "latitude": lat,
                "longitude": lon,
                "current_weather": "true",
                "timezone": "auto",
            },
        )
        weather_resp.raise_for_status()
        weather_data = weather_resp.json()
        cw = weather_data.get("current_weather") or {}
        if not cw:
            return f"Open-Meteo respondeu sem 'current_weather' pra {nice_name}."
        temp = cw.get("temperature")
        wind = cw.get("windspeed")
        place = f"{nice_name}{', ' + country if country else ''}"
        return f"{place}: {temp}°C, vento {wind} km/h."


def _classify_traffic(traffic_seconds: int, free_flow_seconds: int) -> str:
    """Razão travelTime/noTraffic → leve/médio/pesado."""
    if free_flow_seconds <= 0:
        return "indefinido"
    ratio = traffic_seconds / free_flow_seconds
    if ratio <= _TRAFFIC_LIGHT_RATIO:
        return "leve"
    if ratio <= _TRAFFIC_HEAVY_RATIO:
        return "médio"
    return "pesado"


async def _tomtom_geocode(
    client: httpx.AsyncClient,
    api_key: str,
    query: str,
    *,
    near: tuple[float, float] | None = None,
) -> tuple[float, float, str]:
    """Geocoda `query` via TomTom Search/2/geocode. Retorna (lat, lon, nome_amigável).

    Se `near=(lat, lon)` for passado, biaseia resultados pra proximidade desse ponto
    (evita "Centro de Curitiba" virar "Rolim de Moura/RO"). `countrySet=BR` restringe
    ao Brasil — Aether é local-first, sem caso de uso multinacional na Fase 0.
    """
    url = _TOMTOM_GEOCODING.format(query=quote_plus(query))
    params: dict[str, str | int | float] = {
        "key": api_key,
        "limit": 1,
        "countrySet": "BR",
    }
    if near is not None:
        params["lat"] = near[0]
        params["lon"] = near[1]
        # `radius` em metros — força TomTom a respeitar o bias geográfico.
        # 200km cobre região metropolitana + cidades vizinhas sem deixar
        # vazar pra "Afonso Pena em Tatuí/SP" quando a origem é Curitiba.
        params["radius"] = 200_000
    resp = await client.get(url, params=params)
    resp.raise_for_status()
    payload = resp.json()
    results = payload.get("results") or []
    if not results:
        raise ValueError(f"TomTom não encontrou coordenadas pra '{query}'.")
    top = results[0]
    pos = top["position"]
    nice = top.get("address", {}).get("freeformAddress", query)
    return float(pos["lat"]), float(pos["lon"]), nice


async def _fetch_traffic(api_key: str, origin: str, destination: str) -> str:
    """Encadeia Geocoding(origem) → Geocoding(destino) → Routing com traffic=true.
    Retorna texto pronto pra Aether verbalizar. Exceções viram audit success=False
    no caller (get_traffic_info)."""
    async with httpx.AsyncClient(timeout=_TOMTOM_TIMEOUT) as client:
        o_lat, o_lon, o_name = await _tomtom_geocode(client, api_key, origin)
        # Bias o destino pra perto da origem — evita "Centro" virar outro estado.
        d_lat, d_lon, d_name = await _tomtom_geocode(
            client, api_key, destination, near=(o_lat, o_lon),
        )

        route_url = _TOMTOM_ROUTING.format(
            origin_lat=o_lat, origin_lon=o_lon,
            dest_lat=d_lat, dest_lon=d_lon,
        )
        route_resp = await client.get(
            route_url,
            params={
                "key": api_key,
                "traffic": "true",
                "travelMode": "car",
                "routeType": "fastest",
                # OBRIGATÓRIO pra TomTom devolver `noTrafficTravelTimeInSeconds`
                # no `summary`. Sem isso vem só `travelTimeInSeconds` e o
                # cálculo de razão leve/médio/pesado fica impossível.
                "computeTravelTimeFor": "all",
            },
        )
        route_resp.raise_for_status()
        route_data = route_resp.json()
        routes = route_data.get("routes") or []
        if not routes:
            return f"TomTom não devolveu rota de '{o_name}' até '{d_name}'."
        summary = routes[0]["summary"]
        traffic_sec = int(summary["travelTimeInSeconds"])
        free_sec = int(summary["noTrafficTravelTimeInSeconds"])

        state = _classify_traffic(traffic_sec, free_sec)
        traffic_min = round(traffic_sec / 60)
        free_min = round(free_sec / 60)
        return (
            f"De {o_name} até {d_name}: trânsito {state}, "
            f"{traffic_min} min (sem trânsito seriam {free_min} min)."
        )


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
        tomtom_api_key: str | None = None,
        web_agent: IWebAgent | None = None,
        confirm: Callable[[str], Awaitable[bool]] | None = None,
    ) -> None:
        self._system_control = system_control
        self._audit_logger = audit_logger
        self._memory = memory
        self._on_status_change = on_status_change
        self._engine = cognitive_engine
        self._tomtom_api_key = tomtom_api_key
        # Web Agent (Fase 3): None quando run_web_agent=False — as web tools nem
        # entram em _list_tools nesse caso. `confirm` (Slice 3.2) é o gate two-way
        # das ações de escrita; None = sem confirmação (executa direto).
        self._web_agent = web_agent
        self._confirm = confirm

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
        """Opens a website in the user's DEFAULT browser (fire-and-forget).

        Só abre o site no navegador do Belloti pra ELE ver — você NÃO consegue ler
        nem interagir com a página depois. Se ele pedir pra você LER, resumir,
        conferir, extrair, preencher ou clicar em algo numa página, use
        `web_navigate` (quando disponível), não esta.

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

    # --- Ambient Awareness (v0.7.0) ------------------------------------

    async def open_terminal_at(self, path: str) -> str:
        """Open a new terminal (Konsole) already positioned at the given directory.

        Use this when Belloti asks to work on a project, open a coding session,
        or navigate to a folder for commands. Combine with a `user_<project>_path`
        fact (via `remember_fact`) to dispatch from short names — e.g. if there's
        a fact "main_project_path=~/code/aether", on "abre terminal no projeto
        principal" call open_terminal_at("~/code/aether").

        Args:
            path: directory path (absolute or starting with `~`). Tilde is
                  expanded server-side.
        """
        if not path.strip():
            return "Erro: 'path' não pode ser vazio."
        clean_path = path.strip()
        await self._set_status("executing")
        started = int(time.time() * 1000)
        res = await self._system_control.open_terminal_at(clean_path)
        duration = int(time.time() * 1000) - started

        await self._audit_logger.record_audit(
            action_type="open_terminal",
            success=res.success,
            triggered_by="llm_tool_use",
            target=clean_path,
            params={"path": clean_path},
            cognitive_engine=self._engine,
            duration_ms=duration,
        )
        await self._set_status("thinking")
        return res.summary

    async def check_network(self) -> str:
        """Check whether the host has internet connectivity right now.

        Use when Belloti asks something like "estou online?", "internet caiu?",
        or before suggesting an action that depends on the network. The probe is
        a 1s TCP handshake to 8.8.8.8:53 — cheap and doesn't hit any third-party.
        """
        await self._set_status("executing")
        started = int(time.time() * 1000)
        status = await self._system_control.check_network_status()
        duration = int(time.time() * 1000) - started

        await self._audit_logger.record_audit(
            action_type="check_network",
            success=status.online,
            triggered_by="llm_tool_use",
            target="net_probe",
            cognitive_engine=self._engine,
            duration_ms=duration,
        )
        await self._set_status("thinking")
        if status.online:
            return f"Online (latência {status.latency_ms} ms até 8.8.8.8:53)."
        return "Offline — nenhum DNS público respondeu em 1s."

    async def get_system_status(self) -> str:
        """Read live host metrics: battery (laptops), memory %, load average.

        Use when Belloti asks "como está a máquina?", "qual a bateria?", "tá
        pesado aqui?" ou pra decidir se vale abrir um app pesado. Não chame em
        loop — uma leitura por consulta.
        """
        await self._set_status("executing")
        started = int(time.time() * 1000)
        battery = await self._system_control.get_battery_status()
        resources = await self._system_control.get_system_resources()
        duration = int(time.time() * 1000) - started

        await self._audit_logger.record_audit(
            action_type="get_system_status",
            success=True,
            triggered_by="llm_tool_use",
            target="host",
            cognitive_engine=self._engine,
            duration_ms=duration,
        )
        await self._set_status("thinking")

        parts: list[str] = []
        if battery is not None:
            charge_state = "carregando" if battery.charging else "na bateria"
            parts.append(f"Bateria: {battery.percent}% ({charge_state})")
        else:
            parts.append("Bateria: sem bateria (desktop fixo)")
        parts.append(f"Memória: {resources.mem_percent}%")
        parts.append(f"Load 1m: {resources.load_avg_1min}")
        return " | ".join(parts)

    async def get_weather(self, city: str = "") -> str:
        """Fetch the current weather for a city via Open-Meteo (no API key).

        If `city` is empty, tries to read the fact `user_city` (categoria
        'profile' ou 'preference') gravado por remember_fact. Se também não
        existir, devolve uma instrução pro usuário gravar a cidade primeiro.

        Args:
            city: nome da cidade. Vazio = lê do fact user_city.
        """
        resolved = city.strip()
        if not resolved:
            resolved = await self._lookup_user_city()
        if not resolved:
            return (
                "Não sei sua cidade ainda. Me diga (ex: 'em São Paulo') ou peça pra "
                "eu gravar: 'lembra que minha cidade é Curitiba'."
            )

        await self._set_status("executing")
        started = int(time.time() * 1000)
        try:
            summary = await _fetch_weather(resolved)
            success = True
        except (httpx.RequestError, httpx.HTTPStatusError, ValueError, KeyError) as exc:
            summary = f"Belloti, não consegui consultar o clima de '{resolved}': {exc}"
            success = False
        duration = int(time.time() * 1000) - started

        await self._audit_logger.record_audit(
            action_type="get_weather",
            success=success,
            triggered_by="llm_tool_use",
            target=resolved,
            params={"city": resolved},
            cognitive_engine=self._engine,
            duration_ms=duration,
        )
        await self._set_status("thinking")
        return summary

    async def show_traffic_map(self, origin: str, destination: str) -> str:
        """Open Google Maps in the browser with driving directions A→B + traffic layer.

        SEMPRE passe os dois pontos explicitamente. Você (LLM) decide a origem:
        - Belloti disse "abre o mapa de casa até o aeroporto" → use `user_city`
          do contexto como `origin`.
        - Disse "rota da Viação Pioneira pro Innovare" → passe ambos literalmente.
        - Não sabe a origem? **Pergunte** antes de chamar. Nunca chute.

        Args:
            origin: ponto A.
            destination: ponto B.
        """
        clean_origin = origin.strip()
        clean_dest = destination.strip()
        if not clean_origin:
            return "Erro: 'origin' não pode ser vazio."
        if not clean_dest:
            return "Erro: 'destination' não pode ser vazio."

        url = (
            "https://www.google.com/maps/dir/?api=1"
            f"&origin={quote_plus(clean_origin)}"
            f"&destination={quote_plus(clean_dest)}"
            "&travelmode=driving"
        )

        await self._set_status("executing")
        started = int(time.time() * 1000)
        res = await self._system_control.open_url(url)
        duration = int(time.time() * 1000) - started

        await self._audit_logger.record_audit(
            action_type="show_traffic_map",
            success=res.success,
            triggered_by="llm_tool_use",
            target=clean_dest,
            params={"origin": clean_origin, "destination": clean_dest, "url": url},
            cognitive_engine=self._engine,
            duration_ms=duration,
        )
        await self._set_status("thinking")
        if res.success:
            return f"Mapa de trânsito aberto: {clean_origin} → {clean_dest} (de carro)."
        return res.summary

    async def get_traffic_info(self, origin: str, destination: str) -> str:
        """Real-time traffic summary A→B as text — for Aether to verbalize in chat.

        SEMPRE passe os dois pontos explicitamente. Não há fallback automático
        pra `user_city` aqui — você (LLM) é quem decide a origem:
        - Se Belloti disse "trânsito da Viação Pioneira pro Innovare", passe
          `origin="Viação Pioneira"`, `destination="Condomínio Innovare"`.
        - Se ele disse só "como tá o trânsito pro aeroporto?", use o fact
          `user_city` do contexto como `origin` (ex: `origin="Curitiba"`).
        - Se você não sabe a origem e não tem `user_city`, **pergunte** antes
          de chamar a tool. Nunca chute.

        Returns plain text like "De Viação Pioneira até Condomínio Innovare:
        trânsito médio, 22 min (sem trânsito seriam 18 min)." — você parafraseia
        com o registro detectado. **NÃO abre janela**. Pra mapa visual, use
        `show_traffic_map`.

        Exige `TOMTOM_API_KEY` configurada no backend.

        Args:
            origin: ponto A — endereço, ponto turístico, bairro, cidade.
            destination: ponto B — mesma flexibilidade.
        """
        clean_origin = origin.strip()
        clean_dest = destination.strip()
        if not clean_origin:
            return "Erro: 'origin' não pode ser vazio."
        if not clean_dest:
            return "Erro: 'destination' não pode ser vazio."

        api_key = (self._tomtom_api_key or "").strip()
        if not api_key:
            await self._audit_logger.record_audit(
                action_type="get_traffic_info",
                success=False,
                triggered_by="llm_tool_use",
                target=clean_dest,
                params={
                    "origin": clean_origin,
                    "destination": clean_dest,
                    "reason": "no_api_key",
                },
                cognitive_engine=self._engine,
                duration_ms=0,
            )
            return (
                "Trânsito ao vivo está desativado — configure TOMTOM_API_KEY no "
                ".env (gratuito em developer.tomtom.com)."
            )

        await self._set_status("executing")
        started = int(time.time() * 1000)
        try:
            summary = await _fetch_traffic(api_key, clean_origin, clean_dest)
            success = True
        except (httpx.RequestError, httpx.HTTPStatusError, ValueError, KeyError) as exc:
            summary = (
                f"Belloti, não consegui consultar o trânsito de '{clean_origin}' "
                f"até '{clean_dest}': {exc}"
            )
            success = False
        duration = int(time.time() * 1000) - started

        await self._audit_logger.record_audit(
            action_type="get_traffic_info",
            success=success,
            triggered_by="llm_tool_use",
            target=clean_dest,
            params={"origin": clean_origin, "destination": clean_dest},
            cognitive_engine=self._engine,
            duration_ms=duration,
        )
        await self._set_status("thinking")
        return summary

    # --- Web Agent (Fase 3) --------------------------------------------

    async def web_navigate(self, url: str) -> str:
        """Open a web page in a browser that YOU (Aether) control and can read.

        Use ESTA — não a `open_url` — sempre que o Belloti quiser que você olhe a
        página de fato: ler, resumir, conferir, extrair informação, ou em seguida
        preencher/clicar. É o ponto de entrada de qualquer tarefa web; depois de
        abrir, chame `web_extract` pra ler o conteúdo. A janela é visível (ele
        acompanha) e anônima (sem os logins dele). Read-only, não pede confirmação.

        Contraste: `open_url` só abre no navegador padrão dele e você fica cega.

        Args:
            url: the page address (e.g. 'example.com', 'https://news.ycombinator.com').
        """
        if self._web_agent is None:
            return "Web agent desativado (RUN_WEB_AGENT=false)."
        agent = self._web_agent
        return await self._run_web("web_navigate", url, lambda: agent.navigate(url))

    async def web_extract(self, query: str) -> str:
        """Read the text content of the current web page.

        Use after `web_navigate` to get what's on the page so you can answer Belloti
        or decide the next step. Returns the page's visible text (truncated). Read-only.

        Args:
            query: describe what you're looking for (e.g. 'preço do produto',
                   'título e primeiro parágrafo'). Guia sua leitura do texto retornado.
        """
        if self._web_agent is None:
            return "Web agent desativado (RUN_WEB_AGENT=false)."
        res = await self._web_agent.extract(query)
        await self._audit_web("web_extract", query, res.success, {"query": query})
        if not res.success:
            return res.summary
        # Devolve o texto cru pro Gemini ler — não só o summary.
        return res.content or res.summary

    async def web_fill(
        self, fields_json: str, submit: bool = False, confirmed: bool = False
    ) -> str:
        """Fill form fields on the current page, optionally submitting.

        Args:
            fields_json: a JSON object mapping each field to its value, e.g.
                '{"custname": "Pedro", "custemail": "p@x.com"}'. As chaves podem ser
                o name/label/placeholder do campo ou um seletor CSS.
            submit: if True, submits the form after filling — WRITE action, exige
                    confirmação do Belloti.
            confirmed: SÓ no canal de voz — passe `true` APENAS depois de perguntar
                    em voz alta e o Belloti ter dito que pode enviar. Nunca passe
                    `true` sem ter perguntado e ouvido o sim. No texto é ignorado
                    (a confirmação é um prompt que o Belloti digita).
        """
        if self._web_agent is None:
            return "Web agent desativado (RUN_WEB_AGENT=false)."
        try:
            parsed = json.loads(fields_json)
        except json.JSONDecodeError as exc:
            return f"fields_json inválido (esperava um objeto JSON): {exc}"
        if not isinstance(parsed, dict) or not all(
            isinstance(k, str) and isinstance(v, str) for k, v in parsed.items()
        ):
            return "fields_json deve ser um objeto JSON de strings (campo -> valor)."

        outcome = _CONFIRM_APPROVED
        if submit:
            outcome = await self._confirm_write(
                f"enviar o formulário ({', '.join(parsed)})", confirmed
            )
            if outcome == _CONFIRM_DENIED:
                await self._audit_web("web_fill", "submit", False, {"denied": True})
                return "Belloti não autorizou o envio do formulário."

        # Só envia de fato quando aprovado; em needs_spoken preenche sem enviar.
        effective_submit = submit and outcome == _CONFIRM_APPROVED
        agent = self._web_agent
        summary = await self._run_web(
            "web_fill",
            "submit" if effective_submit else "fill",
            lambda: agent.fill(parsed, effective_submit),
            params={"fields": list(parsed), "submit": effective_submit},
        )
        if outcome == _CONFIRM_NEEDS_SPOKEN:
            return (
                f"{summary} Mas ainda NÃO enviei — preciso que você confirme por voz. "
                "Posso enviar o formulário?"
            )
        return summary

    async def web_click(self, description: str, confirmed: bool = False) -> str:
        """Click a link or button on the current page (WRITE action — needs confirmation).

        Use to follow links or press buttons.

        Args:
            description: visible text or accessible name of the element
                         (e.g. 'Comprar agora', 'Próxima página', 'Entrar').
            confirmed: SÓ no canal de voz — passe `true` APENAS depois de perguntar
                    em voz alta e o Belloti ter autorizado o clique. No texto é
                    ignorado (confirmação é prompt digitado).
        """
        if self._web_agent is None:
            return "Web agent desativado (RUN_WEB_AGENT=false)."
        outcome = await self._confirm_write(f"clicar em '{description}'", confirmed)
        if outcome == _CONFIRM_DENIED:
            await self._audit_web("web_click", description, False, {"denied": True})
            return f"Belloti não autorizou clicar em '{description}'."
        if outcome == _CONFIRM_NEEDS_SPOKEN:
            return f"Vou clicar em '{description}'. Posso? Confirme comigo por voz."
        agent = self._web_agent
        return await self._run_web(
            "web_click", description, lambda: agent.click(description)
        )

    async def _confirm_write(self, description: str, confirmed: bool) -> str:
        """Gate 3-way de confirmação das ações de escrita.

        Texto (`_confirm` setado): prompt síncrono [s/N] → approved/denied.
        Voz (`_confirm` None): mediado pelo modelo — approved se já veio
        `confirmed=true`, senão needs_spoken (a tool devolve a pergunta, o Gemini
        fala, e rechama confirmado).
        """
        if self._confirm is not None:
            return _CONFIRM_APPROVED if await self._confirm(description) else _CONFIRM_DENIED
        return _CONFIRM_APPROVED if confirmed else _CONFIRM_NEEDS_SPOKEN

    async def _run_web(
        self,
        action_type: str,
        target: str,
        op: Callable[[], Awaitable[WebActionResult]],
        params: dict[str, object] | None = None,
    ) -> str:
        """Executa a op no browser, cronometra, audita e devolve o summary pro Gemini."""
        await self._set_status("executing")
        started = int(time.time() * 1000)
        res = await op()
        duration = int(time.time() * 1000) - started
        await self._audit_web(
            action_type, target, res.success, params or {"target": target}, duration
        )
        await self._set_status("thinking")
        return res.summary

    async def _audit_web(
        self,
        action_type: str,
        target: str,
        success: bool,
        params: dict[str, object],
        duration_ms: int | None = None,
    ) -> None:
        await self._audit_logger.record_audit(
            action_type=action_type,
            success=success,
            triggered_by="llm_tool_use",
            target=target,
            params=params,
            cognitive_engine=self._engine,
            duration_ms=duration_ms,
        )

    async def _lookup_user_city(self) -> str:
        facts = await self._memory.get_facts()
        for f in facts:
            if f.key == "user_city":
                return f.value.strip()
        return ""

    async def _set_status(self, status: str) -> None:
        if self._on_status_change:
            await self._on_status_change(status)
