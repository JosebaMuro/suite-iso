#!/usr/bin/env python3
"""«Preparar el equipo»: wifi, avatares, modelos de IA, claves, qué sale en el kiosko, pantalla y contraseña.

Se abre solo en el «Inicio normal» (escritorio) y desde «Configurar» en el kiosko. No guarda nada propio: cada
apartado cambia el ajuste de verdad (NetworkManager, Ollama, hud.conf del kiosko, el panel…).

  preparar.py [APARTADO]    inicio, red, avatares, modelos, claves, proyectos, pantalla o seguridad
"""
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import urllib.request
from pathlib import Path

import gi

gi.require_version("Gdk", "3.0")
gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, GLib, Gtk, Pango  # noqa: E402

sys.path.insert(0, "/opt/suite/kiosko")
import kiosko  # noqa: E402

OLLAMA = "http://127.0.0.1:11434"
EN_KIOSKO = bool(os.environ.get("SWAYSOCK"))
# nombre, GB que ocupa, GB de memoria con los que va bien, para qué
MODELOS = [
    ("qwen3:1.7b", 1.4, 4, "El más ligero. Chat básico y MEKARI en equipos modestos"),
    ("qwen3.5:4b", 3.4, 8, "Chat e imágenes. Es el de Científico"),
    ("qwen3:8b", 5.2, 12, "Chat con herramientas. Studio IA Local y MEKARI"),
    ("qwen3-vl:8b-instruct", 6.2, 12, "Imágenes y capturas en Studio IA Local"),
    ("qwen3-embedding:0.6b", 0.6, 4, "La memoria y los documentos de Studio IA Local"),
    ("qwen2.5:3b", 1.9, 6, "Facturas IA en un equipo modesto"),
    ("qwen2.5:7b", 4.7, 12, "Facturas IA con una gráfica de 8 GB"),
    ("qwen2.5vl:7b", 6.0, 12, "Facturas IA: leer fotos y escaneos"),
]
TECLADOS = {"": "El del sistema", "es": "Español", "latam": "Español (Latinoamérica)", "us": "Inglés (EE. UU.)", "gb": "Inglés (Reino Unido)",
            "fr": "Francés", "de": "Alemán", "it": "Italiano", "pt": "Portugués"}
CSS = b"""
.titulo { font-size: 1.6em; font-weight: 700; }
.grupo { font-weight: 700; margin-top: 10px; }
.tenue { opacity: .72; }
.aviso { background: alpha(@warning_color, .18); border-radius: 6px; padding: 10px 12px; }
list { border: 1px solid alpha(@theme_fg_color, .15); border-radius: 6px; }
list row { padding: 8px 12px; }
stacksidebar list { border: none; border-radius: 0; }
stacksidebar row { padding: 10px 8px; }
"""


# ------------------------------------------------------------------ utilidades
def corre(orden: list[str], entrada: str | None = None, espera: float = 60) -> tuple[bool, str]:
    try:
        r = subprocess.run(orden, input=entrada, capture_output=True, text=True, timeout=espera, env={**os.environ, "LC_ALL": "C.UTF-8"})
    except (OSError, subprocess.TimeoutExpired) as e:
        return False, str(e)
    return r.returncode == 0, (r.stdout if r.returncode == 0 else r.stderr or r.stdout).strip()


def como_root(orden: list[str], entrada: str | None = None) -> tuple[bool, str]:
    """En la sesión live sudo no pide contraseña; en el sistema instalado la pide la ventana de polkit."""
    sudo = subprocess.run(["sudo", "-n", "true"], capture_output=True).returncode == 0
    return corre([*(["sudo", "-n"] if sudo else ["pkexec"]), *orden], entrada, 180)


def en_hilo(trabajo, luego) -> None:
    def va():
        try:
            r = trabajo()
        except Exception as e:  # noqa: BLE001 - se enseña en la ventana
            r = e
        GLib.idle_add(lambda: luego(r) and False)
    threading.Thread(target=va, daemon=True).start()


def abre(id_: str) -> None:
    orden = ["suite-kiosko", "abrir", id_, "gui"] if EN_KIOSKO else ["suite-abrir", id_]
    subprocess.Popen(orden, start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def programa(*orden: str) -> None:
    subprocess.Popen(orden, start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def gb(n: float) -> str:
    return f"{n:.1f}".replace(".", ",") + " GB"


def ram() -> float:
    return os.sysconf("SC_PHYS_PAGES") * os.sysconf("SC_PAGE_SIZE") / 1e9


def libre() -> float:
    s = os.statvfs("/var/lib")
    return s.f_bavail * s.f_frsize / 1e9


def guardado() -> tuple[str, str]:
    """(si|no|disco, explicación): si lo que se configure seguirá ahí al volver a encender."""
    if not Path("/etc/suite/live").exists():
        return "disco", "El sistema está instalado en el disco: todo lo que cambies se queda."
    capa = Path("/dev/disk/by-label/writable")
    if "persistent" in Path("/proc/cmdline").read_text().split() and capa.exists():
        # si la raíz escribe en esa partición, el tamaño que dice tener es el de ella y no el de la memoria
        s = os.statvfs("/")
        try:
            tam = int(Path(f"/sys/class/block/{capa.resolve().name}/size").read_text()) * 512
        except (OSError, ValueError):
            tam = 0
        if tam and .85 < s.f_blocks * s.f_frsize / tam <= 1:
            return "si", f"Lo que cambies se guarda en el propio USB y seguirá ahí la próxima vez. Quedan {gb(libre())} libres."
    return "no", ("Esta vez los cambios NO se guardan: se pierden al apagar. Para que se guarden, graba la ISO con balenaEtcher, "
                  "Rufus en modo «imagen DD» o dd (no con Ventoy) en un USB con sitio de sobra, y no elijas la entrada «sin los cambios guardados».")


# ------------------------------------------------------------------ piezas de la ventana
def texto(t: str, clase: str = "") -> Gtk.Label:
    e = Gtk.Label(label=t, xalign=0, wrap=True, max_width_chars=78)
    e.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
    for c in clase.split():
        e.get_style_context().add_class(c)
    return e


def boton(t: str, hace, principal: bool = False) -> Gtk.Button:
    b = Gtk.Button(label=t, valign=Gtk.Align.CENTER)
    if principal:
        b.get_style_context().add_class("suggested-action")
    b.connect("clicked", lambda _b: hace())
    return b


def tira(*hijos: Gtk.Widget) -> Gtk.Box:
    c = Gtk.Box(spacing=8)
    for h in hijos:
        c.pack_start(h, False, False, 0)
    return c


def fila(nombre: str, desc: str = "", *derecha: Gtk.Widget) -> Gtk.ListBoxRow:
    r = Gtk.ListBoxRow(activatable=False)
    c, t = Gtk.Box(spacing=12), Gtk.Box(orientation=Gtk.Orientation.VERTICAL, valign=Gtk.Align.CENTER)
    t.pack_start(texto(nombre), False, False, 0)
    if desc:
        t.pack_start(texto(desc, "tenue"), False, False, 0)
    c.pack_start(t, True, True, 0)
    for d in derecha:
        d.set_valign(Gtk.Align.CENTER)
        c.pack_start(d, False, False, 0)
    r.add(c)
    return r


def combo(valores: dict[str, str], ahora: str, cambia) -> Gtk.ComboBoxText:
    c = Gtk.ComboBoxText()
    for k, v in valores.items():
        c.append(k or "-", v)
    c.set_active_id(ahora or "-" if ahora in valores else "-")
    c.connect("changed", lambda w: cambia("" if w.get_active_id() == "-" else w.get_active_id()))
    return c


def vacia(l: Gtk.Container) -> None:
    for h in l.get_children():
        l.remove(h)


class Pagina(Gtk.ScrolledWindow):
    titulo = ""

    def __init__(self, v: "Ventana"):
        super().__init__(hscrollbar_policy=Gtk.PolicyType.NEVER)
        self.v = v
        self.c = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin=24)
        self.add(self.c)
        self.pon(texto(self.titulo, "titulo"))
        self.monta()

    def pon(self, w: Gtk.Widget) -> Gtk.Widget:
        self.c.pack_start(w, False, False, 0)
        return w

    def lista(self) -> Gtk.ListBox:
        return self.pon(Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE))

    def monta(self) -> None: ...

    def entra(self) -> None:
        """Cada vez que se abre el apartado."""


# ------------------------------------------------------------------ apartados
class Inicio(Pagina):
    titulo = "Preparar el equipo"

    def monta(self):
        self.pon(texto("Deja listo lo que necesites y pasa al kiosko cuando quieras. Puedes volver aquí con «Inicio normal» al encender, "
                       "o con «Configurar» en el kiosko.", "tenue"))
        self.estado = self.pon(texto(""))
        self.pasos = self.lista()
        self.pon(boton("Volver al kiosko" if EN_KIOSKO else "Abrir el kiosko", self.v.al_kiosko, True)).set_halign(Gtk.Align.START)

    def entra(self):
        que, t = guardado()
        self.estado.set_text(t)
        ctx = self.estado.get_style_context()
        (ctx.add_class if que == "no" else ctx.remove_class)("aviso")
        en_hilo(self.mira, self.pinta)

    @staticmethod
    def mira() -> dict:
        ok, red = corre(["nmcli", "-t", "-f", "NAME,TYPE", "connection", "show", "--active"])
        redes = [x.rsplit(":", 1)[0] for x in red.splitlines() if x.rsplit(":", 1)[-1] in ("802-11-wireless", "802-3-ethernet")] if ok else []
        return {"red": redes, "modelos": modelos_puestos()}

    def pinta(self, d):
        vacia(self.pasos)
        if isinstance(d, Exception):
            d = {"red": [], "modelos": None}
        m = d["modelos"]
        for id_, nombre, desc in (
            ("red", "Red y wifi", "Conectado a " + ", ".join(d["red"]) if d["red"] else "Sin conexión"),
            ("avatares", "Avatares", "Crear, animar e importar avatares"),
            ("modelos", "Modelos de IA", "Ollama no está en marcha" if m is None else f"{len(m)} descargados" if m else "Ninguno descargado todavía"),
            ("claves", "Claves de IA", "Proveedores gratuitos y claves propias"),
            ("proyectos", "Proyectos del kiosko", "Cuáles salen y cuál se abre al encender"),
            ("pantalla", "Pantalla, teclado, sonido y hora", ""),
            ("seguridad", "Contraseña del panel", "Quién puede entrar desde la red local"),
        ):
            self.pasos.add(fila(nombre, desc, boton("Abrir", lambda i=id_: self.v.ve(i))))
        self.pasos.show_all()


class Red(Pagina):
    titulo = "Red y wifi"

    def monta(self):
        self.msg = self.pon(texto("", "tenue"))
        self.redes = self.lista()
        b = [boton("Buscar otra vez", self.entra)]
        if shutil.which("nm-connection-editor"):
            b.append(boton("Redes guardadas y opciones", lambda: programa("nm-connection-editor")))
        self.pon(tira(*b, boton("Red oculta…", lambda: self.pide("", True, True))))

    def entra(self):
        self.msg.set_text("Buscando redes…")
        en_hilo(self.busca, self.pinta)

    @staticmethod
    def busca():
        corre(["nmcli", "radio", "wifi", "on"])
        ok, s = corre(["nmcli", "-t", "-f", "IN-USE,SIGNAL,SECURITY,SSID", "device", "wifi", "list", "--rescan", "yes"])
        if not ok:
            raise RuntimeError(s)
        vistas = {}
        for li in s.splitlines():
            uso, sen, seg, ssid = (re.sub(r"\\(.)", r"\1", x) for x in re.split(r"(?<!\\):", li, maxsplit=3))
            if ssid and (ssid not in vistas or uso == "*"):
                vistas[ssid] = (uso == "*", int(sen or 0), seg)
        return sorted(((k, *v) for k, v in vistas.items()), key=lambda r: (not r[1], -r[2])), corre(["nmcli", "-t", "-f", "TYPE", "device"])[1]

    def pinta(self, r):
        vacia(self.redes)
        if isinstance(r, Exception):
            self.msg.set_text(f"No se han podido buscar redes: {r}")
            return
        redes, tipos = r
        if redes:
            self.msg.set_text("Elige tu red.")
        elif "wifi" in tipos.split():
            self.msg.set_text("No se ve ninguna red. Acércate al router o prueba otra vez.")
        else:
            self.msg.set_text("Este equipo no tiene wifi o su tarjeta no se reconoce. Por cable la conexión es automática. Guía: /opt/suite/docs/WIFI.md")
        for ssid, uso, sen, seg in redes:
            con = texto("Conectado", "tenue") if uso else boton("Conectar", lambda s=ssid, g=seg: self.pide(s, bool(g and g != "--")))
            self.redes.add(fila(ssid, f"Señal {sen} % · {'con contraseña' if seg and seg != '--' else 'abierta'}", con))
        self.redes.show_all()

    def pide(self, ssid: str, con_clave: bool, oculta: bool = False):
        # si ya está guardada, NetworkManager tiene su contraseña
        if not oculta and corre(["nmcli", "-t", "connection", "show", "id", ssid])[0]:
            return self.conecta(ssid, "", False, True)
        d = Gtk.Dialog(title=ssid or "Red oculta", transient_for=self.v, modal=True)
        d.add_buttons("Cancelar", Gtk.ResponseType.CANCEL, "Conectar", Gtk.ResponseType.OK)
        d.set_default_response(Gtk.ResponseType.OK)
        c = d.get_content_area()
        c.set_property("margin", 16)
        c.set_spacing(8)
        nombre, clave = Gtk.Entry(placeholder_text="Nombre de la red"), Gtk.Entry(visibility=False, width_chars=32, activates_default=True)
        if oculta:
            c.add(nombre)
        if con_clave:
            c.add(texto("Contraseña"))
            c.add(clave)
            ver = Gtk.CheckButton(label="Ver la contraseña")
            ver.connect("toggled", lambda b: clave.set_visibility(b.get_active()))
            c.add(ver)
        d.show_all()
        ok = not con_clave or d.run() == Gtk.ResponseType.OK
        ssid, k = ssid or nombre.get_text().strip(), clave.get_text()
        d.destroy()
        if ok and ssid:
            self.conecta(ssid, k, oculta)

    def conecta(self, ssid, clave, oculta, guardada=False):
        self.msg.set_text(f"Conectando a {ssid}…")
        orden = ["nmcli", "connection", "up", "id", ssid] if guardada else ["nmcli", "device", "wifi", "connect", ssid]
        if clave:
            orden += ["password", clave]
        if oculta:
            orden += ["hidden", "yes"]

        def va():
            ok, t = corre(orden)
            if not ok and "not authorized" in t.lower():
                ok, t = como_root(orden)
            if not ok and not guardada:
                corre(["nmcli", "connection", "delete", "id", ssid])   # no dejar guardada una contraseña mala
            return ok, t

        def luego(r):
            if isinstance(r, tuple) and r[0]:
                self.entra()
                return
            t = str(r if isinstance(r, Exception) else r[1])
            self.msg.set_text("La contraseña no es correcta." if "ecrets were required" in t else f"No se ha podido conectar a {ssid}: {t}")
        en_hilo(va, luego)


class Avatares(Pagina):
    titulo = "Avatares"

    def monta(self):
        li = self.lista()
        for id_, nombre, desc in (
            ("avatares", "Editor de avatares", "Crea y anima los avatares de 9000 tokens, o importa los tuyos"),
            ("infinito", "9000 tokens", "Elige qué avatar usa el chat"),
            ("artista", "Artista", "Genera las imágenes de tus avatares en el equipo (pestaña «Avatares»)"),
            ("director", "Director de rol", "Retratos y voces de los personajes"),
        ):
            if self.v.hay(id_):
                li.add(fila(nombre, desc, boton("Abrir", lambda i=id_: abre(i))))


def modelos_puestos() -> dict[str, float] | None:
    try:
        with urllib.request.urlopen(OLLAMA + "/api/tags", timeout=4) as r:
            return {m["name"]: m["size"] / 1e9 for m in json.load(r)["models"]}
    except (OSError, ValueError, KeyError):
        return None


class Modelos(Pagina):
    titulo = "Modelos de IA"

    def monta(self):
        self.bajando: dict[str, tuple[Gtk.ProgressBar, threading.Event]] = {}
        self.msg = self.pon(texto("", "tenue"))
        self.pon(texto("Para todos los proyectos que usan Ollama", "grupo"))
        self.li = self.lista()
        self.otro = Gtk.Entry(placeholder_text="Otro modelo, por ejemplo gemma3:4b", width_chars=34)
        self.otro.connect("activate", lambda _e: self.baja_otro())
        self.pon(tira(self.otro, boton("Descargar", self.baja_otro), boton("Ver el catálogo", lambda: self.v.web("https://ollama.com/library"))))
        self.pon(texto("Los que tienen sus propios modelos", "grupo"))
        otros = self.lista()
        for id_, nombre, desc in (
            ("artista", "Artista", "Modelos para generar imágenes"), ("herrero", "Efesto", "Su modelo de IA y el de visión"),
            ("director", "Director de rol", "Modelo local, voces y música"), ("jarvis", "Jarvis", "Modelo, voz e imágenes"),
            ("cerebro", "Cerebro local", "Modelo y memoria"), ("programador", "Programador", "Modelo para programar"),
            ("oficina", "Oficina", "Modelos y motores"), ("dialogo", "Diálogo", "Modelos de los dos agentes"),
        ):
            if self.v.hay(id_):
                otros.add(fila(nombre, desc, boton("Abrir", lambda i=id_: abre(i))))

    def entra(self):
        en_hilo(modelos_puestos, self.pinta)

    def pinta(self, puestos):
        if puestos is None or isinstance(puestos, Exception):
            self.msg.set_text("Ollama no contesta. Suele tardar unos segundos después de encender.")
            puestos = {}
        else:
            self.msg.set_text(f"Este equipo tiene {gb(ram())} de memoria y {gb(libre())} libres para guardar modelos.")
        vacia(self.li)
        conocidos = {m[0] for m in MODELOS}
        for n, tam, minimo, para in MODELOS + [(n, t, 0, "Descargado por ti") for n, t in puestos.items() if n not in conocidos]:
            desc = f"{para} · {gb(tam)}" + (f" · pide {minimo} GB de memoria" if ram() < minimo * .9 else "")
            if n in self.bajando:
                derecha = [self.bajando[n][0], boton("Cancelar", self.bajando[n][1].set)]
            elif n in puestos:
                derecha = [texto("Descargado", "tenue"), boton("Borrar", lambda m=n: self.borra(m))]
            else:
                derecha = [boton("Descargar", lambda m=n, t=tam: self.baja(m, t))]
            for w in derecha:
                if w.get_parent():
                    w.get_parent().remove(w)
            self.li.add(fila(n, desc, *derecha))
        self.li.show_all()

    def baja_otro(self):
        n = self.otro.get_text().strip()
        if re.fullmatch(r"[\w./-]+(:[\w.-]+)?", n):
            self.otro.set_text("")
            self.baja(n if ":" in n else n + ":latest", 0)

    def baja(self, n: str, tam: float):
        if n in self.bajando:
            return
        if tam and tam > libre() - .5:
            self.v.avisa("No hay sitio", f"{n} ocupa {gb(tam)} y quedan {gb(libre())} libres.")
            return
        if guardado()[0] == "no" and not self.v.pregunta("Se perderá al apagar", "Ahora mismo los cambios no se guardan (mira «Preparar el "
                                                         "equipo»): el modelo ocupará memoria y habrá que descargarlo otra vez. ¿Descargarlo igualmente?"):
            return
        barra, para = Gtk.ProgressBar(show_text=True, width_request=170), threading.Event()
        self.bajando[n] = (barra, para)

        def va():
            p = urllib.request.Request(OLLAMA + "/api/pull", json.dumps({"model": n}).encode(), {"Content-Type": "application/json"})
            partes: dict[str, tuple[int, int]] = {}
            with urllib.request.urlopen(p, timeout=300) as r:
                for li in r:
                    if para.is_set():
                        return "cancelado"
                    d = json.loads(li)
                    if d.get("error"):
                        raise RuntimeError(d["error"])
                    if d.get("total"):
                        partes[d["digest"]] = (d.get("completed", 0), d["total"])
                        hecho, todo = (sum(x) for x in zip(*partes.values()))
                        GLib.idle_add(lambda h=hecho, t=todo: (barra.set_fraction(h / t), barra.set_text(f"{gb(h / 1e9)} de {gb(t / 1e9)}")) and False)
            return ""

        def luego(r):
            self.bajando.pop(n, None)
            if isinstance(r, Exception):
                self.v.avisa(f"No se ha podido descargar {n}", f"{r}\n\nComprueba la conexión y el nombre del modelo.")
            self.entra()
        en_hilo(va, luego)
        self.entra()

    def borra(self, n: str):
        if self.v.pregunta(f"Borrar {n}", "Habrá que descargarlo otra vez para usarlo."):
            p = urllib.request.Request(OLLAMA + "/api/delete", json.dumps({"model": n}).encode(), {"Content-Type": "application/json"}, method="DELETE")
            en_hilo(lambda: urllib.request.urlopen(p, timeout=30).close(), lambda _r: self.entra())


class Claves(Pagina):
    titulo = "Claves de IA"

    def monta(self):
        self.pon(texto("Con FreeLLMAPI varios proyectos usan IA gratis de internet: pones una vez las claves de cada proveedor y ellos comparten la "
                       "suya, http://localhost:3001/v1. Las claves se guardan sin cifrar junto al resto de tus cambios: quien tenga el USB puede leerlas.", "tenue"))
        li = self.lista()
        for id_, nombre, desc in (
            ("freellmapi", "FreeLLMAPI", "Claves de los proveedores gratuitos y clave unificada"),
            ("infinito", "9000 tokens", "Chat con esos proveedores"),
            ("agente-bolsa", "Agente de bolsa", "Claves de Alpaca y de su IA"),
            ("johnny5", "Johnny 5", "Clave unificada de FreeLLMAPI, en «Ajustes»"),
            ("langgraph", "LangGraph Chat", "Servidor y modelo"),
        ):
            if self.v.hay(id_):
                li.add(fila(nombre, desc, boton("Abrir", lambda i=id_: abre(i))))


class Proyectos(Pagina):
    titulo = "Proyectos del kiosko"

    def monta(self):
        conf = kiosko.Conf()
        todos = kiosko.catalogo(conf, ocultas=True)
        fuera = conf["ocultar"].replace(",", " ").split()
        li = self.lista()
        li.add(fila("Al encender se abre", "Lo primero que sale al entrar en el kiosko",
                    combo({"": "La lista de proyectos", **{a["id"]: a["nombre"] for a in todos}}, conf["app_inicial"], lambda v: pon_ajuste("app_inicial", v))))
        li.add(fila("Un proyecto cada vez", "Al abrir uno se cierran los demás. Recomendado con 8 GB de memoria o menos",
                    self.llave(kiosko.si(conf["una_a_la_vez"]), lambda v: pon_ajuste("una_a_la_vez", "si" if v else "no"))))
        self.pon(texto("Qué proyectos salen", "grupo"))
        li = self.lista()
        for a in todos:
            def cambia(v, i=a["id"]):
                ahora = [x for x in kiosko.Conf()["ocultar"].replace(",", " ").split() if x != i]
                pon_ajuste("ocultar", " ".join(ahora if v else [*ahora, i]))
            li.add(fila(a["nombre"], a["desc"], self.llave(a["id"] not in fuera, cambia)))
        self.pon(texto("El orden, los colores y el resto del aspecto se cambian en el propio kiosko, con «Personalizar».", "tenue"))

    @staticmethod
    def llave(ahora: bool, cambia) -> Gtk.Switch:
        s = Gtk.Switch(active=ahora)
        s.connect("notify::active", lambda w, _p: cambia(w.get_active()))
        return s


def pon_ajuste(clave: str, valor: str) -> None:
    kiosko.ajustar({clave: valor})
    if kiosko.ORDENES.exists():
        programa("suite-kiosko", "recargar")


class Pantalla(Pagina):
    titulo = "Pantalla, teclado, sonido y hora"

    def monta(self):
        conf = kiosko.Conf()
        li = self.lista()
        aj = kiosko.AJUSTES
        li.add(fila("Tamaño de todo en el kiosko", aj["escala"][1], combo(aj["escala"][2], conf["escala"], lambda v: pon_ajuste("escala", v))))
        li.add(fila("Giro de la pantalla en el kiosko", aj["rotar"][1], combo(aj["rotar"][2], conf["rotar"], lambda v: pon_ajuste("rotar", v))))
        li.add(fila("Teclado", "En el kiosko se nota la próxima vez que se abra", combo(TECLADOS, conf["teclado"], self.teclado)))
        zonas = corre(["timedatectl", "list-timezones"])[1].split()
        ahora = corre(["timedatectl", "show", "-p", "Timezone", "--value"])[1]
        if zonas:
            li.add(fila("Zona horaria", "", combo({z: z for z in zonas}, ahora, self.zona)))
        b = []
        if not EN_KIOSKO:
            for orden, t in (("xfce4-display-settings", "Pantallas del escritorio"), ("pavucontrol", "Sonido"), ("xfce4-settings-manager", "Todos los ajustes")):
                if shutil.which(orden):
                    b.append(boton(t, lambda o=orden: programa(o)))
        elif shutil.which("pavucontrol"):
            b.append(boton("Sonido", lambda: programa("pavucontrol")))
        self.pon(tira(*b))

    @staticmethod
    def teclado(v: str):
        pon_ajuste("teclado", v)
        if v and not EN_KIOSKO:
            programa("setxkbmap", v)

    def zona(self, z: str):
        def luego(r):
            if isinstance(r, Exception) or not r[0]:
                self.v.avisa("No se ha podido cambiar la zona horaria", str(r if isinstance(r, Exception) else r[1]))
        en_hilo(lambda: como_root(["timedatectl", "set-timezone", z]), luego)


class Seguridad(Pagina):
    titulo = "Contraseña del panel"

    def monta(self):
        self.pon(texto("Los proyectos también se ven desde cualquier equipo de tu red, en http://IP-de-este-equipo/. Sin contraseña puede entrar "
                       "cualquiera que esté conectado a ella.", "tenue"))
        self.estado = self.pon(texto(""))
        self.a, self.b = (Gtk.Entry(visibility=False, placeholder_text=t, width_chars=30, halign=Gtk.Align.START) for t in ("Contraseña nueva", "Repítela"))
        self.pon(self.a)
        self.pon(self.b)
        self.pon(tira(boton("Guardar", self.guarda, True), boton("Quitar la contraseña", lambda: self.manda(""))))

    def entra(self):
        self.estado.set_text("Ahora tiene contraseña. El usuario es «suite»." if Path("/etc/suite/hud-auth.conf").exists() else "Ahora no tiene contraseña.")

    def guarda(self):
        if not self.a.get_text() or self.a.get_text() != self.b.get_text():
            self.v.avisa("Las contraseñas no coinciden", "Escribe la misma en los dos sitios.")
        else:
            self.manda(self.a.get_text())

    def manda(self, clave: str):
        def luego(r):
            if isinstance(r, Exception) or not r[0]:
                self.v.avisa("No se ha podido cambiar", str(r if isinstance(r, Exception) else r[1]))
            self.a.set_text("")
            self.b.set_text("")
            self.entra()
        en_hilo(lambda: como_root(["/usr/local/bin/suite-hud", "clave"], f"{clave}\n{clave}\n"), luego)


# ------------------------------------------------------------------ ventana
class Ventana(Gtk.Window):
    PAGINAS = {"inicio": ("Inicio", Inicio), "red": ("Red y wifi", Red), "avatares": ("Avatares", Avatares), "modelos": ("Modelos de IA", Modelos),
               "claves": ("Claves de IA", Claves), "proyectos": ("Proyectos", Proyectos), "pantalla": ("Pantalla y hora", Pantalla),
               "seguridad": ("Contraseña", Seguridad)}

    def __init__(self, primera: str):
        super().__init__(title="Preparar el equipo", icon_name="suite-preparar")
        self.set_default_size(980, 680)
        self.ids = {a["id"] for a in kiosko.catalogo(kiosko.Conf(), ocultas=True)}
        self.pila = Gtk.Stack(transition_type=Gtk.StackTransitionType.NONE)
        for id_, (corto, clase) in self.PAGINAS.items():
            self.pila.add_titled(clase(self), id_, corto)
        lado = Gtk.StackSidebar(stack=self.pila, width_request=190)
        c = Gtk.Box()
        c.pack_start(lado, False, False, 0)
        c.pack_start(self.pila, True, True, 0)
        self.add(c)
        self.connect("destroy", Gtk.main_quit)
        self.show_all()
        self.pila.connect("notify::visible-child", lambda *_: self.pila.get_visible_child().entra())
        self.ve(primera)
        if primera == "inicio":
            self.pila.get_visible_child().entra()

    def ve(self, id_: str):
        self.pila.set_visible_child_name(id_)

    def hay(self, id_: str) -> bool:
        return id_ in self.ids

    def al_kiosko(self):
        if EN_KIOSKO:
            self.close()
        else:
            programa("suite-escritorio", "kiosko")

    def web(self, url: str):
        if EN_KIOSKO:
            programa("/usr/bin/python3", "/opt/suite/kiosko/navegador.py", url, "Internet")
        else:
            programa("xdg-open", url)

    def avisa(self, titulo: str, t: str):
        d = Gtk.MessageDialog(transient_for=self, modal=True, buttons=Gtk.ButtonsType.CLOSE, text=titulo, secondary_text=t)
        d.run()
        d.destroy()

    def pregunta(self, titulo: str, t: str) -> bool:
        d = Gtk.MessageDialog(transient_for=self, modal=True, buttons=Gtk.ButtonsType.OK_CANCEL, text=titulo, secondary_text=t)
        r = d.run()
        d.destroy()
        return r == Gtk.ResponseType.OK


if __name__ == "__main__":
    GLib.set_prgname("suite-preparar")
    estilo = Gtk.CssProvider()
    estilo.load_from_data(CSS)
    Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), estilo, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
    pagina = sys.argv[1] if len(sys.argv) > 1 else "inicio"
    Ventana(pagina if pagina in Ventana.PAGINAS else "inicio")
    Gtk.main()
