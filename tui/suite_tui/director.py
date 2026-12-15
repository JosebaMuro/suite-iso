"""Director de rol en modo texto (director-tui).

Cliente de `director-api`, un servidor local que lleva dentro la misma logica de la app grafica
(Rol-master) sin Flutter y usa sus mismos datos: campañas, partida con el director en directo,
tiradas, fichas, PNJ, tramas, relojes, recuerdos fijados, mapas, documentacion, registros,
secuelas, paquetes de historia y el motor de IA (FreeLLMAPI o modelo local con llama.cpp).
La voz, la musica, las imagenes y el PDF ilustrado siguen en la app grafica (panel de la red local).
"""
from __future__ import annotations

import json
import os

import httpx
from textual import on, work
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.markup import escape
from textual.widgets import (Button, Footer, Header, Input, Label, ListItem, ListView, Markdown, Select, Static,
                             TabbedContent, TabPane, TextArea)

from .comun import (AppSuite, Chat, Confirmar, ConsolaApi, Formulario, PantallaJSON, Servicio, Tabla, bonito,
                    escucha, tema)

PUERTO = int(os.environ.get("DIRECTOR_API_PORT", "8696"))
BASE = f"http://127.0.0.1:{PUERTO}"
ORDEN = os.environ.get("DIRECTOR_API", "/opt/suite/director-tui/bin/director_api").split()
FREELLMAPI = int(os.environ.get("FREELLMAPI_PORT", "3001"))

TEMAS = ["Fantasía medieval", "Terror gótico", "Ciencia ficción", "Cyberpunk", "Postapocalíptico", "Piratas",
         "Misterio victoriano", "Western", "Mitología", "Superhéroes"]
TONOS = ["Épico", "Oscuro", "Aventura ligera", "Intriga", "Humor", "Drama", "Terror psicológico"]
TIPOS_MAPA = ["mazmorra", "cripta", "cueva", "ruinas", "pueblo"]

RUTAS = ["GET /api/estado", "GET /api/ajustes", "PUT /api/ajustes", "GET /api/motor/modelos", "POST /api/motor/cargar",
         "GET /api/campanas", "GET /api/campanas/{id}", "GET /api/campanas/{id}/sesion",
         "GET /api/campanas/{id}/fichas", "GET /api/campanas/{id}/pnj", "GET /api/campanas/{id}/tramas",
         "GET /api/campanas/{id}/relojes", "GET /api/campanas/{id}/recuerdos", "GET /api/campanas/{id}/grafo",
         "GET /api/campanas/{id}/mensajes", "GET /api/campanas/{id}/secuela", "POST /api/campanas/{id}/exportar",
         "GET /api/jugadores", "POST /api/dados", "GET /api/mapas", "GET /api/mapas/{id}", "GET /api/documentos"]

AYUDA = """Director de rol en modo texto

Pestañas: Partida · Campañas · Campaña · Mapas · Documentación · Registros · Motor · API
- Partida: elige la campaña arriba, quién habla y escribe lo que hacéis. El director narra en directo.
  Si pide una tirada, aparece en «Tiradas pedidas»: «Tirar» la resuelve con la ficha y se la manda.
  «Pasar días», «Nota de mesa», «Fijar recuerdo» y «Terminar sesión» hacen lo mismo que en la app.
- Campañas: crear (la IA inventa la historia y escribe el libro), importar una biblia JSON o un paquete
  .rolpack, exportar, escribir el libro, secuela y borrar.
- Campaña: PNJ, fichas (PV, oro, estados), tramas, relojes del mundo, recuerdos fijados, grafo y biblia.
- Motor: FreeLLMAPI (el de la suite o el integrado de la app) o un modelo local .gguf con llama.cpp.
La voz, la música, las imágenes y el PDF ilustrado están en la app gráfica (panel de la red local, «Director de rol»).
Comparte datos con ella: lo que hagas aquí se ve allí y al revés.
Ctrl+Q sale."""


def sse(linea: str) -> dict | None:
    if not linea.startswith("data: "):
        return None
    try:
        return json.loads(linea[6:])
    except ValueError:
        return None


def parrafos(t: str) -> str:
    """Cada linea de la narracion es un parrafo (en Markdown un salto simple se junta con la linea anterior)."""
    return "\n\n".join(x for x in t.split("\n") if x.strip())


class Director(AppSuite):
    TITLE = "Director de rol"
    SUB_TITLE = "partidas de rol con IA"
    AYUDA = AYUDA
    CSS = AppSuite.CSS + """
    #p-campana { width: 1fr; }
    #p-quien { width: 30; }
    #p-lado { width: 30; }
    #p-lado Button { width: 100%; height: 1; border: none; margin-bottom: 0; }
    #p-tiradas { height: 8; }
    #p-ficha { height: 1fr; }
    #entrada { dock: bottom; }
    #r-respuesta { height: 1fr; }
    #mo-estado { height: auto; max-height: 12; }
    """

    def __init__(self):
        super().__init__()
        self.srv = Servicio("director-api", PUERTO, ORDEN)
        self.cid: int | None = None
        self.campanas: list[dict] = []
        self.detalle: dict = {}
        self.ocupado = False

    def cliente(self, **kw) -> httpx.AsyncClient:
        return httpx.AsyncClient(base_url=BASE, timeout=kw.pop("timeout", 60), **kw)

    async def api(self, metodo: str, ruta: str, **kw):
        async with self.cliente(timeout=kw.pop("timeout", 120)) as c:
            r = await c.request(metodo, ruta, **kw)
        try:
            datos = r.json()
        except ValueError:
            datos = r.text
        if r.status_code >= 400:
            raise RuntimeError(datos.get("error") if isinstance(datos, dict) else datos)
        return datos

    async def directo(self, ruta: str, cuerpo: dict, al_evento) -> None:
        """POST con respuesta en directo (text/event-stream)."""
        async with self.cliente(timeout=httpx.Timeout(30, read=None)) as c:
            async with c.stream("POST", ruta, json=cuerpo) as r:
                if r.status_code >= 400:
                    await r.aread()
                    try:
                        raise RuntimeError(r.json().get("error"))
                    except ValueError:
                        raise RuntimeError(r.text) from None
                async for linea in r.aiter_lines():
                    e = sse(linea)
                    if e is not None:
                        al_evento(e)

    # ------------------------------------------------------------------ interfaz
    def compose(self) -> ComposeResult:
        yield Header()
        with TabbedContent(id="tabs"):
            with TabPane("Partida", id="t-partida"):
                with Horizontal(classes="barra"):
                    yield Select([], prompt="Campaña…", id="p-campana")
                    yield Select([], prompt="Quién habla…", id="p-quien")
                with Horizontal():
                    with Vertical():
                        yield Chat(id="p-chat")
                        yield Input(placeholder="¿Qué hacéis? (Intro envía)", id="entrada")
                    with Vertical(id="p-lado"):
                        yield Button("Regenerar", id="p-regenerar")
                        yield Button("Dados…", id="p-dados")
                        yield Button("Pasar días…", id="p-dias")
                        yield Button("Nota de mesa…", id="p-nota")
                        yield Button("Fijar recuerdo…", id="p-fijar")
                        yield Button("Terminar sesión", id="p-terminar", variant="warning")
                        yield Label("[b]Tiradas pedidas[/b] (Intro = tirar)")
                        yield ListView(id="p-tiradas")
                        yield Label("[b]Fichas[/b]")
                        yield Static("", id="p-ficha", markup=False)
            with TabPane("Campañas", id="t-campanas"):
                with Horizontal(classes="barra"):
                    yield Button("Actualizar", id="c-actualizar", variant="primary")
                    yield Button("Jugar", id="c-jugar", variant="success")
                    yield Button("Nueva…", id="c-nueva")
                    yield Button("Importar biblia JSON…", id="c-biblia")
                    yield Button("Importar paquete…", id="c-paquete")
                    yield Button("Exportar paquete", id="c-exportar")
                    yield Button("Exportar texto", id="c-texto")
                with Horizontal(classes="barra"):
                    yield Button("Escribir el libro", id="c-libro")
                    yield Button("Secuela…", id="c-secuela")
                    yield Button("Renombrar…", id="c-renombrar")
                    yield Button("Borrar", id="c-borrar", variant="error")
                yield Tabla([("id", "id"), ("title", "campaña"), ("theme", "tema"), ("tone", "tono"),
                             ("acto", "acto"), ("location", "lugar"), ("messages", "mensajes"), ("fecha", "última vez")],
                            id="c-tabla")
            with TabPane("Campaña", id="t-campana"):
                with Horizontal(classes="barra"):
                    yield Button("PNJ", id="d-pnj", variant="primary")
                    yield Button("Fichas", id="d-fichas")
                    yield Button("Tramas", id="d-tramas")
                    yield Button("Relojes", id="d-relojes")
                    yield Button("Recuerdos", id="d-recuerdos")
                    yield Button("Sesiones", id="d-sesiones")
                    yield Button("Grafo", id="d-grafo")
                    yield Button("Biblia", id="d-biblia")
                with Horizontal(classes="barra"):
                    yield Button("Editar ficha…", id="d-editar-ficha")
                    yield Button("Nueva trama…", id="d-nueva-trama")
                    yield Button("Abrir/cerrar trama", id="d-cerrar-trama")
                    yield Button("Borrar elemento", id="d-borrar", variant="error")
                    yield Button("Editar biblia y memoria", id="d-editar")
                yield Static("", id="d-titulo", markup=False)
                yield Tabla([("id", "id")], id="d-tabla")
            with TabPane("Mapas", id="t-mapas"):
                with Horizontal(classes="barra"):
                    yield Button("Actualizar", id="m-actualizar", variant="primary")
                    yield Button("Ver", id="m-ver")
                    yield Button("Nuevo…", id="m-nuevo")
                    yield Button("Borrar", id="m-borrar", variant="error")
                yield Tabla([("id", "id"), ("title", "mapa"), ("kind", "tipo"), ("campaignId", "campaña"),
                             ("seed", "semilla"), ("imagePath", "imagen")], id="m-tabla")
            with TabPane("Documentación", id="t-docs"):
                with Horizontal(classes="barra"):
                    yield Button("Actualizar", id="o-actualizar", variant="primary")
                    yield Button("Aprender fichero o carpeta…", id="o-aprender")
                    yield Button("Preguntar…", id="o-preguntar")
                    yield Button("Borrar", id="o-borrar", variant="error")
                yield Tabla([("id", "id"), ("title", "documento"), ("kind", "tipo"), ("campaignId", "campaña"),
                             ("chunks", "trozos"), ("pendingEmbeddings", "pendientes"), ("path", "ruta")], id="o-tabla")
            with TabPane("Registros", id="t-registros"):
                with Horizontal(classes="barra"):
                    yield Input(placeholder="Pregunta sobre lo jugado en la campaña elegida (Intro)…", id="r-pregunta")
                yield Markdown("", id="r-respuesta")
            with TabPane("Motor", id="t-motor"):
                with Horizontal(classes="barra"):
                    yield Button("Estado", id="mo-actualizar", variant="primary")
                    yield Button("Usar FreeLLMAPI de la suite", id="mo-suite", variant="success")
                    yield Button("Usar el FreeLLMAPI integrado", id="mo-integrado")
                    yield Button("Modelo local…", id="mo-local")
                    yield Button("Ajustes (JSON)…", id="mo-ajustes")
                yield TextArea("", read_only=True, id="mo-estado")
            with TabPane("API", id="t-api"):
                yield ConsolaApi(self.cliente, rutas=RUTAS,
                                 ayuda="Cualquier ruta del servidor de Director de rol (director-api).")
        yield Static("", id="estado", markup=False)
        yield Footer()

    def on_mount(self) -> None:
        tema(self)
        self.conectar()

    @work(exclusive=True, group="conectar")
    async def conectar(self) -> None:
        try:
            self.estado("Arrancando el motor de Director de rol…")
            await self.srv.arrancar(aviso=self.estado)
            await self.pintar_estado()
            await self.cargar_campanas()
        except Exception as e:  # noqa: BLE001
            self.error(e)
            self.estado(f"Sin servidor: {e}")

    async def pintar_estado(self) -> dict:
        st = await self.api("GET", "/api/estado")
        self.estado(f"{st.get('motor')} · {'listo' if st.get('listo') else 'sin motor de IA: ve a la pestaña Motor'}"
                    f" · datos en {st.get('datos')}")
        try:
            self.query_one("#mo-estado", TextArea).text = bonito(st)
        except Exception:  # noqa: BLE001
            pass
        return st

    # ------------------------------------------------------------------ campañas
    async def cargar_campanas(self) -> None:
        self.campanas = await self.api("GET", "/api/campanas")
        filas = [{**c, "acto": f"{(c.get('currentAct') or 0) + 1}/{c.get('acts') or '?'}",
                  "fecha": str(c.get("updatedAt") or "")[:16].replace("T", " ")} for c in self.campanas]
        self.query_one("#c-tabla", Tabla).cargar(filas)
        sel = self.query_one("#p-campana", Select)
        sel.set_options([(f"{c['title']} ({c['theme']})", c["id"]) for c in self.campanas])
        if self.cid is not None and any(c["id"] == self.cid for c in self.campanas):
            sel.value = self.cid

    def elegida(self) -> dict | None:
        c = self.query_one("#c-tabla", Tabla).actual()
        if not c:
            self.notify("Elige una campaña en la tabla")
        return c

    @on(Button.Pressed, "#c-actualizar")
    def _c_actualizar(self) -> None:
        self.run_worker(self.cargar_campanas())

    @on(Button.Pressed, "#c-jugar")
    @on(Tabla.RowSelected, "#c-tabla")
    def _c_jugar(self) -> None:
        c = self.elegida()
        if c:
            self.query_one("#p-campana", Select).value = c["id"]
            self.query_one("#tabs", TabbedContent).active = "t-partida"

    def jugadores_de(self, texto: str) -> list[dict]:
        r = []
        for trozo in texto.split(","):
            if not trozo.strip():
                continue
            jugador, _, pj = trozo.partition(":")
            r.append({"player": jugador.strip(), "character": pj.strip()})
        return r

    @on(Button.Pressed, "#c-nueva")
    def _c_nueva(self) -> None:
        async def hecho(v) -> None:
            if not v:
                return
            jug = self.jugadores_de(v.get("jugadores") or "")
            if not jug:
                self.notify("Añade al menos un jugador (Nombre:Personaje)", severity="error")
                return
            cuerpo = {"tema": v.get("tema_libre") or v.get("tema") or TEMAS[0], "tono": v.get("tono") or TONOS[0],
                      "actos": int(v.get("actos") or 3), "ideas": v.get("ideas") or "", "titulo": v.get("titulo") or "",
                      "jugadores": jug, "libro": v.get("libro") != "no"}
            self.trabajo_largo("Creando la campaña", "/api/campanas", cuerpo)
        self.push_screen(Formulario("Campaña nueva (la IA inventa la historia)", [
            ("titulo", "Título (vacío = lo inventa la IA)", ""),
            ("tema", "Tema", TEMAS[0], TEMAS), ("tema_libre", "…u otro tema a tu gusto", ""),
            ("tono", "Tono", TONOS[0], TONOS), ("actos", "Actos", "3", ["1", "2", "3", "4", "5", "6"]),
            ("ideas", "Ideas, prohibiciones, inspiración (opcional)", ""),
            ("jugadores", "Jugadores: Nombre:Personaje, Nombre:Personaje…", "Jugador:Héroe"),
            ("libro", "Escribir el libro de la campaña", "sí", ["sí", "no"])]), hecho)

    @work(group="largo", exclusive=True)
    async def trabajo_largo(self, titulo: str, ruta: str, cuerpo: dict) -> None:
        self.ocupado = True
        res: dict = {}

        def ev(e: dict) -> None:
            if e.get("type") == "step":
                self.estado(f"{titulo}: {e.get('text')}")
            elif e.get("type") == "done":
                res["ok"] = e.get("result")
            elif e.get("type") == "error":
                res["error"] = e.get("message")
        try:
            await self.directo(ruta, cuerpo, ev)
            if "error" in res:
                raise RuntimeError(res["error"])
            self.notify(f"{titulo}: hecho")
            r = res.get("ok")
            if isinstance(r, dict) and r.get("id"):
                self.cid = r["id"]
            await self.cargar_campanas()
            await self.pintar_estado()
        except Exception as e:  # noqa: BLE001
            self.error(e)
            self.estado(f"{titulo}: {e}")
        finally:
            self.ocupado = False

    @on(Button.Pressed, "#c-biblia")
    def _c_biblia(self) -> None:
        async def hecho(v) -> None:
            if v and v.get("ruta"):
                try:
                    c = await self.api("POST", "/api/campanas/importar", json={
                        "ruta": os.path.expanduser(v["ruta"]), "tema": v.get("tema") or "", "tono": v.get("tono") or "",
                        "jugadores": self.jugadores_de(v.get("jugadores") or "")})
                    self.notify(f"Importada: {c.get('title')}")
                    await self.cargar_campanas()
                except Exception as e:  # noqa: BLE001
                    self.error(e)
        self.push_screen(Formulario("Importar una biblia de campaña (JSON)", [
            ("ruta", "Fichero .json", "~/"), ("tema", "Tema", ""), ("tono", "Tono", ""),
            ("jugadores", "Jugadores: Nombre:Personaje, …", "")]), hecho)

    @on(Button.Pressed, "#c-paquete")
    def _c_paquete(self) -> None:
        async def hecho(v) -> None:
            if v and v.get("ruta"):
                try:
                    r = await self.api("POST", "/api/paquetes/importar", json={"ruta": os.path.expanduser(v["ruta"])},
                                       timeout=900)
                    self.push_screen(PantallaJSON("Paquete importado", r))
                    await self.cargar_campanas()
                except Exception as e:  # noqa: BLE001
                    self.error(e)
        self.push_screen(Formulario("Importar un paquete de historia (.rolpack)", [("ruta", "Fichero", "~/")]), hecho)

    @on(Button.Pressed, "#c-exportar, #c-texto")
    @work(group="op")
    async def _c_exportar(self, ev: Button.Pressed) -> None:
        c = self.elegida()
        if not c:
            return
        try:
            cuerpo = {"formato": "texto"} if ev.button.id == "c-texto" else {}
            r = await self.api("POST", f"/api/campanas/{c['id']}/exportar", json=cuerpo, timeout=900)
            self.notify(f"Guardado en {r.get('ruta')}", timeout=12)
        except Exception as e:  # noqa: BLE001
            self.error(e)

    @on(Button.Pressed, "#c-libro")
    def _c_libro(self) -> None:
        c = self.elegida()
        if c:
            self.trabajo_largo("Libro de la campaña", f"/api/campanas/{c['id']}/libro", {})

    @on(Button.Pressed, "#c-secuela")
    @work(group="op")
    async def _c_secuela(self) -> None:
        c = self.elegida()
        if not c:
            return
        try:
            cand = await self.api("GET", f"/api/campanas/{c['id']}/secuela")
        except Exception as e:  # noqa: BLE001
            self.error(e)
            return
        vivos = [x["name"] for x in cand if not x.get("fallen")]
        texto = "Personajes y elementos de la primera parte:\n" + "\n".join(
            f"· {x['name']} ({x['kind']}){' — caído' if x.get('fallen') else ''}" for x in cand)

        async def hecho(v) -> None:
            if v is None:
                return
            mantener = [n.strip() for n in (v.get("mantener") or "").split(",") if n.strip()]
            self.trabajo_largo("Secuela", f"/api/campanas/{c['id']}/secuela", {
                "mantener": mantener, "actos": int(v.get("actos") or 3), "ideas": v.get("ideas") or "",
                "titulo": v.get("titulo") or ""})
        self.push_screen(Formulario(f"Secuela de «{c['title']}»", [
            ("mantener", "Quién sigue (separados por comas)", ", ".join(vivos)),
            ("actos", "Actos", "3", ["1", "2", "3", "4", "5", "6"]), ("ideas", "Ideas (opcional)", ""),
            ("titulo", "Título (opcional)", "")], texto=texto), hecho)

    @on(Button.Pressed, "#c-renombrar")
    def _c_renombrar(self) -> None:
        c = self.elegida()
        if not c:
            return
        async def hecho(v) -> None:
            if v and v.get("title"):
                try:
                    await self.api("PUT", f"/api/campanas/{c['id']}", json={"title": v["title"]})
                    await self.cargar_campanas()
                except Exception as e:  # noqa: BLE001
                    self.error(e)
        self.push_screen(Formulario("Renombrar la campaña", [("title", "Título", c["title"])]), hecho)

    @on(Button.Pressed, "#c-borrar")
    def _c_borrar(self) -> None:
        c = self.elegida()
        if not c:
            return
        async def hecho(si: bool) -> None:
            if si:
                try:
                    await self.api("DELETE", f"/api/campanas/{c['id']}")
                    if self.cid == c["id"]:
                        self.cid = None
                    await self.cargar_campanas()
                except Exception as e:  # noqa: BLE001
                    self.error(e)
        self.push_screen(Confirmar(f"¿Borrar la campaña «{c['title']}» con todo lo jugado? No se puede deshacer."),
                         hecho)

    # ------------------------------------------------------------------ partida
    @on(Select.Changed, "#p-campana")
    def _p_campana(self, ev: Select.Changed) -> None:
        if ev.value is Select.BLANK or ev.value is None:
            return
        self.cid = int(ev.value)
        self.run_worker(self.abrir_partida(), group="partida", exclusive=True)

    async def abrir_partida(self) -> None:
        chat = self.query_one("#p-chat", Chat)
        chat.limpiar()
        try:
            d = await self.api("GET", f"/api/campanas/{self.cid}/sesion")
        except Exception as e:  # noqa: BLE001
            self.error(e)
            return
        quien = self.query_one("#p-quien", Select)
        nombres = d.get("players") or ["Jugador"]
        quien.set_options([(n, n) for n in nombres + ["Grupo"]])
        quien.value = nombres[0]
        if d.get("previous"):
            chat.nuevo("sistema", "_Final de la sesión anterior:_")
            for m in d["previous"]:
                self.pintar_mensaje(m)
        chat.nuevo("sistema", f"Sesión {d['session']['number']} · {d.get('motor')}")
        for m in d.get("messages", []):
            self.pintar_mensaje(m)
        await self.cargar_fichas()

    def pintar_mensaje(self, m: dict) -> None:
        chat = self.query_one("#p-chat", Chat)
        rol = m.get("role")
        if rol == "player":
            chat.nuevo("usuario", f"**{m.get('speaker') or 'Jugador'}:** {m.get('content')}")
        elif rol == "gm":
            chat.nuevo("ia", parrafos(m.get("content") or ""))
        else:
            chat.nuevo("sistema", f"**{m.get('speaker') or 'Mesa'}:** {m.get('content')}")

    async def cargar_fichas(self) -> None:
        if self.cid is None:
            return
        try:
            fichas = await self.api("GET", f"/api/campanas/{self.cid}/fichas")
        except Exception:  # noqa: BLE001
            return
        lineas = []
        for f in fichas:
            lineas.append(f"{f.get('name')}  PV {f.get('hp')}/{f.get('maxHp')}  oro {f.get('gold')}")
            if f.get("conditions"):
                lineas.append("  estados: " + ", ".join(f["conditions"]))
            inv = f.get("inventory") or []
            if inv:
                lineas.append("  lleva: " + ", ".join(f"{i.get('name')}×{i.get('qty')}" for i in inv))
        self.query_one("#p-ficha", Static).update("\n".join(lineas) or "Sin fichas todavía.")

    @on(Input.Submitted, "#entrada")
    def _enviar(self, ev: Input.Submitted) -> None:
        texto = ev.value.strip()
        if not texto:
            return
        if self.cid is None:
            self.notify("Elige primero una campaña arriba")
            return
        ev.input.value = ""
        quien = self.query_one("#p-quien", Select).value
        quien = "Jugador" if quien is Select.BLANK else str(quien)
        self.turno(f"/api/campanas/{self.cid}/turno", {"quien": quien, "texto": texto}, f"**{quien}:** {texto}")

    @on(Button.Pressed, "#p-regenerar")
    def _regenerar(self) -> None:
        if self.cid is not None:
            self.turno(f"/api/campanas/{self.cid}/regenerar", {}, None)

    @work(group="turno", exclusive=True)
    async def turno(self, ruta: str, cuerpo: dict, propio: str | None) -> None:
        if self.ocupado:
            self.notify("Espera a que termine lo anterior")
            return
        self.ocupado = True
        chat = self.query_one("#p-chat", Chat)
        if propio:
            chat.nuevo("usuario", propio)
        pensando = None
        narr = chat.nuevo("ia", "…")
        self.estado("El director piensa…")
        fin: dict = {}

        def ev(e: dict) -> None:
            nonlocal pensando
            t = e.get("type")
            if t == "thinking":
                if pensando is None:
                    pensando = chat.nuevo("sistema", "")
                pensando.poner("_Pensando:_ " + (e.get("text") or "")[-1500:])
            elif t == "partial":
                narr.poner(parrafos(e.get("text") or ""))
            elif t == "done":
                fin.update(e)
            elif t == "error":
                fin["error"] = e.get("message")
        try:
            await self.directo(ruta, cuerpo, ev)
            if "error" in fin:
                raise RuntimeError(fin["error"])
            narr.poner(parrafos((fin.get("message") or {}).get("content") or "") or narr.texto)
            for n in fin.get("notes") or []:
                chat.nuevo("sistema", f"**Mesa:** {n}")
            lv = self.query_one("#p-tiradas", ListView)
            await lv.clear()
            for r in fin.get("rolls") or []:
                it = ListItem(Label(escape(r)))
                it.peticion = r
                await lv.append(it)
            if fin.get("music"):
                chat.nuevo("sistema", f"🎵 Música sugerida: {fin['music']} (suena en la app gráfica)")
            if fin.get("map"):
                chat.nuevo("sistema", f"🗺 Mapa listo: **{fin['map'].get('title')}** (pestaña Mapas)")
            await self.cargar_fichas()
            self.estado("Tu turno")
        except Exception as e:  # noqa: BLE001
            narr.poner(f"**Error del director:** {e}")
            self.error(e)
            self.estado(str(e))
        finally:
            self.ocupado = False

    @on(ListView.Selected, "#p-tiradas")
    @work(group="op")
    async def _tirar(self, ev: ListView.Selected) -> None:
        peticion = getattr(ev.item, "peticion", "")
        quien = self.query_one("#p-quien", Select).value
        try:
            r = await self.api("POST", f"/api/campanas/{self.cid}/tirada",
                               json={"peticion": peticion, "quien": "" if quien in (Select.BLANK, "Grupo") else quien})
            await ev.item.remove()
            self.turno(f"/api/campanas/{self.cid}/turno", {"quien": r.get("quien") or "Jugador", "texto": r["text"]},
                       f"**{r.get('quien')}:** {r['text']}")
        except Exception as e:  # noqa: BLE001
            self.error(e)

    @on(Button.Pressed, "#p-dados")
    def _dados(self) -> None:
        async def hecho(v) -> None:
            if v and v.get("expr"):
                try:
                    r = await self.api("POST", "/api/dados", json={"expr": v["expr"]})
                    en = self.query_one("#entrada", Input)
                    en.value = f"{en.value} (🎲 {r['text']})".strip()
                    en.focus()
                except Exception as e:  # noqa: BLE001
                    self.error(e)
        self.push_screen(Formulario("Tirar dados (el resultado se añade a lo que escribes)",
                                    [("expr", "Dados", "d20", ["d4", "d6", "d8", "d10", "d12", "d20", "d100", "2d6", "3d6"]),
                                     ]), hecho)

    def accion_simple(self, titulo: str, campo: str, ruta: str, clave: str, por_defecto: str = "") -> None:
        if self.cid is None:
            self.notify("Elige primero una campaña")
            return
        async def hecho(v) -> None:
            if v and v.get(clave):
                try:
                    valor = int(v[clave]) if clave == "dias" else v[clave]
                    r = await self.api("POST", f"/api/campanas/{self.cid}/{ruta}", json={clave: valor})
                    chat = self.query_one("#p-chat", Chat)
                    if ruta == "dias":
                        for n in r.get("notes", []):
                            chat.nuevo("sistema", f"**Mesa:** {n}")
                    elif ruta == "nota":
                        chat.nuevo("sistema", f"**Mesa:** {v[clave]}")
                    else:
                        self.notify("Recuerdo fijado: el director lo tendrá siempre presente")
                except Exception as e:  # noqa: BLE001
                    self.error(e)
        self.push_screen(Formulario(titulo, [(clave, campo, por_defecto)]), hecho)

    @on(Button.Pressed, "#p-dias")
    def _dias(self) -> None:
        self.accion_simple("Pasar el tiempo (el mundo avanza)", "Días", "dias", "dias", "1")

    @on(Button.Pressed, "#p-nota")
    def _nota(self) -> None:
        self.accion_simple("Nota de la mesa (el director la tendrá en cuenta)", "Nota", "nota", "texto")

    @on(Button.Pressed, "#p-fijar")
    def _fijar(self) -> None:
        self.accion_simple("Fijar en la memoria del director", "Lo esencial que no debe olvidar", "fijar", "texto")

    @on(Button.Pressed, "#p-terminar")
    def _terminar(self) -> None:
        if self.cid is None:
            return
        async def hecho(si: bool) -> None:
            if not si:
                return
            self.estado("El director escribe el resumen de la sesión…")
            try:
                r = await self.api("POST", f"/api/campanas/{self.cid}/terminar", timeout=900)
                self.push_screen(PantallaJSON(f"Sesión {r.get('session')} guardada",
                                              r.get("summary") or "Sin resumen.", es_texto=True))
                await self.abrir_partida()
                await self.cargar_campanas()
            except Exception as e:  # noqa: BLE001
                self.error(e)
        self.push_screen(Confirmar("¿Terminar la sesión? El director escribirá un resumen para continuar la próxima vez."),
                         hecho)

    # ------------------------------------------------------------------ detalle de la campaña
    def tabla_detalle(self, titulo: str, columnas: list[tuple[str, str]], filas: list[dict], tipo: str) -> None:
        nueva = self.query_one("#d-tabla", Tabla)
        nueva.cambiar_columnas(columnas)
        nueva.cargar(filas)
        nueva.tipo = tipo
        self.titulo_detalle = titulo
        self.query_one("#d-titulo", Static).update(titulo)

    def campana_detalle(self) -> int | None:
        cid = self.cid
        c = self.query_one("#c-tabla", Tabla).actual()
        if cid is None and c:
            cid = c["id"]
        if cid is None:
            self.notify("Elige una campaña (en Partida o en Campañas)")
        return cid

    @on(Button.Pressed, "#d-pnj, #d-fichas, #d-tramas, #d-relojes, #d-recuerdos, #d-sesiones, #d-grafo")
    @work(group="detalle", exclusive=True)
    async def _detalle(self, ev: Button.Pressed) -> None:
        cid = self.campana_detalle()
        if cid is None:
            return
        try:
            d = await self.api("GET", f"/api/campanas/{cid}")
        except Exception as e:  # noqa: BLE001
            self.error(e)
            return
        self.detalle = d
        t = d.get("title")
        b = ev.button.id
        if b == "d-pnj":
            self.tabla_detalle(f"{t} · PNJ", [("id", "id"), ("name", "nombre"), ("description", "descripción"),
                                               ("goal", "objetivo"), ("attitude", "actitud")], d["npcs"], "pnj")
        elif b == "d-fichas":
            filas = [{**f, "pv": f"{f.get('hp')}/{f.get('maxHp')}", "estados": ", ".join(f.get("conditions") or []),
                      "objetos": ", ".join(i.get("name", "") for i in f.get("inventory") or [])} for f in d["characters"]]
            self.tabla_detalle(f"{t} · Fichas", [("id", "id"), ("name", "personaje"), ("player", "jugador"), ("pv", "PV"),
                                                  ("gold", "oro"), ("estados", "estados"), ("objetos", "objetos")],
                               filas, "fichas")
        elif b == "d-tramas":
            self.tabla_detalle(f"{t} · Tramas", [("id", "id"), ("kind", "tipo"), ("text", "trama"), ("open", "abierta"),
                                                  ("session", "sesión")], d["threads"], "tramas")
        elif b == "d-relojes":
            filas = [{**x, "avance": f"{x.get('filled')}/{x.get('segments')}"} for x in d["clocks"]]
            self.tabla_detalle(f"{t} · Relojes del mundo", [("id", "id"), ("name", "reloj"), ("owner", "de"),
                                                             ("avance", "avance"), ("consequence", "consecuencia"),
                                                             ("active", "activo")], filas, "relojes")
        elif b == "d-recuerdos":
            self.tabla_detalle(f"{t} · Recuerdos fijados", [("id", "id"), ("text", "recuerdo")], d["pins"], "recuerdos")
        elif b == "d-sesiones":
            self.tabla_detalle(f"{t} · Sesiones", [("number", "sesión"), ("startedAt", "empezó"), ("endedAt", "terminó"),
                                                    ("summary", "resumen")], d["sessions"], "sesiones")
        elif b == "d-grafo":
            g = await self.api("GET", f"/api/campanas/{cid}/grafo")
            self.tabla_detalle(f"{t} · Grafo (relaciones)", [("id", "id"), ("source", "de"), ("relation", "relación"),
                                                              ("target", "a"), ("ended", "terminada")],
                               g.get("relations", []), "grafo")

    @on(Tabla.RowSelected, "#d-tabla")
    def _ver_fila(self) -> None:
        f = self.query_one("#d-tabla", Tabla).actual()
        if f:
            self.push_screen(PantallaJSON(getattr(self, "titulo_detalle", ""), f))

    @on(Button.Pressed, "#d-biblia")
    @work(group="detalle")
    async def _biblia(self) -> None:
        cid = self.campana_detalle()
        if cid is not None:
            d = await self.api("GET", f"/api/campanas/{cid}")
            self.push_screen(PantallaJSON(f"Biblia de «{d.get('title')}»", d.get("bible")))

    @on(Button.Pressed, "#d-editar")
    @work(group="detalle")
    async def _editar(self) -> None:
        cid = self.campana_detalle()
        if cid is None:
            return
        d = await self.api("GET", f"/api/campanas/{cid}")
        editable = {k: d.get(k) for k in ("title", "premise", "location", "memory", "bible")}

        async def guardar(v) -> None:
            if v is not None:
                try:
                    await self.api("PUT", f"/api/campanas/{cid}", json=v)
                    self.notify("Campaña guardada")
                except Exception as e:  # noqa: BLE001
                    self.error(e)
        self.push_screen(PantallaJSON("Título, premisa, lugar, memoria y biblia", editable, editable=True), guardar)

    @on(Button.Pressed, "#d-editar-ficha")
    def _editar_ficha(self) -> None:
        t = self.query_one("#d-tabla", Tabla)
        f = t.actual()
        if getattr(t, "tipo", "") != "fichas" or not f:
            self.notify("Abre «Fichas» y elige un personaje")
            return
        cid = self.campana_detalle()
        async def hecho(v) -> None:
            if v:
                try:
                    await self.api("PUT", f"/api/campanas/{cid}/fichas/{f['id']}", json={
                        "hp": v.get("hp"), "maxHp": v.get("maxHp"), "gold": v.get("gold"), "notes": v.get("notes") or "",
                        "conditions": [x.strip() for x in (v.get("conditions") or "").split(",") if x.strip()]})
                    self.notify("Ficha guardada")
                    await self.cargar_fichas()
                except Exception as e:  # noqa: BLE001
                    self.error(e)
        self.push_screen(Formulario(f"Ficha de {f.get('name')}", [
            ("hp", "PV", f.get("hp")), ("maxHp", "PV máximos", f.get("maxHp")), ("gold", "Oro", f.get("gold")),
            ("conditions", "Estados (separados por comas)", ", ".join(f.get("conditions") or [])),
            ("notes", "Notas", f.get("notes") or "")]), hecho)

    @on(Button.Pressed, "#d-nueva-trama")
    def _nueva_trama(self) -> None:
        cid = self.campana_detalle()
        if cid is None:
            return
        async def hecho(v) -> None:
            if v and v.get("text"):
                try:
                    await self.api("POST", f"/api/campanas/{cid}/tramas", json=v)
                    self.notify("Trama añadida")
                except Exception as e:  # noqa: BLE001
                    self.error(e)
        self.push_screen(Formulario("Trama nueva", [("kind", "Tipo", "pendiente", ["pendiente", "misterio", "promesa",
                                                                                  "amenaza", "objetivo"]),
                                                    ("text", "Trama", "")]), hecho)

    @on(Button.Pressed, "#d-cerrar-trama")
    @work(group="op")
    async def _cerrar_trama(self) -> None:
        t = self.query_one("#d-tabla", Tabla)
        f = t.actual()
        if getattr(t, "tipo", "") != "tramas" or not f:
            self.notify("Abre «Tramas» y elige una")
            return
        try:
            await self.api("PUT", f"/api/campanas/{self.campana_detalle()}/tramas/{f['id']}", json={"open": not f.get("open")})
            self.query_one("#d-tramas", Button).press()
        except Exception as e:  # noqa: BLE001
            self.error(e)

    @on(Button.Pressed, "#d-borrar")
    def _borrar_detalle(self) -> None:
        t = self.query_one("#d-tabla", Tabla)
        f = t.actual()
        rutas = {"pnj": "pnj", "tramas": "tramas", "recuerdos": "recuerdos"}
        tipo = getattr(t, "tipo", "")
        if not f or tipo not in rutas:
            self.notify("Se pueden borrar PNJ, tramas y recuerdos: abre su lista y elige uno")
            return
        cid = self.campana_detalle()
        async def hecho(si: bool) -> None:
            if si:
                try:
                    await self.api("DELETE", f"/api/campanas/{cid}/{rutas[tipo]}/{f['id']}")
                    self.query_one({"pnj": "#d-pnj", "tramas": "#d-tramas", "recuerdos": "#d-recuerdos"}[tipo], Button).press()
                except Exception as e:  # noqa: BLE001
                    self.error(e)
        self.push_screen(Confirmar(f"¿Borrar «{f.get('name') or f.get('text')}»?"), hecho)

    # ------------------------------------------------------------------ mapas
    @on(Button.Pressed, "#m-actualizar")
    @work(group="mapas", exclusive=True)
    async def cargar_mapas(self) -> None:
        try:
            self.query_one("#m-tabla", Tabla).cargar(await self.api("GET", "/api/mapas"))
        except Exception as e:  # noqa: BLE001
            self.error(e)

    @on(Button.Pressed, "#m-ver")
    @on(Tabla.RowSelected, "#m-tabla")
    @work(group="op")
    async def _m_ver(self) -> None:
        m = self.query_one("#m-tabla", Tabla).actual()
        if not m:
            return
        try:
            d = await self.api("GET", f"/api/mapas/{m['id']}")
            leyenda = "\n".join(f"{k.get('n')}. {k.get('title')}: {k.get('text')}" for k in (d.get("key") or [])
                                if isinstance(k, dict))
            self.push_screen(PantallaJSON(f"{d.get('title')} ({d.get('kind')}) · imagen: {d.get('imagePath')}",
                                          f"{d.get('ascii')}\n\n{leyenda}", es_texto=True))
        except Exception as e:  # noqa: BLE001
            self.error(e)

    @on(Button.Pressed, "#m-nuevo")
    def _m_nuevo(self) -> None:
        async def hecho(v) -> None:
            if v and v.get("titulo"):
                self.estado("Dibujando el mapa…")
                try:
                    r = await self.api("POST", "/api/mapas", timeout=600, json={
                        "tipo": v.get("tipo") or "mazmorra", "titulo": v["titulo"],
                        "campana": self.cid if v.get("campana") == "sí" else None,
                        "describir": v.get("describir") == "sí"})
                    self.notify(f"Mapa listo: {r.get('title')}")
                    self.cargar_mapas()
                except Exception as e:  # noqa: BLE001
                    self.error(e)
        self.push_screen(Formulario("Mapa nuevo", [
            ("titulo", "Título", "Cripta olvidada"), ("tipo", "Tipo", "mazmorra", TIPOS_MAPA),
            ("campana", "De la campaña elegida", "sí" if self.cid else "no", ["sí", "no"]),
            ("describir", "Que la IA describa las salas", "sí", ["sí", "no"])]), hecho)

    @on(Button.Pressed, "#m-borrar")
    def _m_borrar(self) -> None:
        m = self.query_one("#m-tabla", Tabla).actual()
        if not m:
            return
        async def hecho(si: bool) -> None:
            if si:
                try:
                    await self.api("DELETE", f"/api/mapas/{m['id']}")
                    self.cargar_mapas()
                except Exception as e:  # noqa: BLE001
                    self.error(e)
        self.push_screen(Confirmar(f"¿Borrar el mapa «{m.get('title')}»?"), hecho)

    # ------------------------------------------------------------------ documentacion
    @on(Button.Pressed, "#o-actualizar")
    @work(group="docs", exclusive=True)
    async def cargar_docs(self) -> None:
        try:
            d = await self.api("GET", "/api/documentos")
            self.query_one("#o-tabla", Tabla).cargar(d.get("documentos", []))
            for j in d.get("trabajos", []):
                self.notify(f"{j.get('name')}: {j.get('step')}")
        except Exception as e:  # noqa: BLE001
            self.error(e)

    @on(Button.Pressed, "#o-aprender")
    def _o_aprender(self) -> None:
        async def hecho(v) -> None:
            if v and v.get("ruta"):
                self.trabajo_largo("Documentación", "/api/documentos/aprender", {
                    "ruta": os.path.expanduser(v["ruta"]),
                    "campana": self.cid if v.get("campana") == "sí" else None})
                self.set_timer(3, self.cargar_docs)
        self.push_screen(Formulario("Aprender un reglamento, ambientación o apuntes (PDF, EPUB, DOCX, TXT, MD…)", [
            ("ruta", "Fichero o carpeta", "~/"),
            ("campana", "Solo para la campaña elegida", "no", ["sí", "no"])]), hecho)

    @on(Button.Pressed, "#o-preguntar")
    def _o_preguntar(self) -> None:
        async def hecho(v) -> None:
            if v and v.get("pregunta"):
                self.query_one("#tabs", TabbedContent).active = "t-registros"
                self.respuesta("/api/documentos/preguntar", {"pregunta": v["pregunta"], "campana": self.cid})
        self.push_screen(Formulario("Preguntar a la documentación", [("pregunta", "Pregunta", "")]), hecho)

    @on(Button.Pressed, "#o-borrar")
    def _o_borrar(self) -> None:
        d = self.query_one("#o-tabla", Tabla).actual()
        if not d:
            return
        async def hecho(si: bool) -> None:
            if si:
                try:
                    await self.api("DELETE", f"/api/documentos/{d['id']}")
                    self.cargar_docs()
                except Exception as e:  # noqa: BLE001
                    self.error(e)
        self.push_screen(Confirmar(f"¿Olvidar «{d.get('title')}»?"), hecho)

    # ------------------------------------------------------------------ registros
    @on(Input.Submitted, "#r-pregunta")
    def _r_preguntar(self, ev: Input.Submitted) -> None:
        if self.cid is None:
            self.notify("Elige primero una campaña (en Partida)")
            return
        if ev.value.strip():
            self.respuesta(f"/api/campanas/{self.cid}/registros", {"pregunta": ev.value.strip()})

    @work(group="respuesta", exclusive=True)
    async def respuesta(self, ruta: str, cuerpo: dict) -> None:
        md = self.query_one("#r-respuesta", Markdown)
        texto = ""
        await md.update("_Buscando…_")

        def ev(e: dict) -> None:
            nonlocal texto
            if e.get("type") == "chunk":
                texto += e.get("text") or ""
                md.update(texto)
            elif e.get("type") == "error":
                md.update(f"**Error:** {e.get('message')}")
        try:
            await self.directo(ruta, cuerpo, ev)
            await md.update(texto or "_Sin respuesta._")
        except Exception as e:  # noqa: BLE001
            await md.update(f"**Error:** {e}")

    # ------------------------------------------------------------------ motor
    @on(Button.Pressed, "#mo-actualizar")
    @work(group="motor")
    async def _mo_estado(self) -> None:
        try:
            await self.pintar_estado()
        except Exception as e:  # noqa: BLE001
            self.error(e)

    @on(Button.Pressed, "#mo-suite")
    @work(group="motor")
    async def _mo_suite(self) -> None:
        """Usa el FreeLLMAPI de la suite (el de 9000 tokens, en el puerto 3001) con su clave unificada."""
        try:
            if not escucha(FREELLMAPI):
                await Servicio("freellmapi", FREELLMAPI, ["/usr/local/bin/infinito", "serve"]).arrancar(aviso=self.estado)
            base = f"http://127.0.0.1:{FREELLMAPI}"
            async with httpx.AsyncClient(timeout=20) as c:
                tok = (await c.post(f"{base}/api/auth/desktop-session", json={})).json().get("token", "")
                clave = (await c.get(f"{base}/api/settings/api-key",
                                     headers={"Authorization": f"Bearer {tok}"})).json().get("apiKey", "")
            if not clave:
                raise RuntimeError("FreeLLMAPI no ha dado su clave unificada")
            await self.api("PUT", "/api/ajustes", json={"llmProvider": "freellmapi", "freeLlmEmbedded": False,
                                                        "freeLlmUrl": f"{base}/v1", "freeLlmKey": clave})
            self.notify("Director de rol usa ahora el FreeLLMAPI de la suite")
            await self.pintar_estado()
        except Exception as e:  # noqa: BLE001
            self.error(e)

    @on(Button.Pressed, "#mo-integrado")
    @work(group="motor")
    async def _mo_integrado(self) -> None:
        try:
            await self.api("PUT", "/api/ajustes", json={"llmProvider": "freellmapi", "freeLlmEmbedded": True})
            await self.api("POST", "/api/motor/iniciar", timeout=300)
            await self.pintar_estado()
        except Exception as e:  # noqa: BLE001
            self.error(e)

    @on(Button.Pressed, "#mo-local")
    @work(group="motor")
    async def _mo_local(self) -> None:
        try:
            d = await self.api("GET", "/api/motor/modelos")
        except Exception as e:  # noqa: BLE001
            self.error(e)
            return
        modelos = d.get("modelos", [])
        texto = (f"Modelos .gguf en {d.get('carpeta')}" if modelos else
                 f"No hay modelos .gguf en {d.get('carpeta')}. Cópialos allí (o descárgalos desde la app gráfica).")

        async def hecho(v) -> None:
            if v and v.get("modelo"):
                self.estado("Cargando el modelo local…")
                try:
                    await self.api("PUT", "/api/ajustes", json={"llmProvider": v.get("uso") or "local"})
                    await self.api("POST", "/api/motor/cargar", json={"modelo": v["modelo"]}, timeout=900)
                    await self.pintar_estado()
                except Exception as e:  # noqa: BLE001
                    self.error(e)
        self.push_screen(Formulario("Modelo local (llama.cpp)", [
            ("modelo", "Modelo", modelos[0] if modelos else "", [(os.path.basename(m), m) for m in modelos]),
            ("uso", "Narrar con", "local", [("solo el modelo local", "local"),
                                            ("FreeLLMAPI y el local de respaldo", "freellmapi")])], texto=texto), hecho)

    @on(Button.Pressed, "#mo-ajustes")
    @work(group="motor")
    async def _mo_ajustes(self) -> None:
        try:
            d = await self.api("GET", "/api/ajustes")
        except Exception as e:  # noqa: BLE001
            self.error(e)
            return

        async def guardar(v) -> None:
            if v is not None:
                try:
                    await self.api("PUT", "/api/ajustes", json=v)
                    self.notify("Ajustes guardados (los comparte la app gráfica)")
                    await self.pintar_estado()
                except Exception as e:  # noqa: BLE001
                    self.error(e)
        self.push_screen(PantallaJSON("Ajustes de Director de rol (temperatura, tokens, pensamiento…)", d,
                                      editable=True), guardar)

    @on(TabbedContent.TabActivated)
    def _pestana(self, ev: TabbedContent.TabActivated) -> None:
        pid = ev.pane.id if ev.pane else ""
        if pid == "t-mapas":
            self.cargar_mapas()
        elif pid == "t-docs":
            self.cargar_docs()


def main() -> None:
    Director().run()


if __name__ == "__main__":
    main()
