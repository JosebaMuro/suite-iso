"""LangGraph Chat en modo texto (langgraph-tui).

Habla con el mismo servidor del agente que la app de escritorio (lgchat-server, API de LangGraph en
http://127.0.0.1:2024) y usa la misma configuracion (~/.config/LangGraphChat/config.json) y las mismas
conversaciones. Si el servidor no esta en marcha, lo arranca. Funciones: conversaciones (nueva, abrir,
borrar), chat con respuesta en directo y llamadas a herramientas, configuracion del modelo (Ollama,
cualquier API compatible con OpenAI o el FreeLLMAPI de la suite), registro del servidor y consola de la API.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import httpx
from textual.markup import escape
from textual import on, work
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.widgets import (Button, Footer, Header, Input, Label, ListItem, ListView, Select, Static,
                             TabbedContent, TabPane, TextArea)

from .comun import AppSuite, Chat, Confirmar, ConsolaApi, Servicio, bonito, escucha, tema

DEFAULTS = {
    "provider": "ollama", "model": "llama3.1:8b", "base_url": "", "api_key": "", "temperature": 0.3,
    "system_prompt": "Eres un asistente útil. Responde en el idioma del usuario. "
                     "Usa las herramientas cuando te ayuden a dar una respuesta exacta.",
    "host": "127.0.0.1", "port": 2024,
}
AYUDA = """LangGraph Chat en modo texto

- Conversaciones (izquierda): Intro abre una; «Nueva» empieza otra; «Borrar» la quita.
- Escribe abajo y pulsa Intro. Las llamadas a herramientas (calculadora, fecha y hora) salen en gris.
- Configuración: proveedor (ollama, openai = cualquier API compatible, demo), modelo, URL, clave,
  temperatura e instrucciones. «Usar FreeLLMAPI de la suite» lo deja todo listo con la IA gratis de
  9000 tokens. Al guardar se reinicia el servidor si lo arrancó esta TUI (si lo arrancó la app de
  escritorio del panel, reiníciala allí).
- La misma app con su interfaz gráfica está en el panel de la red local (HUD), «LangGraph Chat».
Ctrl+Q sale."""


def dir_config() -> Path:
    return Path(os.environ.get("LGCHAT_CONFIG_DIR") or Path.home() / ".config" / "LangGraphChat")


def leer_config() -> dict:
    cfg = dict(DEFAULTS)
    p = dir_config() / "config.json"
    try:
        if p.exists():
            cfg.update(json.loads(p.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        pass
    if os.environ.get("LGCHAT_PORT"):
        cfg["port"] = int(os.environ["LGCHAT_PORT"])
    return cfg


def guardar_config(cfg: dict) -> None:
    p = dir_config() / "config.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")


def texto_de(contenido) -> str:
    if isinstance(contenido, str):
        return contenido
    if isinstance(contenido, list):
        return "".join(c.get("text", "") if isinstance(c, dict) else str(c) for c in contenido)
    return str(contenido or "")


class LangGraph(AppSuite):
    TITLE = "LangGraph Chat"
    SUB_TITLE = "agente LangGraph"
    AYUDA = AYUDA

    def __init__(self):
        super().__init__()
        self.cfg = leer_config()
        self.srv = Servicio("langgraph-servidor", int(self.cfg["port"]),
                            [os.environ.get("LGCHAT_SERVER", "/usr/local/bin/lgchat-server")],
                            entorno={"LGCHAT_PORT": str(self.cfg["port"]), "PYTHONIOENCODING": "utf-8"})
        self.hilo: str | None = None
        self.hilos: list[dict] = []

    @property
    def base(self) -> str:
        return f"http://127.0.0.1:{self.cfg['port']}"

    def cliente(self, **kw) -> httpx.AsyncClient:
        return httpx.AsyncClient(base_url=self.base, timeout=kw.pop("timeout", 60), **kw)

    def compose(self) -> ComposeResult:
        yield Header()
        with TabbedContent(id="tabs"):
            with TabPane("Chat", id="t-chat"):
                with Horizontal():
                    with Vertical(id="lado"):
                        with Horizontal(classes="barra"):
                            yield Button("Nueva", id="nueva", variant="primary")
                            yield Button("Borrar", id="borrar", variant="error")
                        yield ListView(id="hilos")
                    with Vertical():
                        yield Chat(id="chat")
                        yield Input(placeholder="Escribe y pulsa Intro…", id="entrada")
            with TabPane("Configuración", id="t-config"):
                yield Static("", id="c-info", markup=False)
                yield Label("Proveedor")
                yield Select([("ollama (local)", "ollama"), ("openai (cualquier API compatible)", "openai"),
                              ("demo (sin modelo)", "demo")], id="c-provider", allow_blank=False, value="ollama")
                yield Label("Modelo")
                yield Input(id="c-model")
                yield Label("URL base (vacía = la del proveedor)")
                yield Input(id="c-base_url")
                yield Label("Clave de la API")
                yield Input(id="c-api_key", password=True)
                yield Label("Temperatura")
                yield Input(id="c-temperature")
                yield Label("Instrucciones del sistema")
                yield TextArea(id="c-system_prompt")
                with Horizontal(classes="barra"):
                    yield Button("Guardar", id="c-guardar", variant="primary")
                    yield Button("Usar FreeLLMAPI de la suite", id="c-free")
                    yield Button("Reiniciar servidor", id="c-reiniciar")
            with TabPane("Servidor", id="t-servidor"):
                with Horizontal(classes="barra"):
                    yield Button("Estado", id="s-estado", variant="primary")
                    yield Button("Registro", id="s-registro")
                    yield Button("Asistentes", id="s-asistentes")
                yield TextArea("", read_only=True, id="s-texto")
            with TabPane("API", id="t-api"):
                yield ConsolaApi(self.cliente, rutas=["GET /ok", "GET /info", "POST /assistants/search",
                                                      "POST /threads/search", "POST /threads", "GET /threads/{id}/state",
                                                      "GET /threads/{id}/history", "POST /runs/search"])
        yield Static("", id="estado", markup=False)
        yield Footer()

    CSS = AppSuite.CSS + """
    #lado { width: 36; border-right: solid $panel; }
    #t-config { overflow-y: auto; }
    #c-system_prompt { height: 6; }
    #t-config Input, #t-config Select { width: 90; }
    """

    def on_mount(self) -> None:
        tema(self)
        self.pintar_config()
        self.conectar()

    # ------------------------------------------------------------------ servidor
    @work(exclusive=True, group="conectar")
    async def conectar(self) -> None:
        try:
            if not escucha(int(self.cfg["port"])):
                self.estado("Arrancando el servidor del agente…")
                self.srv.puerto = int(self.cfg["port"])
                self.srv.entorno["LGCHAT_PORT"] = str(self.cfg["port"])
                await self.srv.arrancar(aviso=self.estado)
            self.estado(f"Conectado a {self.base} · {self.cfg['provider']} / {self.cfg['model']}")
            await self.cargar_hilos()
            if not self.hilos:
                await self.nueva()
            else:
                await self.abrir(self.hilos[0]["thread_id"])
        except Exception as e:  # noqa: BLE001
            self.error(e)
            self.estado(f"Sin servidor: {e}")

    async def cargar_hilos(self) -> None:
        async with self.cliente() as c:
            r = await c.post("/threads/search", json={"limit": 100, "sort_by": "updated_at", "sort_order": "desc"})
        self.hilos = r.json() if r.status_code == 200 else []
        lv = self.query_one("#hilos", ListView)
        await lv.clear()
        for h in self.hilos:
            msgs = ((h.get("values") or {}).get("messages") or [])
            titulo = next((texto_de(m.get("content")) for m in msgs if m.get("type") == "human"), "") or "(vacía)"
            fecha = (h.get("updated_at") or "")[:16].replace("T", " ")
            item = ListItem(Label(f"{escape(titulo[:30])}\n[dim]{fecha}[/dim]"))
            item.hilo = h["thread_id"]
            await lv.append(item)

    async def nueva(self) -> None:
        async with self.cliente() as c:
            r = await c.post("/threads", json={})
        self.hilo = r.json()["thread_id"]
        self.query_one("#chat", Chat).limpiar()
        self.query_one("#chat", Chat).nuevo("sistema", "Conversación nueva.")
        await self.cargar_hilos()

    async def abrir(self, hilo: str) -> None:
        self.hilo = hilo
        chat = self.query_one("#chat", Chat)
        chat.limpiar()
        async with self.cliente() as c:
            r = await c.get(f"/threads/{hilo}/state")
        msgs = ((r.json().get("values") or {}).get("messages") or []) if r.status_code == 200 else []
        for m in msgs:
            self.pintar_mensaje(chat, m)

    def pintar_mensaje(self, chat: Chat, m: dict) -> None:
        t = m.get("type")
        if t == "human":
            chat.nuevo("usuario", texto_de(m.get("content")))
        elif t in ("ai", "AIMessageChunk"):
            txt = texto_de(m.get("content"))
            if txt:
                chat.nuevo("ia", txt)
            for tc in m.get("tool_calls") or []:
                chat.nuevo("herramienta", f"🔧 `{tc.get('name')}({json.dumps(tc.get('args'), ensure_ascii=False)})`")
        elif t == "tool":
            chat.nuevo("herramienta", f"↳ {m.get('name', '')}: {texto_de(m.get('content'))}")

    @on(ListView.Selected, "#hilos")
    def _abrir(self, ev: ListView.Selected) -> None:
        hilo = getattr(ev.item, "hilo", None)
        if hilo:
            self.run_worker(self.abrir(hilo), exclusive=True, group="hilo")

    @on(Button.Pressed, "#nueva")
    def _nueva(self) -> None:
        self.run_worker(self.nueva(), exclusive=True, group="hilo")

    @on(Button.Pressed, "#borrar")
    def _borrar(self) -> None:
        if not self.hilo:
            return

        async def hecho(si: bool | None) -> None:
            if si:
                async with self.cliente() as c:
                    await c.delete(f"/threads/{self.hilo}")
                self.hilo = None
                self.query_one("#chat", Chat).limpiar()
                await self.cargar_hilos()
        self.push_screen(Confirmar("¿Borrar esta conversación?"), hecho)

    # ------------------------------------------------------------------ chat
    @on(Input.Submitted, "#entrada")
    def _enviar(self, ev: Input.Submitted) -> None:
        texto = ev.value.strip()
        if texto:
            ev.input.value = ""
            self.charlar(texto)

    @work(exclusive=True, group="chat")
    async def charlar(self, texto: str) -> None:
        if not self.hilo:
            await self.nueva()
        chat = self.query_one("#chat", Chat)
        chat.nuevo("usuario", texto)
        burbujas: dict[str, object] = {}
        textos: dict[str, str] = {}
        cuerpo = {"assistant_id": "agent", "input": {"messages": [{"role": "user", "content": texto}]},
                  "stream_mode": ["messages-tuple"]}
        self.estado("Pensando…")
        try:
            async with self.cliente(timeout=600) as c:
                async with c.stream("POST", f"/threads/{self.hilo}/runs/stream", json=cuerpo) as r:
                    evento = ""
                    async for linea in r.aiter_lines():
                        if linea.startswith("event:"):
                            evento = linea[6:].strip()
                            continue
                        if not linea.startswith("data:") or evento not in ("messages", "error"):
                            continue
                        datos = json.loads(linea[5:])
                        if evento == "error":
                            chat.nuevo("sistema", f"**Error:** {datos}")
                            continue
                        m = datos[0] if isinstance(datos, list) else datos
                        t, mid = m.get("type"), m.get("id") or "x"
                        if t == "AIMessageChunk":
                            textos[mid] = textos.get(mid, "") + texto_de(m.get("content"))
                        elif t == "ai":
                            textos[mid] = texto_de(m.get("content"))
                        elif t == "tool":
                            chat.nuevo("herramienta", f"↳ {m.get('name', '')}: {texto_de(m.get('content'))}")
                            continue
                        else:
                            continue
                        if textos[mid]:
                            if mid not in burbujas:
                                burbujas[mid] = chat.nuevo("ia", "")
                            burbujas[mid].poner(textos[mid])
                        for tc in m.get("tool_calls") or []:
                            if tc.get("name"):
                                chat.nuevo("herramienta", f"🔧 `{tc.get('name')}({json.dumps(tc.get('args'), ensure_ascii=False)})`")
            self.estado(f"{self.cfg['provider']} / {self.cfg['model']}")
            await self.cargar_hilos()
        except Exception as e:  # noqa: BLE001
            chat.nuevo("sistema", f"**Error:** {e}")
            self.estado("")

    # ------------------------------------------------------------------ configuración
    def pintar_config(self) -> None:
        c = self.cfg
        self.query_one("#c-info", Static).update(f"Fichero: {dir_config() / 'config.json'}   Servidor: {self.base}")
        self.query_one("#c-provider", Select).value = c.get("provider", "ollama")
        for k in ("model", "base_url", "api_key", "temperature"):
            self.query_one(f"#c-{k}", Input).value = str(c.get(k, ""))
        self.query_one("#c-system_prompt", TextArea).text = c.get("system_prompt", "")

    def leer_formulario(self) -> dict:
        c = dict(self.cfg)
        c["provider"] = self.query_one("#c-provider", Select).value
        for k in ("model", "base_url", "api_key"):
            c[k] = self.query_one(f"#c-{k}", Input).value.strip()
        try:
            c["temperature"] = float(self.query_one("#c-temperature", Input).value.replace(",", "."))
        except ValueError:
            c["temperature"] = 0.3
        c["system_prompt"] = self.query_one("#c-system_prompt", TextArea).text
        return c

    @on(Button.Pressed, "#c-guardar")
    def _guardar(self) -> None:
        self.cfg = self.leer_formulario()
        guardar_config(self.cfg)
        self.notify("Configuración guardada.")
        self.reiniciar()

    @on(Button.Pressed, "#c-reiniciar")
    def _reiniciar(self) -> None:
        self.reiniciar()

    def reiniciar(self) -> None:
        if self.srv.proc:
            self.srv.parar()
            self.conectar()
            self.notify("Servidor reiniciado con la configuración nueva.")
        else:
            self.notify("El servidor lo arrancó la app de escritorio: reiníciala desde el panel para aplicar "
                        "los cambios.", severity="warning", timeout=10)

    @on(Button.Pressed, "#c-free")
    @work(group="op")
    async def _free(self) -> None:
        clave = ""
        try:
            async with httpx.AsyncClient(base_url="http://127.0.0.1:3001", timeout=10) as c:
                tok = (await c.post("/api/auth/desktop-session", json={})).json().get("token", "")
                clave = (await c.get("/api/settings/api-key", headers={"Authorization": f"Bearer {tok}"})).json().get("apiKey", "")
        except Exception:  # noqa: BLE001
            pass
        self.query_one("#c-provider", Select).value = "openai"
        self.query_one("#c-model", Input).value = "auto"
        self.query_one("#c-base_url", Input).value = "http://127.0.0.1:3001/v1"
        self.query_one("#c-api_key", Input).value = clave
        if clave:
            self.notify("Listo: pulsa Guardar.")
        else:
            self.notify("FreeLLMAPI no está en marcha: ábrelo (freellmapi-tui o el panel) y vuelve a pulsar, "
                        "o pon su clave unificada a mano.", severity="warning", timeout=10)

    # ------------------------------------------------------------------ servidor
    @on(Button.Pressed, "#s-estado")
    @on(Button.Pressed, "#s-asistentes")
    @work(group="op")
    async def _s_estado(self, ev: Button.Pressed) -> None:
        try:
            async with self.cliente() as c:
                if ev.button.id == "s-estado":
                    datos = {"ok": (await c.get("/ok")).json(), "info": (await c.get("/info")).json()}
                else:
                    datos = (await c.post("/assistants/search", json={})).json()
            self.query_one("#s-texto", TextArea).text = bonito(datos)
        except Exception as e:  # noqa: BLE001
            self.error(e)

    @on(Button.Pressed, "#s-registro")
    def _s_registro(self) -> None:
        for p in (self.srv.registro, Path.home() / ".local/share/com.josebamuro.langgraphchat/logs/servidor.log"):
            if p.exists():
                self.query_one("#s-texto", TextArea).text = p.read_text(errors="replace")[-20000:]
                return
        self.query_one("#s-texto", TextArea).text = "(no hay registro: el servidor lo arrancó el panel; mira «suite-hud registro langgraph»)"

    def on_unmount(self) -> None:
        self.srv.parar()


def main() -> None:
    LangGraph().run()


if __name__ == "__main__":
    main()
