"""Oficina (Agente IA) en modo texto (oficina-tui).

Cliente del servidor de Agente IA (http://127.0.0.1:8775, el mismo que sirve su interfaz web en el panel de la
red local). Hace en la consola lo mismo que la web: chat con los agentes (con respuesta en directo, razonamiento,
herramientas y aprobaciones), sesiones, agentes, memoria, documentos (RAG), modelos, herramientas y propuestas,
Herrero, Mundo, sistema y configuracion, modo administrador con PIN, las ordenes de consola de Agente IA
(Terminal IA, bolsa, mundo, motores...) y una consola para cualquier ruta de su API.
"""
from __future__ import annotations

import asyncio
import json
import os
import subprocess
import time

import httpx
import websockets
from textual import on, work
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.markup import escape
from textual.widgets import (Button, Footer, Header, Input, Label, ListItem, ListView, Select, Static,
                             TabbedContent, TabPane, TextArea)

from .comun import (AppSuite, Chat, Confirmar, ConsolaApi, Formulario, PantallaJSON, Servicio, Tabla,
                    bonito, tema)

PUERTO = int(os.environ.get("OFICINA_PORT", "8775"))
BASE = f"http://127.0.0.1:{PUERTO}"
ORDEN = os.environ.get("OFICINA_ORDEN", "/usr/local/bin/oficina").split()

RUTAS = ["GET /api/status", "GET /api/hardware", "GET /api/motores", "GET /api/runtimes",
         "GET /api/turnos", "GET /api/service", "GET /api/config", "GET /api/sessions", "GET /api/agents",
         "GET /api/memory", "GET /api/memory/search?q=", "GET /api/graph", "GET /api/graph/scopes", "GET /api/kg",
         "GET /api/rag", "GET /api/rag/search?q=", "GET /api/rag/formats", "GET /api/models",
         "GET /api/models/recommended", "GET /api/models/files", "GET /api/tools", "GET /api/tools/audit",
         "GET /api/proposals", "GET /api/outputs", "GET /api/downloads", "GET /api/herrero",
         "GET /api/herrero/proyectos", "GET /api/mundo", "GET /api/mundo/resumen", "GET /api/mundo/paises",
         "GET /api/bolsa", "GET /api/mercados", "GET /api/office/profiles", "GET /api/agentes/actividad",
         "GET /api/dispositivos", "GET /api/coop", "GET /api/remote", "GET /api/instaladores", "GET /api/mcp",
         "GET /api/terminal", "GET /api/admin/logs", "GET /api/prompt/styles", "GET /api/voice",
         "GET /api/lan", "GET /api/vpn", "GET /api/nube", "GET /api/avatares"]

ORDENES = [
    ("Terminal IA (el agente trabaja en la consola)", ["terminal"]),
    ("Chat en la consola", ["chat"]),
    ("Bolsa: cartera", ["bolsa", "cartera"]),
    ("Bolsa: mercados", ["bolsa", "mercados"]),
    ("Mundo: estado de las fuentes", ["mundo", "estado"]),
    ("Mundo: resumen", ["mundo", "resumen"]),
    ("Perfiles de oficina por gremio", ["oficina", "--help"]),
    ("Detectar el hardware", ["detect"]),
    ("Motores de inferencia: estado", ["motores", "estado"]),
    ("Motores: banco de velocidad (tokens/s)", ["motores", "banco"]),
    ("Elegir y descargar el modelo adecuado", ["modelos"]),
    ("Banco de pruebas del equipo", ["bench"]),
    ("Importar un grafo de conocimiento", ["grafo", "--help"]),
    ("Servicio del sistema: estado", ["servicio", "estado"]),
    ("Ayuda de todas las órdenes", ["--help"]),
]

AYUDA = """Oficina (Agente IA) en modo texto

Pestañas: Chat · Agentes · Memoria · Documentos · Modelos · Herramientas · Herrero · Mundo · Sistema · Órdenes · API
- Chat: elige el agente («auto» decide solo) y escribe. Se ve la respuesta en directo, el razonamiento y las
  herramientas que usa. Si una herramienta pide permiso, sale una ventana para aprobarla o no.
- Muchas acciones de administración (editar agentes, aprobar propuestas, configuración avanzada) piden el
  modo administrador: en Sistema, «Entrar como administrador» con el PIN (o «Crear PIN» la primera vez).
- Órdenes: las herramientas de consola de Agente IA (Terminal IA, bolsa, mundo, motores…); al salir de ellas
  vuelves aquí.
- API: cualquier ruta de la API (lo mismo que usa la interfaz web).
La interfaz web completa está en el panel de la red local (HUD), app «Oficina».
Ctrl+Q sale; el servidor sigue en marcha si lo arrancó el panel."""


def corto(v, n: int = 80) -> str:
    s = v if isinstance(v, str) else json.dumps(v, ensure_ascii=False, default=str)
    s = " ".join(s.split())
    return s if len(s) <= n else s[: n - 1] + "…"


class Oficina(AppSuite):
    TITLE = "Oficina"
    SUB_TITLE = "Agente IA"
    AYUDA = AYUDA
    CSS = AppSuite.CSS + """
    #lado { width: 34; }
    #lado ListView { height: 1fr; }
    #ch-agente { width: 30; }
    #entrada { dock: bottom; }
    .mitad { height: 1fr; }
    """

    def __init__(self):
        super().__init__()
        self.srv = Servicio("oficina", PUERTO, ORDEN + ["run", "--no-browser", "--port", str(PUERTO)])
        self.token = ""
        self.sesion: str | None = None
        self.ws = None
        self.burbuja = None
        self.razon = None
        self.agentes: list[dict] = []

    # ------------------------------------------------------------------ api
    def cliente(self, **kw) -> httpx.AsyncClient:
        cab = {"X-Admin-Token": self.token} if self.token else {}
        return httpx.AsyncClient(base_url=BASE, timeout=kw.pop("timeout", 60), headers=cab, **kw)

    async def api(self, metodo: str, ruta: str, **kw):
        async with self.cliente(timeout=kw.pop("timeout", 60)) as c:
            r = await c.request(metodo, ruta, **kw)
        try:
            datos = r.json()
        except ValueError:
            datos = r.text
        if r.status_code >= 400:
            det = datos.get("detail") if isinstance(datos, dict) else datos
            raise RuntimeError(f"{r.status_code}: {det}")
        return datos

    # ------------------------------------------------------------------ interfaz
    def compose(self) -> ComposeResult:
        yield Header()
        with TabbedContent(id="tabs"):
            with TabPane("Chat", id="t-chat"):
                with Horizontal():
                    with Vertical(id="lado"):
                        with Horizontal(classes="barra"):
                            yield Button("Nueva", id="ch-nueva", variant="primary")
                            yield Button("Borrar", id="ch-borrar", variant="error")
                            yield Button("Hilo", id="ch-hilo")
                        yield ListView(id="ch-sesiones")
                    with Vertical():
                        with Horizontal(classes="barra"):
                            yield Select([("auto", "auto")], id="ch-agente", allow_blank=False, value="auto")
                            yield Button("Recargar", id="ch-recargar")
                        yield Chat(id="ch-chat")
                        yield Input(placeholder="Escribe y pulsa Intro…", id="entrada")
            with TabPane("Agentes", id="t-agentes"):
                with Horizontal(classes="barra"):
                    yield Button("Actualizar", id="ag-actualizar", variant="primary")
                    yield Button("Ver / editar", id="ag-editar")
                    yield Button("Nuevo", id="ag-nuevo")
                    yield Button("Borrar", id="ag-borrar", variant="error")
                    yield Button("Perfiles de oficina", id="ag-perfiles")
                    yield Button("Actividad", id="ag-actividad")
                yield Tabla([("id", "id"), ("name", "nombre"), ("description", "descripción"), ("tools", "herramientas")],
                            id="ag-tabla")
            with TabPane("Memoria", id="t-memoria"):
                with Horizontal(classes="barra"):
                    yield Input(placeholder="Buscar en la memoria…", id="me-q")
                    yield Button("Actualizar", id="me-actualizar", variant="primary")
                    yield Button("Añadir", id="me-anadir")
                    yield Button("Borrar", id="me-borrar", variant="error")
                    yield Button("Consolidar", id="me-consolidar")
                    yield Button("Grafo", id="me-grafo")
                yield Static("", id="me-stats", markup=False)
                yield Tabla([("id", "id"), ("kind", "tipo"), ("content", "contenido"), ("agent", "agente"), ("source", "origen"),
                             ("importance", "importancia")], id="me-tabla")
            with TabPane("Documentos", id="t-rag"):
                with Horizontal(classes="barra"):
                    yield Input(placeholder="Buscar en los documentos…", id="rg-q")
                    yield Button("Actualizar", id="rg-actualizar", variant="primary")
                    yield Button("Importar fichero…", id="rg-fichero")
                    yield Button("Importar web…", id="rg-url")
                    yield Button("Formatos", id="rg-formatos")
                yield Static("", id="rg-stats", markup=False)
                yield Tabla([("id", "id"), ("title", "título"), ("kind", "tipo"), ("agent", "agente"),
                             ("chunks", "trozos"), ("source", "origen")], id="rg-tabla")
            with TabPane("Modelos", id="t-modelos"):
                with Horizontal(classes="barra"):
                    yield Button("Actualizar", id="mo-actualizar", variant="primary")
                    yield Button("Activar", id="mo-activar")
                    yield Button("Recomendados", id="mo-recomendados")
                    yield Button("Descargar…", id="mo-descargar")
                    yield Button("Buscar…", id="mo-buscar")
                    yield Button("Borrar", id="mo-borrar", variant="error")
                    yield Button("Turnos de memoria", id="mo-turnos")
                yield Static("", id="mo-activos", markup=False)
                yield Tabla([("id", "id"), ("name", "nombre"), ("kind", "tipo"), ("size_h", "tamaño"),
                             ("source", "origen")], id="mo-tabla")
            with TabPane("Herramientas", id="t-herr"):
                with Horizontal(classes="barra"):
                    yield Button("Actualizar", id="he-actualizar", variant="primary")
                    yield Button("Activar / desactivar", id="he-alternar")
                    yield Button("Ver", id="he-ver")
                    yield Button("Auditoría", id="he-auditoria")
                    yield Button("Propuestas", id="he-propuestas")
                yield Tabla([("name", "herramienta"), ("risk", "riesgo"), ("enabled", "activa"),
                             ("description", "descripción")], id="he-tabla")
            with TabPane("Herrero", id="t-herrero"):
                with Horizontal(classes="barra"):
                    yield Button("Actualizar", id="hr-actualizar", variant="primary")
                    yield Button("Nuevo proyecto…", id="hr-nuevo")
                    yield Button("Ver", id="hr-ver")
                    yield Button("Borrar", id="hr-borrar", variant="error")
                    yield Button("Estado de Herrero", id="hr-estado")
                yield Tabla([("id", "id"), ("titulo", "proyecto"), ("tipo", "tipo"), ("estado", "estado"),
                             ("fecha", "fecha")], id="hr-tabla")
            with TabPane("Mundo", id="t-mundo"):
                with Horizontal(classes="barra"):
                    yield Button("Resumen", id="mu-resumen", variant="primary")
                    yield Button("Fuentes", id="mu-fuentes")
                    yield Button("Países", id="mu-paises")
                    yield Button("Registros", id="mu-registros")
                    yield Button("Actualizar ahora", id="mu-actualizar")
                yield TextArea("", read_only=True, id="mu-texto")
            with TabPane("Sistema", id="t-sistema"):
                with Horizontal(classes="barra"):
                    yield Button("Estado", id="si-estado", variant="primary")
                    yield Button("Hardware", id="si-hw")
                    yield Button("Motores", id="si-motores")
                    yield Button("Servicio", id="si-servicio")
                    yield Button("Configuración", id="si-config")
                    yield Button("Registros", id="si-logs")
                with Horizontal(classes="barra"):
                    yield Button("Entrar como administrador", id="si-login", variant="warning")
                    yield Button("Crear PIN", id="si-pin")
                    yield Button("Salir de administrador", id="si-logout")
                    yield Button("Resultados", id="si-outputs")
                    yield Button("Descargas", id="si-descargas")
                yield TextArea("", read_only=True, id="si-texto")
            with TabPane("Órdenes", id="t-ordenes"):
                yield Static("Herramientas de consola de Agente IA. Intro sobre una para abrirla; al salir vuelves aquí.",
                             classes="ayuda")
                yield ListView(*[ListItem(Label(t)) for t, _ in ORDENES], id="or-lista")
            with TabPane("API", id="t-api"):
                yield ConsolaApi(self.cliente, rutas=RUTAS,
                                 ayuda="Cualquier ruta de la API de Agente IA. Las de administrador usan el PIN de Sistema.")
        yield Static("", id="estado", markup=False)
        yield Footer()

    def on_mount(self) -> None:
        tema(self)
        self.conectar()

    @work(exclusive=True, group="conectar")
    async def conectar(self) -> None:
        try:
            self.estado("Arrancando Agente IA…")
            await self.srv.arrancar(aviso=self.estado)
            st = await self.api("GET", "/api/status")
            llm = st.get("llm") or {}
            self.estado(f"Agente IA {st.get('version', '')} · {llm.get('backend', '')} / {llm.get('model', '') or 'sin modelo'}"
                        f" · perfil {(st.get('profile') or {}).get('tier', '')}"
                        + (" · administrador" if self.token else ""))
        except Exception as e:  # noqa: BLE001
            self.error(e)
            self.estado(f"Sin servidor: {e}")
            return
        for carga in (self.cargar_agentes, self.cargar_sesiones):
            try:
                await carga()
            except Exception as e:  # noqa: BLE001
                self.error(e)
        self.escuchar()

    # ------------------------------------------------------------------ chat
    async def cargar_agentes(self) -> None:
        self.agentes = await self.api("GET", "/api/agents")
        sel = self.query_one("#ch-agente", Select)
        sel.set_options([("auto (decide solo)", "auto")] + [(a.get("name") or a["id"], a["id"]) for a in self.agentes])
        sel.value = "auto"
        filas = [{**a, "tools": ", ".join(a.get("tools") or [])} for a in self.agentes]
        self.query_one("#ag-tabla", Tabla).cargar(filas)

    async def cargar_sesiones(self) -> None:
        ses = await self.api("GET", "/api/sessions")
        lv = self.query_one("#ch-sesiones", ListView)
        await lv.clear()
        for s in ses:
            fecha = time.strftime("%d/%m %H:%M", time.localtime(s.get("updated") or s.get("created") or 0))
            it = ListItem(Label(f"{escape(corto(s.get('title') or 'Conversación', 30))}\n[dim]{fecha}[/dim]"))
            it.sid = s.get("id")
            await lv.append(it)

    @on(ListView.Selected, "#ch-sesiones")
    def _elegir_sesion(self, ev: ListView.Selected) -> None:
        self.run_worker(self.abrir_sesion(ev.item.sid), group="sesion", exclusive=True)

    async def abrir_sesion(self, sid: str) -> None:
        self.sesion = sid
        ch = self.query_one("#ch-chat", Chat)
        ch.limpiar()
        try:
            for m in await self.api("GET", f"/api/sessions/{sid}"):
                rol = m.get("role")
                quien = "usuario" if rol == "user" else "ia" if rol == "assistant" else "sistema"
                pre = f"**{m.get('agent')}**: " if rol == "assistant" and m.get("agent") else ""
                ch.nuevo(quien, pre + str(m.get("content") or ""))
        except Exception as e:  # noqa: BLE001
            self.error(e)

    @on(Button.Pressed, "#ch-nueva")
    def _nueva(self) -> None:
        self.sesion = None
        ch = self.query_one("#ch-chat", Chat)
        ch.limpiar()
        ch.nuevo("sistema", "Conversación nueva. Escribe abajo.")
        self.query_one("#entrada", Input).focus()

    @on(Button.Pressed, "#ch-recargar")
    def _recargar(self) -> None:
        self.run_worker(self.cargar_sesiones())
        self.run_worker(self.cargar_agentes())

    @on(Button.Pressed, "#ch-borrar")
    def _borrar_sesion(self) -> None:
        if not self.sesion:
            return
        async def hecho(si: bool) -> None:
            if si:
                try:
                    await self.api("DELETE", f"/api/sessions/{self.sesion}")
                except Exception as e:  # noqa: BLE001
                    self.error(e)
                self._nueva()
                await self.cargar_sesiones()
        self.push_screen(Confirmar("¿Borrar esta conversación?"), hecho)

    @on(Button.Pressed, "#ch-hilo")
    @work(group="op")
    async def _hilo(self) -> None:
        if not self.sesion:
            return
        try:
            d = await self.api("GET", f"/api/sessions/{self.sesion}/hilo")
        except Exception as e:  # noqa: BLE001
            self.error(e)
            return
        async def guardar(v) -> None:
            if v is not None:
                try:
                    await self.api("PUT", f"/api/sessions/{self.sesion}/hilo", json=v)
                    self.notify("Hilo guardado")
                except Exception as e:  # noqa: BLE001
                    self.error(e)
        self.push_screen(PantallaJSON("Hilo de la conversación (resumen y notas)", d, editable=True), guardar)

    @on(Input.Submitted, "#entrada")
    async def _enviar(self, ev: Input.Submitted) -> None:
        texto = ev.value.strip()
        if not texto:
            return
        ev.input.value = ""
        self.query_one("#ch-chat", Chat).nuevo("usuario", texto)
        self.burbuja = self.razon = None
        msg = {"type": "chat", "text": texto, "session_id": self.sesion, "agent": self.query_one("#ch-agente", Select).value}
        try:
            if self.ws is None:
                raise RuntimeError("sin conexión con el servidor (reintentando)")
            await self.ws.send(json.dumps(msg))
        except Exception as e:  # noqa: BLE001
            self.error(e)

    @work(exclusive=True, group="ws")
    async def escuchar(self) -> None:
        url = f"ws://127.0.0.1:{PUERTO}/ws"
        while True:
            try:
                async with websockets.connect(url, max_size=None, ping_interval=30) as ws:
                    self.ws = ws
                    async for crudo in ws:
                        try:
                            self.evento(json.loads(crudo))
                        except Exception as e:  # noqa: BLE001
                            self.error(e)
            except Exception:  # noqa: BLE001
                self.ws = None
                await asyncio.sleep(3)

    def evento(self, e: dict) -> None:
        tipo = e.get("type")
        ch = self.query_one("#ch-chat", Chat)
        if tipo == "session":
            nuevo = self.sesion != e.get("session_id")
            self.sesion = e.get("session_id")
            if nuevo:
                self.run_worker(self.cargar_sesiones())
        elif tipo == "agent":
            self.prefijo = f"**{e.get('icon') or ''} {e.get('name') or e.get('agent')}**: "
            self.burbuja = ch.nuevo("ia", self.prefijo)
        elif tipo == "token":
            if self.burbuja is None:
                self.burbuja = ch.nuevo("ia", "")
            self.burbuja.mas(e.get("text", ""))
        elif tipo == "reasoning":
            if self.razon is None:
                self.razon = ch.nuevo("sistema", "_Pensando:_ ")
            self.razon.mas(e.get("text", ""))
        elif tipo == "assist":
            ch.nuevo("sistema", f"Herramientas a mano: {', '.join(e.get('tools') or [])}")
        elif tipo == "tool_call":
            self.prefijo = ""
            ch.nuevo("herramienta", f"🔧 **{e.get('name')}** `{corto(e.get('args'), 300)}`")
            self.burbuja = None
        elif tipo == "tool_result":
            ch.nuevo("herramienta", f"↳ {corto(e.get('result'), 600)}")
        elif tipo == "approval_required":
            self.pedir_permiso(e.get("approval") or {})
        elif tipo == "error":
            ch.nuevo("sistema", f"**Error:** {e.get('message')}")
        elif tipo == "done":
            # el texto final completo (los trozos sueltos pueden quedarse a medio pintar)
            if e.get("text"):
                if self.burbuja is None:
                    ch.nuevo("ia", e["text"])
                else:
                    self.burbuja.poner(getattr(self, "prefijo", "") + e["text"])
            self.burbuja = self.razon = None
        elif tipo == "state":
            self.estado("Trabajando…" if e.get("state") not in ("idle", None) else "Listo")
        elif tipo == "learned":
            ch.nuevo("sistema", f"Aprendido: {corto(e.get('items') or e, 200)}")

    def pedir_permiso(self, a: dict) -> None:
        texto = (f"El agente {a.get('agent')} quiere usar la herramienta «{a.get('tool')}» (riesgo {a.get('risk')}).\n\n"
                 f"{corto(a.get('args'), 600)}\n\n¿Lo permites?")
        async def hecho(si: bool) -> None:
            try:
                await self.api("POST", f"/api/approvals/{a.get('id')}", json={"approve": bool(si)})
            except Exception as e:  # noqa: BLE001
                self.error(e)
        self.push_screen(Confirmar(texto), hecho)

    # ------------------------------------------------------------------ agentes
    @on(Button.Pressed, "#ag-actualizar")
    def _ag_actualizar(self) -> None:
        self.run_worker(self.cargar_agentes())

    async def guardar_agente(self, datos) -> None:
        if datos is None:
            return
        try:
            await self.api("PUT", "/api/agents", json=datos)
            self.notify("Agente guardado")
            await self.cargar_agentes()
        except Exception as e:  # noqa: BLE001
            self.error(e)

    @on(Button.Pressed, "#ag-editar")
    @on(Tabla.RowSelected, "#ag-tabla")
    def _ag_editar(self) -> None:
        a = self.query_one("#ag-tabla", Tabla).actual()
        if a:
            orig = next((x for x in self.agentes if x.get("id") == a.get("id")), a)
            self.push_screen(PantallaJSON(f"Agente {orig.get('id')} (guardar pide modo administrador)", orig,
                                          editable=True), self.guardar_agente)

    @on(Button.Pressed, "#ag-nuevo")
    def _ag_nuevo(self) -> None:
        plantilla = {"id": "mi-agente", "name": "Mi agente", "description": "Qué hace",
                     "system_prompt": "Eres un agente de {assistant_name} que…", "tools": [], "color": "#00f0ff",
                     "icon": "✦"}
        self.push_screen(PantallaJSON("Agente nuevo (guardar pide modo administrador)", plantilla, editable=True),
                         self.guardar_agente)

    @on(Button.Pressed, "#ag-borrar")
    def _ag_borrar(self) -> None:
        a = self.query_one("#ag-tabla", Tabla).actual()
        if not a:
            return
        async def hecho(si: bool) -> None:
            if si:
                try:
                    await self.api("DELETE", f"/api/agents/{a['id']}")
                    await self.cargar_agentes()
                except Exception as e:  # noqa: BLE001
                    self.error(e)
        self.push_screen(Confirmar(f"¿Borrar el agente {a['id']}?"), hecho)

    @on(Button.Pressed, "#ag-perfiles")
    @work(group="op")
    async def _ag_perfiles(self) -> None:
        try:
            perfiles = await self.api("GET", "/api/office/profiles")
        except Exception as e:  # noqa: BLE001
            self.error(e)
            return
        ops = [(f"{p.get('name')} · {corto(p.get('sector'), 50)}", p.get("id")) for p in perfiles]
        async def hecho(v) -> None:
            if v and v.get("perfil"):
                try:
                    r = await self.api("POST", "/api/office/profile", json={"id": v["perfil"]})
                    self.notify(f"Perfil aplicado: {corto(r, 200)}")
                    await self.cargar_agentes()
                except Exception as e:  # noqa: BLE001
                    self.error(e)
        self.push_screen(Formulario("Perfiles de oficina (agentes por gremio)", [("perfil", "Perfil", "", ops)]), hecho)

    @on(Button.Pressed, "#ag-actividad")
    @work(group="op")
    async def _ag_actividad(self) -> None:
        await self.ver("GET", "/api/agentes/actividad", "Actividad de los agentes")

    async def ver(self, metodo: str, ruta: str, titulo: str, **kw) -> None:
        try:
            self.push_screen(PantallaJSON(titulo, await self.api(metodo, ruta, **kw)))
        except Exception as e:  # noqa: BLE001
            self.error(e)

    # ------------------------------------------------------------------ memoria
    @on(Button.Pressed, "#me-actualizar")
    @on(Input.Submitted, "#me-q")
    @work(group="memoria", exclusive=True)
    async def cargar_memoria(self) -> None:
        q = self.query_one("#me-q", Input).value.strip()
        try:
            if q:
                d = await self.api("GET", "/api/memory/search", params={"q": q, "k": 50})
                filas = d if isinstance(d, list) else d.get("items", [])
            else:
                d = await self.api("GET", "/api/memory", params={"limit": 300})
                filas = d.get("items", [])
                self.query_one("#me-stats", Static).update(corto(d.get("stats"), 300))
            self.query_one("#me-tabla", Tabla).cargar([{**f, "content": corto(f.get("content") or f.get("text") or "", 120)}
                                                       for f in filas])
            self.memoria = filas
        except Exception as e:  # noqa: BLE001
            self.error(e)

    @on(Tabla.RowSelected, "#me-tabla")
    def _me_ver(self) -> None:
        f = self.query_one("#me-tabla", Tabla).actual()
        if f:
            orig = next((m for m in getattr(self, "memoria", []) if m.get("id") == f.get("id")), f)
            self.push_screen(PantallaJSON("Recuerdo", orig))

    @on(Button.Pressed, "#me-anadir")
    def _me_anadir(self) -> None:
        async def hecho(v) -> None:
            if v and v.get("content"):
                try:
                    await self.api("POST", "/api/memory", json={k: x for k, x in v.items() if x})
                    self.cargar_memoria()
                except Exception as e:  # noqa: BLE001
                    self.error(e)
        self.push_screen(Formulario("Añadir a la memoria", [("content", "Qué debe recordar", ""),
                                                            ("kind", "Tipo", "note", ["note", "fact", "preference", "behavior", "lesson", "skill", "example"])]),
                         hecho)

    @on(Button.Pressed, "#me-borrar")
    def _me_borrar(self) -> None:
        f = self.query_one("#me-tabla", Tabla).actual()
        if not f:
            return
        async def hecho(si: bool) -> None:
            if si:
                try:
                    await self.api("DELETE", f"/api/memory/{f['id']}")
                    self.cargar_memoria()
                except Exception as e:  # noqa: BLE001
                    self.error(e)
        self.push_screen(Confirmar(f"¿Olvidar este recuerdo?\n\n{f.get('content')}"), hecho)

    @on(Button.Pressed, "#me-consolidar")
    @work(group="op")
    async def _me_consolidar(self) -> None:
        await self.ver("POST", "/api/memory/consolidate", "Consolidación de la memoria", timeout=600)
        self.cargar_memoria()

    @on(Button.Pressed, "#me-grafo")
    @work(group="op")
    async def _me_grafo(self) -> None:
        await self.ver("GET", "/api/graph", "Grafo de conocimiento", params={"limit": 300})

    # ------------------------------------------------------------------ documentos
    @on(Button.Pressed, "#rg-actualizar")
    @on(Input.Submitted, "#rg-q")
    @work(group="rag", exclusive=True)
    async def cargar_rag(self) -> None:
        q = self.query_one("#rg-q", Input).value.strip()
        try:
            if q:
                await self.ver("GET", "/api/rag/search", f"Resultados para «{q}»", params={"q": q, "k": 10})
                return
            d = await self.api("GET", "/api/rag")
            self.query_one("#rg-stats", Static).update(corto(d.get("stats"), 300))
            self.query_one("#rg-tabla", Tabla).cargar(d.get("documents", []))
        except Exception as e:  # noqa: BLE001
            self.error(e)

    @on(Button.Pressed, "#rg-fichero")
    def _rg_fichero(self) -> None:
        async def hecho(v) -> None:
            ruta = os.path.expanduser((v or {}).get("ruta") or "")
            if not ruta:
                return
            if not os.path.isfile(ruta):
                self.notify(f"No existe el fichero {ruta}", severity="error")
                return
            try:
                with open(ruta, "rb") as fh:
                    r = await self.api("POST", "/api/rag/import", files={"files": (os.path.basename(ruta), fh.read())},
                                       data={"agent": v.get("agent") or ""}, timeout=900)
                self.notify(f"Importado: {corto(r, 200)}")
                self.cargar_rag()
            except Exception as e:  # noqa: BLE001
                self.error(e)
        self.push_screen(Formulario("Importar un documento", [("ruta", "Ruta del fichero en este equipo", "~/"),
                                                              ("agent", "Agente (vacío = todos)", "")]), hecho)

    @on(Button.Pressed, "#rg-url")
    def _rg_url(self) -> None:
        async def hecho(v) -> None:
            if v and v.get("url"):
                try:
                    r = await self.api("POST", "/api/rag/url", json={"url": v["url"], "agent": v.get("agent") or ""},
                                       timeout=300)
                    self.notify(f"Importada: {corto(r, 200)}")
                    self.cargar_rag()
                except Exception as e:  # noqa: BLE001
                    self.error(e)
        self.push_screen(Formulario("Importar una página web", [("url", "Dirección", "https://"),
                                                                 ("agent", "Agente (vacío = todos)", "")]), hecho)

    @on(Button.Pressed, "#rg-formatos")
    @work(group="op")
    async def _rg_formatos(self) -> None:
        await self.ver("GET", "/api/rag/formats", "Formatos que se pueden importar")

    @on(Tabla.RowSelected, "#rg-tabla")
    def _rg_ver(self) -> None:
        f = self.query_one("#rg-tabla", Tabla).actual()
        if f:
            self.push_screen(PantallaJSON(f.get("title") or "Documento", f))

    # ------------------------------------------------------------------ modelos
    @on(Button.Pressed, "#mo-actualizar")
    @work(group="modelos", exclusive=True)
    async def cargar_modelos(self) -> None:
        try:
            d = await self.api("GET", "/api/models")
            filas = []
            for m in d.get("catalog", []):
                s = m.get("size") or m.get("bytes") or 0
                filas.append({**m, "size_h": f"{s / 1e9:.1f} GB" if isinstance(s, (int, float)) and s else ""})
            self.query_one("#mo-tabla", Tabla).cargar(filas)
            act = d.get("active") or {}
            trabajos = d.get("jobs") or []
            self.query_one("#mo-activos", Static).update(
                "Activos: " + " · ".join(f"{k}: {v or '—'}" for k, v in act.items())
                + (f"   Descargas: {len(trabajos)}" if trabajos else ""))
        except Exception as e:  # noqa: BLE001
            self.error(e)

    @on(Button.Pressed, "#mo-activar")
    @work(group="op")
    async def _mo_activar(self) -> None:
        m = self.query_one("#mo-tabla", Tabla).actual()
        if m:
            try:
                await self.api("POST", f"/api/models/activate/{m['id']}", timeout=600)
                self.notify(f"Activado {m.get('name') or m['id']}")
            except Exception as e:  # noqa: BLE001
                self.error(e)
            self.cargar_modelos()

    @on(Button.Pressed, "#mo-borrar")
    def _mo_borrar(self) -> None:
        m = self.query_one("#mo-tabla", Tabla).actual()
        if not m:
            return
        async def hecho(si: bool) -> None:
            if si:
                try:
                    await self.api("DELETE", f"/api/models/{m['id']}")
                except Exception as e:  # noqa: BLE001
                    self.error(e)
                self.cargar_modelos()
        self.push_screen(Confirmar(f"¿Borrar el modelo {m.get('name') or m['id']} del disco?"), hecho)

    @on(Button.Pressed, "#mo-recomendados")
    @work(group="op")
    async def _mo_recomendados(self) -> None:
        try:
            d = await self.api("GET", "/api/models/recommended")
        except Exception as e:  # noqa: BLE001
            self.error(e)
            return
        items = d.get("items", [])
        ops = [(f"{i.get('name') or i.get('id')} · {i.get('kind', '')} · {corto(i.get('size') or i.get('size_h') or '', 12)}",
                i.get("id")) for i in items]
        async def hecho(v) -> None:
            if v and v.get("id"):
                try:
                    r = await self.api("POST", f"/api/models/recommended/{v['id']}", timeout=60)
                    self.notify(f"Descarga en marcha: {corto(r, 200)}")
                except Exception as e:  # noqa: BLE001
                    self.error(e)
                self.cargar_modelos()
        self.push_screen(Formulario(f"Modelos recomendados para este equipo (perfil {(d.get('profile') or {}).get('tier', '')})",
                                    [("id", "Modelo a descargar", "", ops)]), hecho)

    @on(Button.Pressed, "#mo-descargar")
    def _mo_descargar(self) -> None:
        async def hecho(v) -> None:
            if v and v.get("repo"):
                try:
                    r = await self.api("POST", "/api/models/download",
                                       json={"source": v.get("source") or "huggingface", "repo": v["repo"],
                                             "file": v.get("file") or "", "kind": v.get("kind") or ""})
                    self.notify(f"Descarga en marcha: {corto(r, 200)}")
                except Exception as e:  # noqa: BLE001
                    self.error(e)
                self.cargar_modelos()
        self.push_screen(Formulario("Descargar un modelo de cualquier repositorio", [
            ("source", "Origen", "huggingface", ["huggingface", "ollama", "modelscope", "civitai"]),
            ("repo", "Repositorio (p. ej. Qwen/Qwen2.5-3B-Instruct-GGUF)", ""),
            ("file", "Fichero (vacío = el adecuado)", ""),
            ("kind", "Tipo (vacío = automático)", "")]), hecho)

    @on(Button.Pressed, "#mo-buscar")
    def _mo_buscar(self) -> None:
        async def hecho(v) -> None:
            if v and v.get("q"):
                await self.ver("GET", "/api/models/search", f"Modelos: {v['q']}",
                               params={"q": v["q"], "source": v.get("source") or "huggingface"})
        self.push_screen(Formulario("Buscar modelos", [("q", "Buscar", ""),
                                                       ("source", "Origen", "huggingface",
                                                        ["huggingface", "ollama", "modelscope", "civitai"])]), hecho)

    @on(Button.Pressed, "#mo-turnos")
    @work(group="op")
    async def _mo_turnos(self) -> None:
        await self.ver("GET", "/api/turnos", "Turnos de modelos (memoria que usa cada uno)")

    @on(Tabla.RowSelected, "#mo-tabla")
    def _mo_ver(self) -> None:
        m = self.query_one("#mo-tabla", Tabla).actual()
        if m:
            self.push_screen(PantallaJSON(m.get("name") or "Modelo", m))

    # ------------------------------------------------------------------ herramientas
    @on(Button.Pressed, "#he-actualizar")
    @work(group="herr", exclusive=True)
    async def cargar_herramientas(self) -> None:
        try:
            d = await self.api("GET", "/api/tools")
            self.herramientas = d.get("tools", [])
            self.query_one("#he-tabla", Tabla).cargar([{**t, "description": corto(t.get("description") or "", 100)}
                                                       for t in self.herramientas])
        except Exception as e:  # noqa: BLE001
            self.error(e)

    @on(Button.Pressed, "#he-ver")
    @on(Tabla.RowSelected, "#he-tabla")
    def _he_ver(self) -> None:
        t = self.query_one("#he-tabla", Tabla).actual()
        if t:
            orig = next((x for x in getattr(self, "herramientas", []) if x.get("name") == t.get("name")), t)
            self.push_screen(PantallaJSON(t.get("name"), orig))

    @on(Button.Pressed, "#he-alternar")
    @work(group="op")
    async def _he_alternar(self) -> None:
        t = self.query_one("#he-tabla", Tabla).actual()
        if t:
            try:
                await self.api("POST", f"/api/tools/{t['name']}/enabled", json={"enabled": not t.get("enabled", True)})
            except Exception as e:  # noqa: BLE001
                self.error(e)
            self.cargar_herramientas()

    @on(Button.Pressed, "#he-auditoria")
    @work(group="op")
    async def _he_auditoria(self) -> None:
        await self.ver("GET", "/api/tools/audit", "Auditoría de herramientas (modo administrador)")

    @on(Button.Pressed, "#he-propuestas")
    @work(group="op")
    async def _he_propuestas(self) -> None:
        try:
            props = await self.api("GET", "/api/proposals")
        except Exception as e:  # noqa: BLE001
            self.error(e)
            return
        if not props:
            self.notify("No hay propuestas de herramientas nuevas")
            return
        ops = [(f"{p.get('name') or p.get('id')} · {p.get('status', '')}", p.get("id")) for p in props]
        async def hecho(v) -> None:
            if not v or not v.get("id"):
                return
            pid, acc = v["id"], v.get("accion") or "ver"
            try:
                if acc == "ver":
                    self.push_screen(PantallaJSON("Propuesta", next(p for p in props if p.get("id") == pid)))
                elif acc == "probar":
                    await self.ver("POST", f"/api/proposals/{pid}/test", "Prueba de la propuesta", timeout=300)
                else:
                    r = await self.api("POST", f"/api/proposals/{pid}/{'approve' if acc == 'aprobar' else 'reject'}",
                                       json={"note": v.get("nota") or ""})
                    self.notify(corto(r, 200))
                    self.cargar_herramientas()
            except Exception as e:  # noqa: BLE001
                self.error(e)
        self.push_screen(Formulario("Propuestas de herramientas (aprobar pide modo administrador)", [
            ("id", "Propuesta", "", ops), ("accion", "Acción", "ver", ["ver", "probar", "aprobar", "rechazar"]),
            ("nota", "Nota (opcional)", "")]), hecho)

    # ------------------------------------------------------------------ herrero
    @on(Button.Pressed, "#hr-actualizar")
    @work(group="herrero", exclusive=True)
    async def cargar_herrero(self) -> None:
        try:
            d = await self.api("GET", "/api/herrero/proyectos")
            filas = []
            for p in d.get("proyectos", []):
                f = p.get("fecha") or p.get("creado") or p.get("created") or ""
                if isinstance(f, (int, float)):
                    f = time.strftime("%d/%m/%Y %H:%M", time.localtime(f))
                filas.append({**p, "titulo": p.get("titulo") or p.get("nombre") or p.get("encargo") or "",
                              "fecha": f})
            self.query_one("#hr-tabla", Tabla).cargar(filas)
        except Exception as e:  # noqa: BLE001
            self.error(e)

    @on(Button.Pressed, "#hr-nuevo")
    def _hr_nuevo(self) -> None:
        async def hecho(v) -> None:
            if v and v.get("encargo"):
                self.notify("Herrero está preparando el proyecto…")
                try:
                    r = await self.api("POST", "/api/herrero/proyecto",
                                       json={"encargo": v["encargo"], "imagen_ia": v.get("imagen") == "sí"}, timeout=900)
                    self.push_screen(PantallaJSON("Proyecto de Herrero", r))
                except Exception as e:  # noqa: BLE001
                    self.error(e)
                self.cargar_herrero()
        self.push_screen(Formulario("Encargo para Herrero", [
            ("encargo", "Qué hay que fabricar (p. ej. «barandilla de 3 m para escalera»)", ""),
            ("imagen", "Imagen con IA", "sí", ["sí", "no"])]), hecho)

    @on(Button.Pressed, "#hr-ver")
    @on(Tabla.RowSelected, "#hr-tabla")
    @work(group="op")
    async def _hr_ver(self) -> None:
        p = self.query_one("#hr-tabla", Tabla).actual()
        if p and p.get("id") is not None:
            await self.ver("GET", f"/api/herrero/proyecto/{p['id']}", "Proyecto de Herrero")

    @on(Button.Pressed, "#hr-borrar")
    def _hr_borrar(self) -> None:
        p = self.query_one("#hr-tabla", Tabla).actual()
        if not p:
            return
        async def hecho(si: bool) -> None:
            if si:
                try:
                    await self.api("DELETE", f"/api/herrero/proyecto/{p['id']}")
                except Exception as e:  # noqa: BLE001
                    self.error(e)
                self.cargar_herrero()
        self.push_screen(Confirmar(f"¿Borrar el proyecto {p.get('titulo') or p['id']}?"), hecho)

    @on(Button.Pressed, "#hr-estado")
    @work(group="op")
    async def _hr_estado(self) -> None:
        await self.ver("GET", "/api/herrero", "Herrero")

    # ------------------------------------------------------------------ mundo y sistema
    async def texto(self, destino: str, metodo: str, ruta: str, **kw) -> None:
        ta = self.query_one(destino, TextArea)
        ta.text = "Cargando…"
        try:
            ta.text = bonito(await self.api(metodo, ruta, **kw))
        except Exception as e:  # noqa: BLE001
            ta.text = f"Error: {e}"

    @on(Button.Pressed, "#t-mundo Button")
    def _mundo(self, ev: Button.Pressed) -> None:
        rutas = {"mu-resumen": ("GET", "/api/mundo/resumen"), "mu-fuentes": ("GET", "/api/mundo"),
                 "mu-paises": ("GET", "/api/mundo/paises"), "mu-registros": ("GET", "/api/mundo/registros"),
                 "mu-actualizar": ("POST", "/api/mundo/actualizar")}
        m, r = rutas[ev.button.id]
        kw = {"json": {"fuente": ""}, "timeout": 600} if m == "POST" else {}
        self.run_worker(self.texto("#mu-texto", m, r, **kw), group="mundo", exclusive=True)

    @on(Button.Pressed, "#si-estado, #si-hw, #si-motores, #si-servicio, #si-logs, #si-outputs, #si-descargas")
    def _sistema(self, ev: Button.Pressed) -> None:
        rutas = {"si-estado": "/api/status", "si-hw": "/api/hardware", "si-motores": "/api/motores",
                 "si-servicio": "/api/service", "si-logs": "/api/admin/logs", "si-outputs": "/api/outputs",
                 "si-descargas": "/api/downloads"}
        self.run_worker(self.texto("#si-texto", "GET", rutas[ev.button.id]), group="sistema", exclusive=True)

    @on(Button.Pressed, "#si-config")
    @work(group="op")
    async def _config(self) -> None:
        try:
            d = await self.api("GET", "/api/config")
        except Exception as e:  # noqa: BLE001
            self.error(e)
            return
        async def guardar(v) -> None:
            if v is not None:
                try:
                    await self.api("PUT", "/api/config", json=v)
                    self.notify("Configuración guardada")
                except Exception as e:  # noqa: BLE001
                    self.error(e)
        self.push_screen(PantallaJSON("Configuración (algunas claves piden modo administrador)", d, editable=True),
                         guardar)

    @on(Button.Pressed, "#si-login")
    def _login(self) -> None:
        async def hecho(v) -> None:
            if v and v.get("pin"):
                try:
                    self.token = (await self.api("POST", "/api/admin/login", json={"pin": v["pin"]})).get("token", "")
                    self.notify("Modo administrador activado (8 horas)")
                    self.conectar()
                except Exception as e:  # noqa: BLE001
                    self.error(e)
        self.push_screen(Formulario("Modo administrador", [("pin", "PIN", "", True)]), hecho)

    @on(Button.Pressed, "#si-pin")
    def _pin(self) -> None:
        async def hecho(v) -> None:
            if v and v.get("pin"):
                try:
                    if self.token:
                        await self.api("POST", "/api/admin/pin", json={"pin": v["pin"]})
                        self.notify("PIN cambiado")
                    else:
                        r = await self.api("POST", "/api/admin/setup", json={"pin": v["pin"]})
                        self.token = r.get("token", "") if isinstance(r, dict) else ""
                        self.notify("PIN creado")
                except Exception as e:  # noqa: BLE001
                    self.error(e)
        self.push_screen(Formulario("Crear o cambiar el PIN de administrador", [("pin", "PIN nuevo", "", True)]), hecho)

    @on(Button.Pressed, "#si-logout")
    @work(group="op")
    async def _logout(self) -> None:
        if self.token:
            try:
                await self.api("POST", "/api/admin/logout")
            except Exception:  # noqa: BLE001
                pass
        self.token = ""
        self.notify("Modo administrador cerrado")

    # ------------------------------------------------------------------ ordenes de consola
    @on(ListView.Selected, "#or-lista")
    def _orden(self, ev: ListView.Selected) -> None:
        titulo, args = ORDENES[ev.list_view.index or 0]
        with self.suspend():
            print(f"\n== {titulo} ==\n")
            try:
                subprocess.call(ORDEN + args)
            except FileNotFoundError as e:
                print(f"No se pudo abrir: {e}")
            input("\nPulsa Intro para volver a la Oficina…")

    # ------------------------------------------------------------------ cargas al cambiar de pestana
    @on(TabbedContent.TabActivated)
    def _pestana(self, ev: TabbedContent.TabActivated) -> None:
        cargas = {"t-memoria": self.cargar_memoria, "t-rag": self.cargar_rag, "t-modelos": self.cargar_modelos,
                  "t-herr": self.cargar_herramientas, "t-herrero": self.cargar_herrero}
        pid = ev.pane.id if ev.pane else ""
        if pid in cargas and not getattr(self, f"_cargado_{pid}", False):
            setattr(self, f"_cargado_{pid}", True)
            cargas[pid]()
        elif pid == "t-mundo" and not self.query_one("#mu-texto", TextArea).text:
            self.run_worker(self.texto("#mu-texto", "GET", "/api/mundo/resumen"))
        elif pid == "t-sistema" and not self.query_one("#si-texto", TextArea).text:
            self.run_worker(self.texto("#si-texto", "GET", "/api/status"))


def main() -> None:
    Oficina().run()


if __name__ == "__main__":
    main()
