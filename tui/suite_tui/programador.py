"""Programador (CodeForge) en modo texto (programador-tui).

Usa el mismo servidor que la WebUI de CodeForge (http://127.0.0.1:7860, el de `programador webui`) y,
si no esta en marcha, lo arranca. Asi hace lo mismo que la interfaz web: lanzar tareas al agente y
seguir en directo su plan, acciones, pruebas y reflexiones, responder a sus permisos y preguntas,
chatear (con conversaciones guardadas), ver y editar el workspace, la memoria, el grafo de
conocimiento, los modelos, las herramientas y la configuracion, y llamar a cualquier ruta de su API.
"""
from __future__ import annotations

import asyncio
import json
import os
import subprocess

import httpx
from textual.markup import escape
from textual import on, work
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.widgets import (Button, Footer, Header, Input, Label, ListItem, ListView, Static, TabbedContent,
                             TabPane, TextArea)

from .comun import (AppSuite, Chat, Confirmar, ConsolaApi, Formulario, PantallaJSON, Servicio, Tabla, bonito,
                    tema)

PUERTO = int(os.environ.get("CODEFORGE_PORT", "7860"))
BASE = f"http://127.0.0.1:{PUERTO}"
ORDEN = os.environ.get("PROGRAMADOR_ORDEN", "/usr/local/bin/programador").split()
AYUDA = """Programador (CodeForge) en modo texto

- Tarea: describe lo que quieres (Ctrl+Intro o «Lanzar») y sigue al agente en directo: plan, acciones,
  resultados, verificación y reflexión. Si pide permiso o pregunta algo, sale una ventana.
- Chat: conversaciones guardadas; el agente puede usar herramientas y aprender de lo que le cuentas.
- Workspace: los ficheros de ~/CodeForge/workspace; Intro abre, Ctrl+S guarda.
- Memoria, Grafo, Modelos, Herramientas, Configuración (YAML) y Estado: como en la WebUI.
- API: cualquier ruta de la WebUI.
La WebUI completa está también en el panel de la red local (HUD), app «Programador».
Ctrl+Q sale (el servidor sigue si lo arrancó el panel)."""


class Programador(AppSuite):
    TITLE = "Programador"
    SUB_TITLE = "CodeForge"
    AYUDA = AYUDA
    CSS = AppSuite.CSS + """
    #t-objetivo { height: 5; }
    #lado-chat { width: 34; border-right: solid $panel; }
    #ficheros { width: 40; border-right: solid $panel; }
    """

    def __init__(self):
        super().__init__()
        self.srv = Servicio("programador", PUERTO, ORDEN + ["webui"])
        self.desde = 0
        self.conv: int | None = None
        self.ruta_ws = ""
        self.fichero = ""
        self.burbuja_tarea = None

    def cliente(self, **kw) -> httpx.AsyncClient:
        return httpx.AsyncClient(base_url=BASE, timeout=kw.pop("timeout", 60), **kw)

    async def api(self, metodo: str, ruta: str, **kw):
        async with self.cliente(timeout=kw.pop("timeout", 60)) as c:
            r = await c.request(metodo, ruta, **kw)
        datos = r.json()
        if r.status_code >= 400:
            raise RuntimeError(datos.get("error") if isinstance(datos, dict) else datos)
        return datos

    def compose(self) -> ComposeResult:
        yield Header()
        with TabbedContent(id="tabs"):
            with TabPane("Tarea", id="t-tarea"):
                yield TextArea(id="t-objetivo")
                with Horizontal(classes="barra"):
                    yield Button("Lanzar", id="t-lanzar", variant="primary")
                    yield Button("Parar", id="t-parar", variant="error")
                    yield Button("Limpiar", id="t-limpiar")
                    yield Static("", id="t-estado")
                yield Chat(id="t-log")
            with TabPane("Chat", id="t-chat"):
                with Horizontal():
                    with Vertical(id="lado-chat"):
                        with Horizontal(classes="barra"):
                            yield Button("Nueva", id="c-nueva", variant="primary")
                            yield Button("Borrar", id="c-borrar", variant="error")
                            yield Button("Exportar", id="c-exportar")
                        yield ListView(id="c-lista")
                    with Vertical():
                        yield Chat(id="c-chat")
                        yield Input(placeholder="Escribe y pulsa Intro…", id="c-entrada")
            with TabPane("Workspace", id="t-ws"):
                with Horizontal():
                    with Vertical(id="ficheros"):
                        yield Static("", id="w-ruta", markup=False)
                        yield ListView(id="w-lista")
                    with Vertical():
                        with Horizontal(classes="barra"):
                            yield Button("Guardar", id="w-guardar", variant="primary")
                            yield Button("Nuevo fichero", id="w-nuevo")
                            yield Static("", id="w-fichero", markup=False)
                        yield TextArea("", id="w-texto", show_line_numbers=True)
            with TabPane("Memoria", id="t-memoria"):
                with Horizontal(classes="barra"):
                    yield Button("Actualizar", id="m-actualizar", variant="primary")
                yield TextArea("", read_only=True, id="m-texto")
            with TabPane("Grafo", id="t-grafo"):
                with Horizontal(classes="barra"):
                    yield Input(placeholder="buscar en el grafo…", id="g-buscar")
                    yield Button("Añadir nodo", id="g-nuevo")
                    yield Button("Ver nodo", id="g-ver")
                yield Tabla([("id", "id"), ("label", "nodo"), ("type", "tipo"), ("weight", "peso"), ("content", "contenido")],
                            id="g-tabla")
            with TabPane("Modelos", id="t-modelos"):
                with Horizontal(classes="barra"):
                    yield Button("Actualizar", id="mo-actualizar", variant="primary")
                    yield Button("Activar", id="mo-activar")
                    yield Button("Desactivar", id="mo-desactivar")
                    yield Button("Descargar…", id="mo-descargar")
                    yield Button("Buscar en Hugging Face…", id="mo-buscar")
                    yield Button("Borrar", id="mo-borrar", variant="error")
                    yield Button("Instalar el adecuado (setup)", id="mo-setup")
                yield Static("", id="mo-resumen", markup=False)
                yield Tabla([("name", "modelo"), ("kind", "tipo"), ("role", "rol"), ("active", "activo"),
                             ("size_h", "tamaño"), ("path", "ruta")], id="mo-tabla")
            with TabPane("Herramientas", id="t-herr"):
                with Horizontal(classes="barra"):
                    yield Button("Actualizar", id="h-actualizar", variant="primary")
                    yield Button("Ver código", id="h-codigo")
                    yield Button("Catálogo", id="h-catalogo")
                yield Tabla([("name", "herramienta"), ("risk", "riesgo"), ("source", "origen"), ("description", "descripción")],
                            id="h-tabla")
            with TabPane("Configuración", id="t-config"):
                with Horizontal(classes="barra"):
                    yield Button("Guardar", id="cfg-guardar", variant="primary")
                    yield Button("Recargar", id="cfg-recargar")
                    yield Static("", id="cfg-ruta", markup=False)
                yield TextArea("", language="yaml", id="cfg-texto")
            with TabPane("Estado", id="t-estado2"):
                with Horizontal(classes="barra"):
                    yield Button("Estado", id="e-estado", variant="primary")
                    yield Button("Diagnóstico (doctor)", id="e-doctor")
                    yield Button("Hardware", id="e-hardware")
                    yield Button("FreeLLMAPI", id="e-free")
                    yield Button("Arrancar llama-server", id="e-llama")
                    yield Button("Dónde corre cada parte", id="e-placement")
                yield TextArea("", read_only=True, id="e-texto")
            with TabPane("API", id="t-api"):
                yield ConsolaApi(self.cliente, rutas=["GET /api/status", "GET /api/config", "GET /api/placement",
                                                      "GET /api/tools", "GET /api/tool_catalog", "GET /api/memory",
                                                      "GET /api/chat", "GET /api/graph", "GET /api/models",
                                                      "GET /api/files", "GET /api/themes", "POST /api/stop",
                                                      "POST /api/start_server", "POST /api/plugin", "POST /api/theme"])
        yield Static("", id="estado", markup=False)
        yield Footer()

    def on_mount(self) -> None:
        tema(self)
        self.conectar()

    @work(exclusive=True, group="conectar")
    async def conectar(self) -> None:
        try:
            self.estado("Arrancando la WebUI de CodeForge…")
            await self.srv.arrancar(aviso=self.estado)
            st = await self.api("GET", "/api/status")
            self.desde = int(st.get("last_event") or 0)
            self.pintar_estado(st)
            self.eventos()
        except Exception as e:  # noqa: BLE001
            self.error(e)
            self.estado(f"Sin servidor: {e}")
            return
        # cada parte por separado: el chat necesita un modelo y no debe tapar el resto
        for carga in (self.cargar_config, lambda: self.cargar_ws(""), self.cargar_chats):
            try:
                await carga()
            except Exception as e:  # noqa: BLE001
                self.error(e)

    def pintar_estado(self, st: dict) -> None:
        fl = st.get("freellmapi") or {}
        motor = st.get("backend")
        extra = f" · FreeLLMAPI {'listo' if fl.get('up') else 'sin conexión'}" if fl else ""
        self.estado(f"{motor} · modelo {st.get('model')}{'' if st.get('model_exists') else ' (sin descargar)'}"
                    f"{extra} · workspace {st.get('workspace')}")
        self.query_one("#t-estado", Static).update("tarea en curso" if st.get("running") else "")

    # ------------------------------------------------------------------ eventos (SSE)
    @work(group="eventos")
    async def eventos(self) -> None:
        while True:
            try:
                async with httpx.AsyncClient(base_url=BASE, timeout=httpx.Timeout(10, read=60)) as c:
                    async with c.stream("GET", f"/api/events?since={self.desde}") as r:
                        async for linea in r.aiter_lines():
                            if linea.startswith("data:"):
                                e = json.loads(linea[5:])
                                self.desde = e["id"] + 1
                                await self.evento(e)
            except Exception:  # noqa: BLE001
                await asyncio.sleep(2)

    async def evento(self, e: dict) -> None:
        k, d = e.get("kind"), e.get("data") or {}
        log = self.query_one("#t-log", Chat)
        if k == "task_start":
            log.nuevo("usuario", f"**Tarea:** {d.get('goal')}")
            self.query_one("#t-estado", Static).update("tarea en curso…")
        elif k == "status":
            self.estado(d.get("text", ""))
        elif k == "recall":
            log.nuevo("sistema", f"Recuerda {d.get('lessons')} lecciones y {d.get('skills')} procedimientos.")
        elif k == "plan":
            pasos = d.get("steps") or d.get("plan") or d
            if isinstance(pasos, list):
                txt = "\n".join(f"{i + 1}. {p if isinstance(p, str) else p.get('step') or bonito(p)}" for i, p in enumerate(pasos))
            else:
                txt = bonito(pasos)
            log.nuevo("ia", f"**Plan**\n\n{txt}")
        elif k == "act":
            log.nuevo("herramienta", f"🔧 **{d.get('tool') or d.get('action')}** {d.get('thought', '')}\n\n```\n"
                                     f"{json.dumps(d.get('args'), ensure_ascii=False)[:800]}\n```")
        elif k == "observe":
            ok = d.get("ok")
            log.nuevo("herramienta", f"{'✓' if ok else '✗'} {str(d.get('observation') or d.get('result') or bonito(d))[:1500]}")
        elif k == "verify":
            log.nuevo("sistema", f"**Verificación:** {'correcta' if d.get('ok') else 'falla'} — {d.get('feedback', '')}")
        elif k == "reflect":
            log.nuevo("sistema", f"**Reflexión:** {d.get('lesson') or d.get('text') or bonito(d)}")
        elif k == "stuck":
            log.nuevo("sistema", f"⚠ {d.get('message')}")
        elif k == "commit":
            log.nuevo("sistema", f"git commit: {d.get('message')}")
        elif k == "task_end":
            ficheros = "\n".join(f"- {f}" for f in d.get("files") or [])
            log.nuevo("ia", f"**{d.get('status')}** en {d.get('steps', '?')} pasos\n\n{d.get('answer', '')}"
                            + (f"\n\nFicheros:\n{ficheros}" if ficheros else ""))
            self.query_one("#t-estado", Static).update("")
            await self.cargar_ws(self.ruta_ws)
        elif k == "confirm":
            self.push_screen(Confirmar(f"El agente pide permiso:\n\n{d.get('text')}"),
                             lambda si, q=d.get("id"): self.run_worker(self.responder(q, bool(si))))
        elif k == "ask":
            self.push_screen(Formulario("El agente pregunta", [("r", d.get("text", ""), "")]),
                             lambda v, q=d.get("id"): self.run_worker(self.responder(q, (v or {}).get("r") or "")))
        elif k == "chat_step":
            c = self.query_one("#c-chat", Chat)
            if d.get("tool"):
                c.nuevo("herramienta", f"🔧 {d.get('tool')} {d.get('thought', '')}"
                                       + (f"\n↳ {str(d.get('result'))[:600]}" if d.get("result") else ""))
            elif d.get("error"):
                c.nuevo("sistema", f"⚠ {d.get('error')}")
        elif k == "chat_learn":
            self.notify("Aprendido de la conversación.")
        elif k in ("model_job", "model_progress"):
            self.estado(f"Modelos: {d}")

    async def responder(self, qid: str, valor) -> None:
        try:
            await self.api("POST", "/api/answer", json={"id": qid, "value": valor})
        except Exception as e:  # noqa: BLE001
            self.error(e)

    # ------------------------------------------------------------------ tarea
    @on(Button.Pressed, "#t-lanzar")
    @work(group="op")
    async def _lanzar(self) -> None:
        meta = self.query_one("#t-objetivo", TextArea).text.strip()
        if not meta:
            self.notify("Escribe la tarea.", severity="warning")
            return
        try:
            await self.api("POST", "/api/run", json={"goal": meta})
        except Exception as e:  # noqa: BLE001
            self.error(e)

    @on(Button.Pressed, "#t-parar")
    @work(group="op")
    async def _parar(self) -> None:
        try:
            await self.api("POST", "/api/stop", json={})
        except Exception as e:  # noqa: BLE001
            self.error(e)

    @on(Button.Pressed, "#t-limpiar")
    def _limpiar(self) -> None:
        self.query_one("#t-log", Chat).limpiar()

    # ------------------------------------------------------------------ chat
    async def cargar_chats(self) -> None:
        d = await self.api("GET", "/api/chat")
        lv = self.query_one("#c-lista", ListView)
        await lv.clear()
        for c in d.get("conversations", []):
            it = ListItem(Label(f"{escape(str(c.get('title') or 'Conversación'))}\n[dim]{str(c.get('updated') or c.get('created') or '')[:16]}[/dim]"))
            it.conv = c.get("id")
            await lv.append(it)

    async def abrir_chat(self, conv: int) -> None:
        self.conv = conv
        d = await self.api("GET", f"/api/chat?conv={conv}")
        ch = self.query_one("#c-chat", Chat)
        ch.limpiar()
        for m in d.get("messages", []):
            ch.nuevo("usuario" if m.get("role") == "user" else "ia", m.get("content", ""))

    @on(ListView.Selected, "#c-lista")
    def _abrir_chat(self, ev: ListView.Selected) -> None:
        conv = getattr(ev.item, "conv", None)
        if conv is not None:
            self.run_worker(self.abrir_chat(conv), exclusive=True, group="chat-abrir")

    @on(Button.Pressed, "#c-nueva")
    @work(group="op")
    async def _nueva(self) -> None:
        d = await self.api("POST", "/api/chat", json={"action": "new"})
        await self.cargar_chats()
        await self.abrir_chat(d["conv"])

    @on(Button.Pressed, "#c-borrar")
    def _borrar(self) -> None:
        if self.conv is None:
            return

        async def hecho(si: bool | None) -> None:
            if si:
                await self.api("POST", "/api/chat", json={"action": "delete", "conv": self.conv})
                self.conv = None
                self.query_one("#c-chat", Chat).limpiar()
                await self.cargar_chats()
        self.push_screen(Confirmar("¿Borrar esta conversación?"), hecho)

    @on(Button.Pressed, "#c-exportar")
    @work(group="op")
    async def _exportar(self) -> None:
        if self.conv is None:
            return
        d = await self.api("POST", "/api/chat", json={"action": "export", "conv": self.conv})
        ruta = os.path.expanduser(f"~/conversacion-{self.conv}.md")
        with open(ruta, "w", encoding="utf-8") as f:
            f.write(d.get("markdown", ""))
        self.notify(f"Exportada en {ruta}")

    @on(Input.Submitted, "#c-entrada")
    def _enviar(self, ev: Input.Submitted) -> None:
        t = ev.value.strip()
        if t:
            ev.input.value = ""
            self.charlar(t)

    @work(exclusive=True, group="chat")
    async def charlar(self, texto: str) -> None:
        ch = self.query_one("#c-chat", Chat)
        ch.nuevo("usuario", texto)
        b = ch.nuevo("ia", "…")
        try:
            d = await self.api("POST", "/api/chat", json={"action": "send", "conv": self.conv, "text": texto},
                               timeout=900)
            self.conv = d.get("conv", self.conv)
            b.poner(d.get("reply") or d.get("answer") or d.get("text") or bonito(d))
            await self.cargar_chats()
        except Exception as e:  # noqa: BLE001
            b.poner(f"**Error:** {e}")

    # ------------------------------------------------------------------ workspace
    async def cargar_ws(self, ruta: str) -> None:
        try:
            d = await self.api("GET", "/api/files", params={"path": ruta})
        except Exception as e:  # noqa: BLE001
            self.error(e)
            return
        self.ruta_ws = d.get("path", "")
        self.query_one("#w-ruta", Static).update(f"/{self.ruta_ws}")
        lv = self.query_one("#w-lista", ListView)
        await lv.clear()
        if self.ruta_ws:
            it = ListItem(Label("📁 .."))
            it.ruta, it.dir = os.path.dirname(self.ruta_ws), True
            await lv.append(it)
        for f in d.get("items", []):
            es_dir = f.get("dir") or f.get("type") == "dir" or f.get("is_dir")
            it = ListItem(Label(("📁 " if es_dir else "   ") + escape(str(f.get("name", "")))))
            it.ruta, it.dir = f.get("path") or (f"{self.ruta_ws}/{f.get('name')}".lstrip("/")), es_dir
            await lv.append(it)

    @on(ListView.Selected, "#w-lista")
    def _ws(self, ev: ListView.Selected) -> None:
        it = ev.item
        if getattr(it, "dir", False):
            self.run_worker(self.cargar_ws(it.ruta), exclusive=True, group="ws")
        else:
            self.run_worker(self.abrir_fichero(it.ruta), exclusive=True, group="ws")

    async def abrir_fichero(self, ruta: str) -> None:
        try:
            d = await self.api("GET", "/api/file", params={"path": ruta})
            self.fichero = ruta
            self.query_one("#w-fichero", Static).update(ruta)
            self.query_one("#w-texto", TextArea).text = d.get("content", "")
        except Exception as e:  # noqa: BLE001
            self.error(e)

    @on(Button.Pressed, "#w-guardar")
    @work(group="op")
    async def _guardar_fichero(self) -> None:
        if not self.fichero:
            return
        try:
            await self.api("POST", "/api/file", json={"path": self.fichero, "content": self.query_one("#w-texto", TextArea).text})
            self.notify(f"Guardado {self.fichero}")
        except Exception as e:  # noqa: BLE001
            self.error(e)

    @on(Button.Pressed, "#w-nuevo")
    def _nuevo_fichero(self) -> None:
        def hecho(v: dict | None) -> None:
            if v and v.get("ruta"):
                self.fichero = v["ruta"].lstrip("/")
                self.query_one("#w-fichero", Static).update(self.fichero)
                self.query_one("#w-texto", TextArea).text = ""
        self.push_screen(Formulario("Nuevo fichero", [("ruta", "Ruta dentro del workspace", f"{self.ruta_ws}/nuevo.txt".lstrip("/"))]), hecho)

    # ------------------------------------------------------------------ memoria y grafo
    @on(Button.Pressed, "#m-actualizar")
    @work(group="op")
    async def _memoria(self) -> None:
        try:
            self.query_one("#m-texto", TextArea).text = bonito(await self.api("GET", "/api/memory"))
        except Exception as e:  # noqa: BLE001
            self.error(e)

    @on(Input.Submitted, "#g-buscar")
    @work(group="op")
    async def _buscar_grafo(self, ev: Input.Submitted) -> None:
        try:
            if ev.value.strip():
                d = await self.api("GET", "/api/graph", params={"search": ev.value.strip()})
                filas = [r.get("node", r) if isinstance(r, dict) else {"label": str(r)} for r in d.get("results", [])]
            else:
                d = await self.api("GET", "/api/graph")
                filas = d.get("nodes", [])
            self.query_one("#g-tabla", Tabla).cargar(filas)
        except Exception as e:  # noqa: BLE001
            self.error(e)

    @on(Button.Pressed, "#g-ver")
    @on(Tabla.RowSelected, "#g-tabla")
    @work(group="op")
    async def _ver_nodo(self) -> None:
        n = self.query_one("#g-tabla", Tabla).actual()
        if not n or "id" not in n:
            return
        d = await self.api("GET", "/api/graph", params={"node": n["id"]})

        async def hecho(v) -> None:
            if v and isinstance(v, dict) and v.get("node"):
                nodo = v["node"]
                await self.api("POST", "/api/graph", json={"action": "update_node", "id": n["id"],
                                                           **{k: nodo[k] for k in ("label", "type", "content", "weight") if k in nodo}})
                self.notify("Nodo guardado.")
        self.push_screen(PantallaJSON(f"Nodo {n.get('label')}", d, editable=True), hecho)

    @on(Button.Pressed, "#g-nuevo")
    def _nuevo_nodo(self) -> None:
        async def hecho(v: dict | None) -> None:
            if v and v.get("label"):
                try:
                    await self.api("POST", "/api/graph", json={"action": "add_node", **v})
                    self.notify("Nodo añadido.")
                except Exception as e:  # noqa: BLE001
                    self.error(e)
        self.push_screen(Formulario("Nuevo nodo", [("label", "Nombre", ""), ("type", "Tipo", "concepto"),
                                                   ("content", "Contenido", "")]), hecho)

    # ------------------------------------------------------------------ modelos
    @on(Button.Pressed, "#mo-actualizar")
    @work(group="op")
    async def _modelos(self) -> None:
        try:
            d = await self.api("GET", "/api/models")
            filas = d.get("models", [])
            for f in filas:
                s = f.get("size") or 0
                f["size_h"] = f"{s / 1e9:.1f} GB" if isinstance(s, (int, float)) and s else ""
            self.query_one("#mo-tabla", Tabla).cargar(filas)
            self.query_one("#mo-resumen", Static).update(bonito(d.get("summary"))[:400])
        except Exception as e:  # noqa: BLE001
            self.error(e)

    async def accion_modelo(self, cuerpo: dict) -> None:
        try:
            r = await self.api("POST", "/api/models", json=cuerpo, timeout=600)
            self.notify(str(r)[:300])
        except Exception as e:  # noqa: BLE001
            self.error(e)
        self._modelos()

    @on(Button.Pressed, "#mo-activar")
    def _activar(self) -> None:
        m = self.query_one("#mo-tabla", Tabla).actual()
        if m:
            self.run_worker(self.accion_modelo({"action": "activate", "path": m.get("path"), "role": m.get("role")}))

    @on(Button.Pressed, "#mo-desactivar")
    def _desactivar(self) -> None:
        m = self.query_one("#mo-tabla", Tabla).actual()
        if m:
            self.run_worker(self.accion_modelo({"action": "deactivate", "path": m.get("path"), "role": m.get("role") or m.get("kind")}))

    @on(Button.Pressed, "#mo-borrar")
    def _borrar_modelo(self) -> None:
        m = self.query_one("#mo-tabla", Tabla).actual()
        if not m:
            return
        self.push_screen(Confirmar(f"¿Borrar {m.get('name')} del disco?"),
                         lambda si: si and self.run_worker(self.accion_modelo({"action": "delete", "path": m.get("path"), "confirm": "BORRAR"})))

    @on(Button.Pressed, "#mo-descargar")
    def _descargar(self) -> None:
        def hecho(v: dict | None) -> None:
            if v and (v.get("url") or v.get("repo")):
                self.run_worker(self.accion_modelo({"action": "download", **v}))
        self.push_screen(Formulario("Descargar modelo", [("url", "URL directa (o vacía)", ""),
                                                         ("repo", "Repositorio de Hugging Face (usuario/repo)", ""),
                                                         ("filename", "Fichero del repositorio (.gguf)", ""),
                                                         ("kind", "Tipo (vacío = automático)", "")]), hecho)

    @on(Button.Pressed, "#mo-buscar")
    def _buscar_hf(self) -> None:
        async def hecho(v: dict | None) -> None:
            if v and v.get("q"):
                d = await self.api("GET", "/api/models", params={"search": v["q"], "kind": v.get("kind") or ""})
                self.push_screen(PantallaJSON("Resultados de Hugging Face (usa «Descargar…» con el repositorio y el fichero)", d))
        self.push_screen(Formulario("Buscar modelos en Hugging Face", [("q", "Buscar", "qwen coder gguf"), ("kind", "Tipo (opcional)", "")]), hecho)

    @on(Button.Pressed, "#mo-setup")
    def _setup(self) -> None:
        with self.suspend():
            subprocess.call(ORDEN + ["setup", "--model"])
            input("\nPulsa Intro para volver…")

    # ------------------------------------------------------------------ herramientas
    @on(Button.Pressed, "#h-actualizar")
    @work(group="op")
    async def _herramientas(self) -> None:
        try:
            d = await self.api("GET", "/api/tools")
            self.query_one("#h-tabla", Tabla).cargar(d.get("tools", []))
        except Exception as e:  # noqa: BLE001
            self.error(e)

    @on(Button.Pressed, "#h-codigo")
    @on(Tabla.RowSelected, "#h-tabla")
    @work(group="op")
    async def _codigo(self) -> None:
        h = self.query_one("#h-tabla", Tabla).actual()
        if h:
            d = await self.api("GET", "/api/tool_source", params={"name": h.get("name")})
            self.push_screen(PantallaJSON(h.get("name"), d.get("source") or bonito(d), es_texto=True))

    @on(Button.Pressed, "#h-catalogo")
    @work(group="op")
    async def _catalogo(self) -> None:
        self.push_screen(PantallaJSON("Catálogo de herramientas de IA", await self.api("GET", "/api/tool_catalog")))

    # ------------------------------------------------------------------ configuración
    async def cargar_config(self) -> None:
        d = await self.api("GET", "/api/config")
        self.query_one("#cfg-ruta", Static).update(d.get("path", ""))
        self.query_one("#cfg-texto", TextArea).text = d.get("yaml", "")

    @on(Button.Pressed, "#cfg-recargar")
    def _recargar_cfg(self) -> None:
        self.run_worker(self.cargar_config())

    @on(Button.Pressed, "#cfg-guardar")
    @work(group="op")
    async def _guardar_cfg(self) -> None:
        try:
            await self.api("POST", "/api/config", json={"yaml": self.query_one("#cfg-texto", TextArea).text})
            self.notify("Configuración guardada: la próxima tarea la usa.")
        except Exception as e:  # noqa: BLE001
            self.error(e)

    # ------------------------------------------------------------------ estado
    @on(Button.Pressed, "#e-estado")
    @on(Button.Pressed, "#e-placement")
    @on(Button.Pressed, "#e-llama")
    @work(group="op")
    async def _estado(self, ev: Button.Pressed) -> None:
        try:
            if ev.button.id == "e-estado":
                d = await self.api("GET", "/api/status")
                self.pintar_estado(d)
            elif ev.button.id == "e-placement":
                d = await self.api("GET", "/api/placement")
            else:
                d = await self.api("POST", "/api/start_server", json={}, timeout=300)
            self.query_one("#e-texto", TextArea).text = bonito(d)
        except Exception as e:  # noqa: BLE001
            self.error(e)

    @on(Button.Pressed, "#e-doctor")
    @on(Button.Pressed, "#e-hardware")
    @on(Button.Pressed, "#e-free")
    @work(group="op", thread=True)
    def _orden(self, ev: Button.Pressed) -> None:
        sub = {"e-doctor": ["doctor"], "e-hardware": ["hardware"], "e-free": ["freellmapi"]}[ev.button.id]
        try:
            r = subprocess.run(ORDEN + sub, capture_output=True, text=True, timeout=300,
                               env={**os.environ, "NO_COLOR": "1"})
            txt = (r.stdout + r.stderr).strip()
        except Exception as e:  # noqa: BLE001
            txt = f"Error: {e}"
        self.call_from_thread(lambda: setattr(self.query_one("#e-texto", TextArea), "text", txt))

    def on_unmount(self) -> None:
        self.srv.parar()


def main() -> None:
    Programador().run()


if __name__ == "__main__":
    main()
