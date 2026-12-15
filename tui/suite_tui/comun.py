"""Piezas comunes de las TUI de la suite (Textual).

- Servicio: arranca (por el panel de la red local, o como proceso propio) el servidor de una app y
  espera a que responda.
- Chat: conversacion con mensajes en Markdown que se pueden ir escribiendo por trozos.
- Tabla: DataTable con columnas elegidas de una lista de diccionarios.
- PantallaJSON / PantallaApi: ver y editar JSON, y una consola para llamar a cualquier ruta de la
  API de la app (asi ninguna funcion de la GUI queda fuera del modo texto).
"""
from __future__ import annotations

import asyncio
import json
import os
import shutil
import socket
import subprocess
from pathlib import Path
from typing import Any, Callable

import httpx
from textual import on, work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.markup import escape
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import (Button, DataTable, Input, Label, Markdown, Select, Static, TextArea)

HUD = "http://127.0.0.1:8090"


def escucha(puerto: int, host: str = "127.0.0.1") -> bool:
    try:
        with socket.create_connection((host, puerto), timeout=0.4):
            return True
    except OSError:
        return False


def bonito(datos: Any) -> str:
    try:
        return json.dumps(datos, ensure_ascii=False, indent=2)
    except (TypeError, ValueError):
        return str(datos)


class Servicio:
    """Servidor local de una app. Primero lo pide al panel de la red local (asi la GUI del HUD y la
    TUI comparten el mismo); si el panel no esta, lo arranca como proceso hijo."""

    def __init__(self, id_hud: str, puerto: int, orden: list[str], entorno: dict | None = None,
                 cwd: str | None = None):
        self.id_hud, self.puerto, self.orden = id_hud, puerto, orden
        self.entorno, self.cwd = entorno or {}, cwd
        self.proc: subprocess.Popen | None = None
        self.registro = Path.home() / ".cache" / "suite-tui" / f"{id_hud}.log"

    @property
    def activo(self) -> bool:
        return escucha(self.puerto)

    def _por_panel(self) -> bool:
        try:
            r = httpx.post(f"{HUD}/api/apps/{self.id_hud}/arrancar", timeout=5)
            return r.status_code == 200
        except httpx.HTTPError:
            return False

    async def arrancar(self, espera: float = 240, aviso: Callable[[str], None] | None = None) -> bool:
        if self.activo:
            return True
        if not await asyncio.to_thread(self._por_panel):
            if not shutil.which(self.orden[0]) and not Path(self.orden[0]).exists():
                raise RuntimeError(f"no encuentro {self.orden[0]}")
            self.registro.parent.mkdir(parents=True, exist_ok=True)
            log = open(self.registro, "ab")
            self.proc = subprocess.Popen(self.orden, stdout=log, stderr=log, stdin=subprocess.PIPE,
                                         env={**os.environ, **self.entorno}, cwd=self.cwd,
                                         start_new_session=True)
        pasos = int(espera * 2)
        for i in range(pasos):
            if self.activo:
                return True
            if self.proc and self.proc.poll() is not None:
                raise RuntimeError(f"el servidor terminó (código {self.proc.returncode}); registro: {self.registro}")
            if aviso and i % 10 == 0:
                aviso(f"Arrancando el servidor… ({i // 2} s)")
            await asyncio.sleep(0.5)
        raise RuntimeError("el servidor no responde")

    def parar(self) -> None:
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(5)
            except subprocess.TimeoutExpired:
                self.proc.kill()
        self.proc = None

    def parar_en_panel(self) -> None:
        try:
            httpx.post(f"{HUD}/api/apps/{self.id_hud}/parar", timeout=5)
        except httpx.HTTPError:
            pass


class Mensaje(Markdown):
    DEFAULT_CSS = """
    Mensaje { margin: 0 1 1 1; padding: 0 1; }
    Mensaje.usuario { background: $boost; border-left: thick $accent; }
    Mensaje.ia { border-left: thick $success; }
    Mensaje.sistema { color: $text-muted; border-left: thick $warning; }
    Mensaje.herramienta { color: $text-muted; border-left: thick $secondary; }
    """


class Chat(VerticalScroll):
    """Lista de mensajes; `nuevo()` devuelve el mensaje para ir anadiendole texto."""

    DEFAULT_CSS = "Chat { height: 1fr; }"

    def nuevo(self, quien: str, texto: str = "") -> "Burbuja":
        m = Mensaje(texto, classes=quien)
        self.mount(m)
        self.scroll_end(animate=False)
        return Burbuja(self, m, texto)

    def limpiar(self) -> None:
        self.remove_children()


class Burbuja:
    def __init__(self, chat: Chat, m: Mensaje, texto: str):
        self.chat, self.m, self.texto = chat, m, texto

    def poner(self, texto: str) -> None:
        self.texto = texto
        self.m.update(texto)
        self.chat.scroll_end(animate=False)

    def mas(self, trozo: str) -> None:
        self.poner(self.texto + trozo)


class Tabla(DataTable):
    """DataTable con filas de diccionarios; la clave de cada fila es su indice en `self.filas`."""

    def __init__(self, columnas: list[tuple[str, str]], **kw):
        super().__init__(cursor_type="row", zebra_stripes=True, **kw)
        self.columnas = columnas
        self.filas: list[dict] = []

    def on_mount(self) -> None:
        for _, titulo in self.columnas:
            self.add_column(titulo)

    def cambiar_columnas(self, columnas: list[tuple[str, str]]) -> None:
        self.clear(columns=True)
        self.columnas = columnas
        for _, titulo in columnas:
            self.add_column(titulo)

    def cargar(self, filas: list[dict]) -> None:
        self.filas = list(filas)
        self.clear()
        for i, f in enumerate(self.filas):
            self.add_row(*[self._celda(f, c) for c, _ in self.columnas], key=str(i))

    @staticmethod
    def _celda(f: dict, c: str) -> str:
        v: Any = f
        for parte in c.split("."):
            v = v.get(parte) if isinstance(v, dict) else None
        if isinstance(v, bool):
            return "sí" if v else "no"
        if v is None:
            return ""
        if isinstance(v, (dict, list)):
            v = json.dumps(v, ensure_ascii=False)
        s = str(v).replace("\n", " ")
        return s if len(s) <= 70 else s[:67] + "…"

    def actual(self) -> dict | None:
        if not self.filas or self.cursor_row is None or self.cursor_row >= len(self.filas):
            return None
        return self.filas[self.cursor_row]


class PantallaJSON(ModalScreen[Any]):
    """Muestra (y opcionalmente edita) un JSON o un texto. Devuelve el JSON editado o None."""

    BINDINGS = [Binding("escape", "cerrar", "Cerrar"), Binding("ctrl+s", "guardar", "Guardar")]
    DEFAULT_CSS = """
    PantallaJSON { align: center middle; }
    PantallaJSON > Vertical { width: 92%; height: 90%; border: thick $accent; background: $surface; padding: 0 1; }
    PantallaJSON TextArea { height: 1fr; }
    PantallaJSON Horizontal { height: auto; }
    """

    def __init__(self, titulo: str, datos: Any, editable: bool = False, es_texto: bool = False):
        super().__init__()
        self.titulo, self.datos, self.editable, self.es_texto = titulo, datos, editable, es_texto

    def compose(self) -> ComposeResult:
        texto = self.datos if self.es_texto else bonito(self.datos)
        with Vertical():
            yield Label(f"[b]{self.titulo}[/b]" + ("  (Ctrl+S guarda, Esc cierra)" if self.editable else "  (Esc cierra)"))
            ta = TextArea(str(texto), language=None if self.es_texto else "json", read_only=not self.editable)
            yield ta
            with Horizontal():
                if self.editable:
                    yield Button("Guardar", id="guardar", variant="primary")
                yield Button("Cerrar", id="cerrar")

    @on(Button.Pressed, "#guardar")
    def action_guardar(self) -> None:
        if not self.editable:
            return
        texto = self.query_one(TextArea).text
        if self.es_texto:
            self.dismiss(texto)
            return
        try:
            self.dismiss(json.loads(texto))
        except json.JSONDecodeError as e:
            self.notify(f"JSON no válido: {e}", severity="error")

    @on(Button.Pressed, "#cerrar")
    def action_cerrar(self) -> None:
        self.dismiss(None)


class Formulario(ModalScreen[dict | None]):
    """Formulario sencillo: campos (clave, etiqueta, valor inicial, secreto). Devuelve un dict."""

    BINDINGS = [Binding("escape", "cancelar", "Cancelar")]
    DEFAULT_CSS = """
    Formulario { align: center middle; }
    Formulario > VerticalScroll { width: 80; max-height: 90%; height: auto; border: thick $accent; background: $surface; padding: 1 2; }
    Formulario Input, Formulario Select { margin-bottom: 1; }
    Formulario Horizontal { height: auto; }
    """

    def __init__(self, titulo: str, campos: list[tuple], texto: str = ""):
        super().__init__()
        self.titulo, self.campos, self.texto = titulo, campos, texto

    def compose(self) -> ComposeResult:
        with VerticalScroll():
            yield Label(f"[b]{self.titulo}[/b]")
            if self.texto:
                yield Static(self.texto, markup=False)
            for c in self.campos:
                clave, etiqueta, valor = c[0], c[1], c[2] if len(c) > 2 else ""
                extra = c[3] if len(c) > 3 else None
                yield Label(etiqueta)
                if isinstance(extra, list):
                    opciones = [(str(o), o) if not isinstance(o, tuple) else o for o in extra]
                    yield Select(opciones, value=valor if valor in [o[1] for o in opciones] else Select.BLANK,
                                 id=f"c_{clave}", allow_blank=True)
                else:
                    yield Input(str(valor if valor is not None else ""), password=bool(extra), id=f"c_{clave}")
            with Horizontal():
                yield Button("Aceptar", id="aceptar", variant="primary")
                yield Button("Cancelar", id="cancelar")

    @on(Input.Submitted)
    @on(Button.Pressed, "#aceptar")
    def aceptar(self) -> None:
        r = {}
        for c in self.campos:
            w = self.query_one(f"#c_{c[0]}")
            v = w.value
            r[c[0]] = None if v is Select.BLANK else v
        self.dismiss(r)

    @on(Button.Pressed, "#cancelar")
    def action_cancelar(self) -> None:
        self.dismiss(None)


class Confirmar(ModalScreen[bool]):
    DEFAULT_CSS = """
    Confirmar { align: center middle; }
    Confirmar > Vertical { width: 70; height: auto; border: thick $warning; background: $surface; padding: 1 2; }
    Confirmar Horizontal { height: auto; margin-top: 1; }
    """

    def __init__(self, pregunta: str):
        super().__init__()
        self.pregunta = pregunta

    def compose(self) -> ComposeResult:
        with Vertical():
            yield Static(self.pregunta, markup=False)
            with Horizontal():
                yield Button("Sí", id="si", variant="error")
                yield Button("No", id="no")

    @on(Button.Pressed)
    def pulsado(self, ev: Button.Pressed) -> None:
        self.dismiss(ev.button.id == "si")


class ConsolaApi(Vertical):
    """Llamar a cualquier ruta de la API de la app: metodo, ruta y cuerpo JSON."""

    DEFAULT_CSS = """
    ConsolaApi > Horizontal { height: auto; }
    ConsolaApi #metodo { width: 16; }
    ConsolaApi #ruta { width: 1fr; }
    ConsolaApi #cuerpo { height: 8; }
    ConsolaApi #respuesta { height: 1fr; }
    """

    def __init__(self, cliente: Callable[[], httpx.AsyncClient], ayuda: str = "", rutas: list[str] | None = None, **kw):
        super().__init__(**kw)
        self.cliente, self.ayuda, self.rutas = cliente, ayuda, rutas or []

    def compose(self) -> ComposeResult:
        yield Static(self.ayuda or "Cualquier ruta de la API de la app (lo mismo que usa su GUI). Intro en la ruta = enviar.")
        with Horizontal():
            yield Select([(m, m) for m in ("GET", "POST", "PUT", "PATCH", "DELETE")], value="GET", id="metodo",
                         allow_blank=False)
            yield Input(placeholder="/api/…", id="ruta")
            yield Button("Enviar", id="enviar", variant="primary")
        if self.rutas:
            yield Select([(r, r) for r in self.rutas], prompt="Rutas conocidas…", id="conocidas")
        yield TextArea("", language="json", id="cuerpo")
        yield TextArea("", read_only=True, id="respuesta")

    @on(Select.Changed, "#conocidas")
    def elegida(self, ev: Select.Changed) -> None:
        if ev.value is Select.BLANK:
            return
        partes = str(ev.value).split(" ", 1)
        if len(partes) == 2:
            self.query_one("#metodo", Select).value = partes[0]
            self.query_one("#ruta", Input).value = partes[1]
        else:
            self.query_one("#ruta", Input).value = partes[0]

    @on(Input.Submitted, "#ruta")
    @on(Button.Pressed, "#enviar")
    def enviar(self) -> None:
        self._enviar()

    @work(exclusive=True)
    async def _enviar(self) -> None:
        metodo = self.query_one("#metodo", Select).value
        ruta = self.query_one("#ruta", Input).value.strip()
        cuerpo = self.query_one("#cuerpo", TextArea).text.strip()
        salida = self.query_one("#respuesta", TextArea)
        if not ruta:
            return
        try:
            kw: dict = {}
            if cuerpo and metodo != "GET":
                kw["json"] = json.loads(cuerpo)
            async with self.cliente() as c:
                r = await c.request(str(metodo), ruta, **kw)
            try:
                txt = bonito(r.json())
            except ValueError:
                txt = r.text
            salida.text = f"HTTP {r.status_code}\n{txt}"
        except Exception as e:  # noqa: BLE001
            salida.text = f"Error: {e}"


class AppSuite(App):
    """Base de las TUI: tema, atajos comunes y avisos."""

    CSS = """
    Screen { background: $background; }
    #estado { height: 1; padding: 0 1; background: $panel; color: $text-muted; }
    .barra { height: auto; }
    .barra Button { margin-right: 1; min-width: 8; height: 1; border: none; }
    .barra Input, .barra Select { width: 40; }
    .ayuda { color: $text-muted; padding: 0 1; }
    TabbedContent { height: 1fr; }
    TabbedContent ContentSwitcher { height: 1fr; }
    TabPane { padding: 0 1; height: 1fr; }
    Tabla { height: 1fr; }
    TextArea { height: 1fr; }
    """
    BINDINGS = [Binding("ctrl+q", "quit", "Salir", priority=True), Binding("f1", "ayuda", "Ayuda")]
    AYUDA = ""

    def estado(self, texto: str) -> None:
        try:
            self.query_one("#estado", Static).update(texto)
        except Exception:  # noqa: BLE001
            pass

    def notify(self, message: str, **kw: Any) -> None:  # type: ignore[override]
        # los avisos llevan textos de las apps (errores, rutas): nunca se leen como marcado
        super().notify(escape(str(message)), **kw)

    def error(self, e: Any) -> None:
        self.notify(str(e), severity="error", timeout=8)

    def action_ayuda(self) -> None:
        self.push_screen(PantallaJSON("Ayuda", self.AYUDA or self.TITLE, es_texto=True))


def tema(app: App) -> None:
    try:
        app.theme = "tokyo-night"
    except Exception:  # noqa: BLE001
        pass
