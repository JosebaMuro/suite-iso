"""FreeLLMAPI en modo texto (freellmapi-tui).

FreeLLMAPI es el router de IA gratis que trae 9000 tokens (Infinito): una API compatible con OpenAI en
http://127.0.0.1:3001/v1 que reparte las peticiones entre los niveles gratuitos de muchos proveedores.
Esta TUI hace lo mismo que su panel web: estado y clave unificada, claves de los proveedores (anadir,
activar, quitar, probar), modelos y su orden, ajustes, registros, analitica, chat de prueba y una
consola para cualquier ruta de su API.
"""
from __future__ import annotations

import json
import os

import httpx
from textual import on, work
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.widgets import Button, Footer, Header, Input, Select, Static, TabbedContent, TabPane, TextArea

from .comun import (AppSuite, Chat, Confirmar, ConsolaApi, Formulario, PantallaJSON, Servicio, Tabla,
                    bonito, tema)

PUERTO = int(os.environ.get("FREELLMAPI_PORT", "3001"))
BASE = f"http://127.0.0.1:{PUERTO}"

AJUSTES = ["unify", "fusion", "compression", "output-limit", "min-context-window", "guardrails", "headroom",
           "task-weight-share", "min-reliability-floor", "provider-moment-attribution", "models-ready-only",
           "enable-mcp", "anthropic-map", "gemini-map", "agent-compatibility", "proxy", "update-check",
           "system-date"]
RUTAS = ["GET /api/auth/status", "GET /api/keys", "GET /api/keys/providers", "GET /api/keys/keyless-available",
         "POST /api/keys/keyless-available/enable", "GET /api/models", "GET /api/fallback", "GET /api/profiles",
         "GET /api/client-profiles", "GET /api/logs", "GET /api/analytics", "GET /api/health",
         "GET /api/free-tier", "GET /api/embeddings", "GET /api/media", "GET /api/search", "GET /api/decisions",
         "GET /api/backups", "POST /api/backups", "GET /api/cache", "GET /api/compression", "GET /api/update",
         "GET /api/settings/version", "GET /api/settings/api-key", "POST /api/settings/api-key/regenerate",
         "GET /api/settings/url-tokens", "GET /api/conversations", "GET /v1/models"]
AYUDA = """FreeLLMAPI en modo texto

Pestañas: Estado · Claves · Modelos · Ajustes · Registros · Chat · API
- Claves: «Añadir» pide el proveedor y la clave gratuita (en Estado está el enlace de cada proveedor en su
  panel). Espacio/Intro sobre una clave: activar o desactivar. «Probar» comprueba los modelos.
- Modelos: Intro sobre un modelo lo prueba; «Editar» cambia su nombre, rango y límites.
- Ajustes: elige el ajuste, edítalo en JSON y guarda.
- API: cualquier ruta de la API del panel (lo mismo que hace la web).
La clave unificada (Estado) es la que usan las apps: base URL http://127.0.0.1:3001/v1.
El panel web completo está también en el panel de la red local (HUD), app «FreeLLMAPI».
Ctrl+Q sale; el servidor sigue en marcha si lo arrancó el panel."""


class FreeLLMAPI(AppSuite):
    TITLE = "FreeLLMAPI"
    SUB_TITLE = "API de IA gratis (de 9000 tokens)"
    AYUDA = AYUDA

    def __init__(self):
        super().__init__()
        self.srv = Servicio("freellmapi", PUERTO, ["/usr/local/bin/infinito", "serve"])
        self.token = ""
        self.clave = ""
        self.modelos: list[dict] = []

    def compose(self) -> ComposeResult:
        yield Header()
        with TabbedContent(id="tabs"):
            with TabPane("Estado", id="t-estado"):
                yield Static("Conectando…", id="resumen")
                with Horizontal(classes="barra"):
                    yield Button("Actualizar", id="actualizar")
                    yield Button("Copiar clave unificada", id="copiar")
                    yield Button("Regenerar clave", id="regenerar", variant="warning")
                    yield Button("Activar proveedores sin clave", id="sinclave")
                yield Tabla([("name", "Proveedor"), ("platform", "id"), ("kind", "tipo"), ("configured", "configurado"),
                             ("enabledKeyCount", "claves activas"), ("modelCount", "modelos"), ("keyless", "sin clave")],
                            id="proveedores")
            with TabPane("Claves", id="t-claves"):
                with Horizontal(classes="barra"):
                    yield Button("Añadir", id="k-anadir", variant="primary")
                    yield Button("Activar/desactivar", id="k-conmutar")
                    yield Button("Editar", id="k-editar")
                    yield Button("Ver clave", id="k-ver")
                    yield Button("Quitar", id="k-quitar", variant="error")
                    yield Button("Exportar", id="k-exportar")
                    yield Button("Importar", id="k-importar")
                yield Tabla([("id", "id"), ("platform", "proveedor"), ("label", "etiqueta"), ("enabled", "activa"),
                             ("maskedKey", "clave"), ("status", "estado"), ("modelCount", "modelos")], id="claves")
            with TabPane("Modelos", id="t-modelos"):
                with Horizontal(classes="barra"):
                    yield Input(placeholder="filtrar…", id="m-filtro")
                    yield Button("Probar", id="m-probar", variant="primary")
                    yield Button("Editar", id="m-editar")
                    yield Button("Orden y reserva", id="m-fallback")
                yield Tabla([("id", "id"), ("displayName", "modelo"), ("platform", "proveedor"),
                             ("intelligenceRank", "intelig."), ("speedRank", "velocidad"), ("sizeLabel", "tamaño"),
                             ("enabled", "activo"), ("fallbackEnabled", "en reserva"), ("rpmLimit", "rpm"),
                             ("rpdLimit", "rpd")], id="modelos")
            with TabPane("Ajustes", id="t-ajustes"):
                with Horizontal(classes="barra"):
                    yield Select([(a, a) for a in AJUSTES], prompt="Ajuste…", id="a-nombre")
                    yield Button("Guardar", id="a-guardar", variant="primary")
                yield TextArea("", language="json", id="a-valor")
            with TabPane("Registros", id="t-registros"):
                with Horizontal(classes="barra"):
                    yield Button("Peticiones", id="r-logs", variant="primary")
                    yield Button("Analítica", id="r-analitica")
                    yield Button("Salud", id="r-salud")
                    yield Button("Nivel gratuito", id="r-gratis")
                yield TextArea("", read_only=True, id="r-texto")
            with TabPane("Chat", id="t-chat"):
                with Horizontal(classes="barra"):
                    yield Select([("auto", "auto")], value="auto", id="c-modelo", allow_blank=False)
                    yield Button("Nuevo", id="c-nuevo")
                yield Chat(id="chat")
                yield Input(placeholder="Escribe y pulsa Intro…", id="c-entrada")
            with TabPane("API", id="t-api"):
                yield ConsolaApi(self.cliente, rutas=RUTAS)
        yield Static("", id="estado", markup=False)
        yield Footer()

    # ------------------------------------------------------------------ conexión
    def cliente(self, **kw) -> httpx.AsyncClient:
        h = {"Authorization": f"Bearer {self.token}"} if self.token else {}
        return httpx.AsyncClient(base_url=BASE, headers=h, timeout=kw.pop("timeout", 60), **kw)

    async def api(self, metodo: str, ruta: str, **kw):
        async with self.cliente() as c:
            r = await c.request(metodo, ruta, **kw)
        try:
            datos = r.json()
        except ValueError:
            datos = r.text
        if r.status_code >= 400:
            msg = datos.get("error", {}).get("message") if isinstance(datos, dict) and isinstance(datos.get("error"), dict) else datos
            raise RuntimeError(f"HTTP {r.status_code}: {msg}")
        return datos

    def on_mount(self) -> None:
        tema(self)
        self.conectar()

    @work(exclusive=True, group="conectar")
    async def conectar(self) -> None:
        try:
            self.estado("Arrancando FreeLLMAPI (la primera vez 9000 tokens lo descomprime; tarda un poco)…")
            await self.srv.arrancar(aviso=self.estado)
            async with httpx.AsyncClient(base_url=BASE, timeout=15) as c:
                st = (await c.get("/api/auth/status")).json()
                if st.get("needsSetup") or not self.token:
                    r = await c.post("/api/auth/desktop-session", json={})
                    if r.status_code == 200:
                        self.token = r.json().get("token", "")
            if not self.token:
                self.estado("Sin sesión del panel: el servidor no permite la sesión local (FREEAPI_DESKTOP).")
            await self.refrescar_todo()
        except Exception as e:  # noqa: BLE001
            self.error(e)
            self.estado(f"No se pudo conectar con FreeLLMAPI: {e}")

    async def refrescar_todo(self) -> None:
        await self.cargar_estado()
        await self.cargar_claves()
        await self.cargar_modelos()

    async def cargar_estado(self) -> None:
        clave = await self.api("GET", "/api/settings/api-key")
        self.clave = clave.get("apiKey", "")
        prov = await self.api("GET", "/api/keys/providers")
        try:
            ver = await self.api("GET", "/api/settings/version")
        except Exception:  # noqa: BLE001
            ver = {}
        s = prov.get("summary", {})
        self.query_one("#resumen", Static).update(
            f"[b]FreeLLMAPI[/b] {ver.get('version') or ''} en [b]{BASE}[/b]\n"
            f"Base URL para las apps: [b]{BASE}/v1[/b]   Clave unificada: [b]{self.clave}[/b]\n"
            f"Proveedores configurados: {s.get('configured', 0)} de {s.get('total', 0)}")
        self.query_one("#proveedores", Tabla).cargar(prov.get("providers", []))
        self.estado("Conectado.")

    async def cargar_claves(self) -> None:
        datos = await self.api("GET", "/api/keys")
        filas = datos if isinstance(datos, list) else datos.get("keys", [])
        self.query_one("#claves", Tabla).cargar(filas)

    async def cargar_modelos(self) -> None:
        datos = await self.api("GET", "/api/models")
        self.modelos = datos if isinstance(datos, list) else datos.get("models", [])
        self.filtrar_modelos()
        sel = self.query_one("#c-modelo", Select)
        ids = sorted({m.get("modelId") for m in self.modelos if m.get("modelId")})
        sel.set_options([("auto", "auto")] + [(i, i) for i in ids])

    def filtrar_modelos(self) -> None:
        f = self.query_one("#m-filtro", Input).value.lower().strip()
        filas = [m for m in self.modelos if not f or f in json.dumps(m, ensure_ascii=False).lower()]
        self.query_one("#modelos", Tabla).cargar(filas)

    @on(Input.Changed, "#m-filtro")
    def _filtro(self) -> None:
        self.filtrar_modelos()

    # ------------------------------------------------------------------ estado
    @on(Button.Pressed, "#actualizar")
    @work(group="op")
    async def _actualizar(self) -> None:
        try:
            await self.refrescar_todo()
        except Exception as e:  # noqa: BLE001
            self.error(e)

    @on(Button.Pressed, "#copiar")
    def _copiar(self) -> None:
        self.copy_to_clipboard(self.clave)
        self.notify(f"Clave unificada: {self.clave}")

    @on(Button.Pressed, "#regenerar")
    def _regenerar(self) -> None:
        async def hecho(si: bool | None) -> None:
            if si:
                try:
                    r = await self.api("POST", "/api/settings/api-key/regenerate")
                    self.notify(f"Clave nueva: {r.get('apiKey')}. Cámbiala en las apps que la usen.")
                    await self.cargar_estado()
                except Exception as e:  # noqa: BLE001
                    self.error(e)
        self.push_screen(Confirmar("¿Regenerar la clave unificada? Las apps que usen la actual dejarán de funcionar "
                                   "hasta que les pongas la nueva."), hecho)

    @on(Button.Pressed, "#sinclave")
    @work(group="op")
    async def _sinclave(self) -> None:
        try:
            r = await self.api("POST", "/api/keys/keyless-available/enable")
            self.notify(f"Activados: {r.get('enabled')}")
            await self.refrescar_todo()
        except Exception as e:  # noqa: BLE001
            self.error(e)

    # ------------------------------------------------------------------ claves
    @on(Button.Pressed, "#k-anadir")
    def _anadir(self) -> None:
        provs = [(f"{p['name']} ({p['platform']})", p["platform"]) for p in self.query_one("#proveedores", Tabla).filas]

        async def hecho(v: dict | None) -> None:
            if not v or not v.get("platform"):
                return
            cuerpo = {"platform": v["platform"], "key": v.get("key") or ""}
            if v.get("label"):
                cuerpo["label"] = v["label"]
            try:
                await self.api("POST", "/api/keys", json=cuerpo)
                self.notify("Clave añadida.")
                await self.refrescar_todo()
            except Exception as e:  # noqa: BLE001
                self.error(e)
        self.push_screen(Formulario("Añadir clave de proveedor", [
            ("platform", "Proveedor", None, provs), ("key", "Clave (vacía en los que no la necesitan)", "", True),
            ("label", "Etiqueta (opcional)", "")]), hecho)

    def _clave_sel(self) -> dict | None:
        k = self.query_one("#claves", Tabla).actual()
        if not k:
            self.notify("Elige una clave en la tabla.", severity="warning")
        return k

    @on(Button.Pressed, "#k-conmutar")
    @on(Tabla.RowSelected, "#claves")
    @work(group="op")
    async def _conmutar(self) -> None:
        k = self._clave_sel()
        if not k:
            return
        try:
            await self.api("PATCH", f"/api/keys/{k['id']}", json={"enabled": not bool(k.get("enabled"))})
            await self.cargar_claves()
        except Exception as e:  # noqa: BLE001
            self.error(e)

    @on(Button.Pressed, "#k-editar")
    def _editar_clave(self) -> None:
        k = self._clave_sel()
        if not k:
            return

        async def hecho(v: dict | None) -> None:
            if not v:
                return
            cuerpo = {}
            if v.get("label") != (k.get("label") or ""):
                cuerpo["label"] = v["label"]
            if v.get("key"):
                cuerpo["key"] = v["key"]
            if v.get("proxyUrl") != (k.get("proxyUrl") or ""):
                cuerpo["proxyUrl"] = v["proxyUrl"]
            if not cuerpo:
                return
            try:
                await self.api("PATCH", f"/api/keys/{k['id']}", json=cuerpo)
                await self.cargar_claves()
            except Exception as e:  # noqa: BLE001
                self.error(e)
        self.push_screen(Formulario(f"Clave {k['id']} ({k.get('platform')})", [
            ("label", "Etiqueta", k.get("label") or ""), ("key", "Clave nueva (vacía = no cambiar)", "", True),
            ("proxyUrl", "Proxy (opcional)", k.get("proxyUrl") or "")]), hecho)

    @on(Button.Pressed, "#k-ver")
    @work(group="op")
    async def _ver(self) -> None:
        k = self._clave_sel()
        if not k:
            return
        try:
            r = await self.api("POST", f"/api/keys/{k['id']}/reveal")
            self.push_screen(PantallaJSON(f"Clave {k['id']}", {**k, "key": r.get("key")}))
        except Exception as e:  # noqa: BLE001
            self.error(e)

    @on(Button.Pressed, "#k-quitar")
    def _quitar(self) -> None:
        k = self._clave_sel()
        if not k:
            return

        async def hecho(si: bool | None) -> None:
            if si:
                try:
                    await self.api("DELETE", f"/api/keys/{k['id']}")
                    await self.refrescar_todo()
                except Exception as e:  # noqa: BLE001
                    self.error(e)
        self.push_screen(Confirmar(f"¿Quitar la clave {k['id']} de {k.get('platform')}?"), hecho)

    @on(Button.Pressed, "#k-exportar")
    @work(group="op")
    async def _exportar(self) -> None:
        try:
            datos = await self.api("GET", "/api/keys/export")
            ruta = os.path.expanduser("~/freellmapi-claves.json")
            with open(ruta, "w", encoding="utf-8") as f:
                f.write(bonito(datos))
            os.chmod(ruta, 0o600)
            self.notify(f"Exportadas en {ruta}")
        except Exception as e:  # noqa: BLE001
            self.error(e)

    @on(Button.Pressed, "#k-importar")
    def _importar(self) -> None:
        async def hecho(v: dict | None) -> None:
            if not v or not v.get("ruta"):
                return
            try:
                with open(os.path.expanduser(v["ruta"]), encoding="utf-8") as f:
                    datos = json.load(f)
                r = await self.api("POST", "/api/keys/import", json=datos)
                self.push_screen(PantallaJSON("Importación", r))
                await self.refrescar_todo()
            except Exception as e:  # noqa: BLE001
                self.error(e)
        self.push_screen(Formulario("Importar claves", [("ruta", "Fichero JSON (exportado por FreeLLMAPI)",
                                                         "~/freellmapi-claves.json")]), hecho)

    # ------------------------------------------------------------------ modelos
    def _modelo_sel(self) -> dict | None:
        m = self.query_one("#modelos", Tabla).actual()
        if not m:
            self.notify("Elige un modelo en la tabla.", severity="warning")
        return m

    @on(Button.Pressed, "#m-probar")
    @on(Tabla.RowSelected, "#modelos")
    @work(group="op")
    async def _probar(self) -> None:
        m = self._modelo_sel()
        if not m:
            return
        self.estado(f"Probando {m.get('displayName')}…")
        try:
            r = await self.api("POST", f"/api/models/{m['id']}/test", timeout=120)
            self.push_screen(PantallaJSON(f"Prueba de {m.get('displayName')}", r))
        except Exception as e:  # noqa: BLE001
            self.error(e)
        self.estado("")

    @on(Button.Pressed, "#m-editar")
    def _editar_modelo(self) -> None:
        m = self._modelo_sel()
        if not m:
            return
        campos = {k: m.get(k) for k in ("displayName", "intelligenceRank", "speedRank", "sizeLabel", "rpmLimit",
                                         "rpdLimit", "tpmLimit")}

        async def hecho(v) -> None:
            if v is None:
                return
            try:
                await self.api("PATCH", f"/api/models/{m['id']}", json=v)
                await self.cargar_modelos()
            except Exception as e:  # noqa: BLE001
                self.error(e)
        self.push_screen(PantallaJSON(f"Editar {m.get('displayName')}", campos, editable=True), hecho)

    @on(Button.Pressed, "#m-fallback")
    @work(group="op")
    async def _fallback(self) -> None:
        try:
            datos = await self.api("GET", "/api/fallback")
        except Exception as e:  # noqa: BLE001
            self.error(e)
            return

        async def hecho(v) -> None:
            if v is None:
                return
            try:
                await self.api("PUT", "/api/fallback", json=v)
                self.notify("Orden guardado.")
                await self.cargar_modelos()
            except Exception as e:  # noqa: BLE001
                self.error(e)
        self.push_screen(PantallaJSON("Orden de los modelos y reserva (fallback)", datos, editable=True), hecho)

    # ------------------------------------------------------------------ ajustes
    @on(Select.Changed, "#a-nombre")
    @work(group="op")
    async def _ajuste(self, ev: Select.Changed) -> None:
        if ev.value is Select.BLANK:
            return
        try:
            self.query_one("#a-valor", TextArea).text = bonito(await self.api("GET", f"/api/settings/{ev.value}"))
        except Exception as e:  # noqa: BLE001
            self.error(e)

    @on(Button.Pressed, "#a-guardar")
    @work(group="op")
    async def _guardar_ajuste(self) -> None:
        nombre = self.query_one("#a-nombre", Select).value
        if nombre is Select.BLANK:
            return
        try:
            valor = json.loads(self.query_one("#a-valor", TextArea).text)
            r = await self.api("PUT", f"/api/settings/{nombre}", json=valor)
            self.query_one("#a-valor", TextArea).text = bonito(r)
            self.notify("Guardado.")
        except Exception as e:  # noqa: BLE001
            self.error(e)

    # ------------------------------------------------------------------ registros
    @on(Button.Pressed, "#r-logs")
    @on(Button.Pressed, "#r-analitica")
    @on(Button.Pressed, "#r-salud")
    @on(Button.Pressed, "#r-gratis")
    @work(group="op")
    async def _registros(self, ev: Button.Pressed) -> None:
        ruta = {"r-logs": "/api/logs", "r-analitica": "/api/analytics", "r-salud": "/api/health",
                "r-gratis": "/api/free-tier"}[ev.button.id]
        try:
            self.query_one("#r-texto", TextArea).text = bonito(await self.api("GET", ruta))
        except Exception as e:  # noqa: BLE001
            self.error(e)

    # ------------------------------------------------------------------ chat
    @on(Button.Pressed, "#c-nuevo")
    def _nuevo(self) -> None:
        self.historial = []
        self.query_one("#chat", Chat).limpiar()

    historial: list[dict] = []

    @on(Input.Submitted, "#c-entrada")
    def _enviar(self, ev: Input.Submitted) -> None:
        texto = ev.value.strip()
        if not texto:
            return
        ev.input.value = ""
        self.charlar(texto)

    @work(exclusive=True, group="chat")
    async def charlar(self, texto: str) -> None:
        chat = self.query_one("#chat", Chat)
        chat.nuevo("usuario", texto)
        self.historial.append({"role": "user", "content": texto})
        b = chat.nuevo("ia", "…")
        modelo = self.query_one("#c-modelo", Select).value
        cuerpo = {"model": modelo, "messages": self.historial, "stream": True}
        texto_ia = ""
        try:
            async with httpx.AsyncClient(base_url=BASE, timeout=300,
                                         headers={"Authorization": f"Bearer {self.clave}"}) as c:
                async with c.stream("POST", "/v1/chat/completions", json=cuerpo) as r:
                    if r.status_code >= 400:
                        raise RuntimeError(f"HTTP {r.status_code}: {(await r.aread()).decode()[:500]}")
                    async for linea in r.aiter_lines():
                        if not linea.startswith("data:"):
                            continue
                        dato = linea[5:].strip()
                        if dato == "[DONE]":
                            break
                        try:
                            d = json.loads(dato)
                            trozo = d["choices"][0].get("delta", {}).get("content") or ""
                        except (ValueError, KeyError, IndexError):
                            continue
                        texto_ia += trozo
                        b.poner(texto_ia)
            self.historial.append({"role": "assistant", "content": texto_ia})
        except Exception as e:  # noqa: BLE001
            b.poner(f"**Error:** {e}")


def main() -> None:
    FreeLLMAPI().run()


if __name__ == "__main__":
    main()
