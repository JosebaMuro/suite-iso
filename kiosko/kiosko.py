#!/usr/bin/env python3
"""Gestor del kiosko: abre los proyectos de la suite a pantalla completa desde el HUD.

Corre dentro de un compositor mínimo (sway) y solo mantiene en marcha lo que se está usando:
  - el HUD (suite-kiosko-hud) se cierra al abrir un proyecto y reaparece al volver;
  - al volver sin cerrar, el proyecto queda en pausa (congelado): conserva su sitio y no gasta CPU;
  - las apps web usan el servidor del panel (suite-app@ID): se arranca al abrirlas y se para al cerrarlas.

El catálogo es el del panel (hud/apps.json) más las fichas de /etc/suite/kiosko.d, las de
~/.config/suite-kiosko/apps.d y las de kiosko/apps.d. Formato y ajustes: docs/KIOSKO.md.
Solo usa la biblioteca estándar de Python.
"""
from __future__ import annotations

import configparser
import errno
import glob
import json
import os
import queue
import re
import secrets
import selectors
import shlex
import shutil
import signal
import socket
import struct
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

AQUI = Path(__file__).resolve().parent
CASA = Path.home()
RUN = Path(os.environ.get("XDG_RUNTIME_DIR") or f"/tmp/suite-kiosko-{os.getuid()}")
ESTADO = Path(os.environ.get("XDG_STATE_HOME") or CASA / ".local/state") / "suite-kiosko"
PROPIO = Path(os.environ.get("XDG_CONFIG_HOME") or CASA / ".config") / "suite-kiosko"
HUD_CONF = PROPIO / "hud.conf"    # lo que se cambia en «Personalizar»; manda sobre los otros dos
CONFS = [Path("/etc/suite/kiosko.conf"), PROPIO / "kiosko.conf", HUD_CONF]
CATALOGOS = [AQUI.parent / "hud/apps.json"]
FICHAS = [AQUI / "apps.d", Path("/etc/suite/kiosko.d"), PROPIO / "apps.d"]
ORDENES = RUN / "suite-kiosko.sock"
PANEL = "http://127.0.0.1:8090"
PYTHON = os.environ.get("SUITE_PYTHON", "/usr/bin/python3")
HUD_WS = "hud"
FOTO = RUN / "suite-kiosko.bmp"   # la pantalla «Abriendo…», que queda de fondo mientras aparece la app

DEFECTO = {
    "titulo": "Suite", "al_volver": "pausar", "una_a_la_vez": "no", "navegador": "auto", "app_inicial": "",
    "apps_del_sistema": "no", "ocultar": "", "orden": "", "letra": "1", "escala": "1", "rotar": "0",
    "teclado": "", "espera": "240", "terminal_letra": "16",
    "diseno": "lista", "reloj": "si", "medidor": "si", "paleta": "ambar", "acento": "",
}
# fondo, panel, linea, texto, tenue, acento, aviso
PALETAS = {
    "ambar": ("Ámbar", "0e121b 161c29 2b364b e7ebf3 97a3b9 e8a33d f07f6c"),
    "oceano": ("Océano", "07161f 0e2430 1f4152 e3f1f6 8fb0be 35b8d6 ff9270"),
    "bosque": ("Bosque", "0d1611 15231b 2a4234 e6f0e9 96b0a0 6fca7e f2a65a"),
    "violeta": ("Violeta", "140f1f 1f1830 3a2f57 eeeaf7 a89fc4 b08cff ff8fa3"),
    "rojo": ("Rojo", "170c0d 251416 472a2d f6e9e9 bd9c9d ff5d5d ffc35a"),
    "claro": ("Claro", "f3f1ec e3dfd6 c2bcae 22262e 5f6672 b3560b b3261e"),
    "contraste": ("Alto contraste", "000000 1a1a1a 6b6b6b ffffff d6d6d6 ffe600 ff8a8a"),
}
ACENTOS = {"": "El del tema", "e8a33d": "Ámbar", "ff7a45": "Naranja", "ff5d73": "Rojo", "ff8ad1": "Rosa", "b08cff": "Violeta",
           "5aa2ff": "Azul", "35d0d6": "Turquesa", "6fca7e": "Verde", "f2f2f2": "Blanco"}
SI_NO = {"si": "Sí", "no": "No"}
# clave: (nombre, qué hace, valores posibles). Lo que sale en «Personalizar», en este orden
AJUSTES = {
    "diseno": ("Distribución", "Cómo se colocan los proyectos en la pantalla.", {"lista": "Lista", "mosaico": "Mosaico"}),
    "paleta": ("Tema", "Los colores de toda la pantalla.", {k: v[0] for k, v in PALETAS.items()}),
    "acento": ("Color de acento", "El color de lo elegido, el título y los botones.", ACENTOS),
    "letra": ("Tamaño", "El de la letra y todo lo demás del HUD.", {x: f"{round(float(x) * 100)} %" for x in ("0.8", "0.9", "1", "1.1", "1.2", "1.35", "1.5")}),
    "reloj": ("Reloj", "La hora, arriba a la derecha.", SI_NO),
    "medidor": ("Medidor del equipo", "Memoria, procesador, temperatura y batería, abajo del todo.", SI_NO),
    "app_inicial": ("Al encender", "Lo que se abre al entrar en el kiosko.", {}),
    "al_volver": ("Al volver de un proyecto", "Qué pasa con el proyecto cuando vuelves aquí con Super+Escape.",
                  {"pausar": "Queda en pausa", "seguir": "Sigue de fondo", "cerrar": "Se cierra"}),
    "una_a_la_vez": ("Un proyecto cada vez", "Al abrir uno se cierran los demás. Ahorra memoria.", SI_NO),
    "escala": ("Escala de la pantalla", "Agranda también los proyectos. Útil en pantallas 4K.", {x: f"{round(float(x) * 100)} %" for x in ("1", "1.25", "1.5", "1.75", "2")}),
    "rotar": ("Giro de la pantalla", "Para pantallas puestas en vertical o del revés.", {"0": "Sin girar", "90": "90°", "180": "180°", "270": "270°"}),
}


def aviso(*a) -> None:
    print("kiosko:", *a, file=sys.stderr, flush=True)


def si(v) -> bool:
    return str(v).strip().lower() in ("si", "sí", "yes", "true", "1", "on")


class Conf:
    def __init__(self):
        c = configparser.ConfigParser(interpolation=None, inline_comment_prefixes=None)
        for f in CONFS:
            try:
                c.read(f, encoding="utf-8")
            except configparser.Error as e:
                aviso(f"{f}: {e}")
        self.v = dict(DEFECTO)
        if c.has_section("kiosko"):
            self.v.update({k: v.strip() for k, v in c.items("kiosko")})
        # los colores son los de la paleta, encima los de [tema] y encima el acento elegido en «Personalizar»
        nombres = ("fondo", "panel", "linea", "texto", "tenue", "acento", "aviso")
        self.tema = dict(zip(nombres, PALETAS.get(self.v["paleta"], PALETAS["ambar"])[1].split()))
        if c.has_section("tema"):
            self.tema.update(c.items("tema"))
        if re.fullmatch(r"#?[0-9a-fA-F]{6}", self.v["acento"]):
            self.tema["acento"] = self.v["acento"]

    def __getitem__(self, k: str) -> str:
        return self.v[k]

    def numero(self, k: str) -> float:
        try:
            return float(self.v[k].replace(",", "."))
        except ValueError:
            aviso(f"{k}={self.v[k]} no es un número")
            return float(DEFECTO[k])


def ajustar(cambios: dict[str, str] | None) -> None:
    """Guarda ajustes en hud.conf; None los quita todos y vuelven los de kiosko.conf."""
    if cambios is None:
        HUD_CONF.unlink(missing_ok=True)
        return
    c = configparser.ConfigParser(interpolation=None)
    try:
        c.read(HUD_CONF, encoding="utf-8")
    except configparser.Error:
        c.clear()
    if not c.has_section("kiosko"):
        c.add_section("kiosko")
    c["kiosko"].update(cambios)
    PROPIO.mkdir(parents=True, exist_ok=True)
    nuevo = HUD_CONF.with_suffix(".tmp")
    with open(nuevo, "w", encoding="utf-8") as f:
        f.write("# Lo escribe «Personalizar» en el kiosko. Borra una línea para que vuelva a mandar kiosko.conf\n")
        c.write(f)
    nuevo.replace(HUD_CONF)


# ------------------------------------------------------------------ catálogo
def existe(patron: str) -> str | None:
    """Ruta que cumple «requiere»: una ruta, un patrón (~/Apps/X-*.AppImage) o una orden del PATH."""
    p = os.path.expanduser(patron)
    if "/" not in p:
        return shutil.which(p)
    return max(glob.glob(p), key=os.path.getmtime, default=None)


def valida(a: dict) -> dict | None:
    if not isinstance(a, dict) or not re.fullmatch(r"[A-Za-z0-9_-]{1,40}", str(a.get("id", ""))) or a["id"] == HUD_WS:
        aviso(f"ficha sin un id válido: {str(a)[:80]}")
        return None
    a = dict(a)
    a.setdefault("nombre", a["id"])
    a.setdefault("desc", "")
    a.setdefault("tipo", "web" if a.get("url") or a.get("puerto_local") else "x")
    for campo in ("orden", "tui"):
        if isinstance(a.get(campo), str):
            a[campo] = shlex.split(a[campo])
    ruta = ""
    req = a.get("requiere") or []
    for r in [req] if isinstance(req, str) else req:
        ruta = existe(r) or ""
        if ruta:
            break
    if req and not ruta:
        return None
    for campo in ("orden", "tui"):
        if a.get(campo):
            a[campo] = [os.path.expanduser(x.replace("{requiere}", ruta)) for x in a[campo]]
    tui = a.get("tui")
    if tui and not shutil.which(tui[0]):
        a["tui"] = None
    a["modos"] = [m for m, hay in (("gui", a["tipo"] == "web" or a.get("orden")), ("tui", a.get("tui"))) if hay]
    return a if a["modos"] else None


def del_sistema() -> list[dict]:
    """Programas instalados con acceso en el menú (.desktop), incluidos los de Flatpak."""
    datos = [str(CASA / ".local/share"), str(CASA / ".local/share/flatpak/exports/share"),
             "/var/lib/flatpak/exports/share", "/usr/local/share", "/usr/share"]
    vistos: dict[str, dict] = {}
    for d in datos:
        for f in sorted(glob.glob(d + "/applications/**/*.desktop", recursive=True)):
            c = configparser.RawConfigParser(strict=False)
            try:
                c.read(f, encoding="utf-8")
                e = c["Desktop Entry"]
            except (configparser.Error, KeyError, UnicodeDecodeError):
                continue
            id_ = re.sub(r"[^A-Za-z0-9_-]", "-", Path(f).stem)[:40]
            if id_ in vistos or id_.startswith("suite-") or e.get("type") != "Application" or "true" in (e.get("nodisplay"), e.get("hidden")):
                continue
            if e.get("tryexec") and not shutil.which(e["tryexec"]):
                continue
            try:
                orden = [x for x in shlex.split(e.get("exec", "")) if not re.fullmatch(r"%[a-zA-Z]|@@u?", x)]
            except ValueError:
                continue
            if orden and "suite-kiosko" not in orden[0]:
                campo = "tui" if e.get("terminal") == "true" else "orden"
                vistos[id_] = {"id": id_, "nombre": e.get("name[es]") or e.get("name", id_),
                               "desc": e.get("comment[es]") or e.get("comment", ""), "tipo": "x", campo: orden}
    return sorted(vistos.values(), key=lambda a: a["nombre"].lower())


def catalogo(conf: Conf, ocultas: bool = False) -> list[dict]:
    fuentes = [f for f in CATALOGOS if f.exists()]
    for d in FICHAS:
        fuentes += sorted(d.glob("*.json"))
    todas: dict[str, dict] = {}
    for f in fuentes:
        try:
            datos = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError) as e:
            aviso(f"{f}: {e}")
            continue
        lista = datos.get("apps", [datos]) if isinstance(datos, dict) else datos
        for a in lista:
            if isinstance(a, dict) and a.get("id"):
                # una ficha con un id que ya existe cambia solo los campos que trae
                todas[a["id"]] = {**todas.get(a["id"], {}), **a}
    if si(conf["apps_del_sistema"]):
        for a in del_sistema():
            todas.setdefault(a["id"], a)
    fuera = set() if ocultas else set(conf["ocultar"].replace(",", " ").split())
    apps = [v for a in todas.values() if a["id"] not in fuera and not a.get("oculta") and (v := valida(a))]
    primero = conf["orden"].replace(",", " ").split()
    return sorted(apps, key=lambda a: primero.index(a["id"]) if a["id"] in primero else len(primero))


# ------------------------------------------------------------------ sway
class Sway:
    ORDEN, ARBOL = 0, 4

    def __init__(self):
        self.c = self._abre()

    @staticmethod
    def _abre() -> socket.socket:
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.connect(os.environ["SWAYSOCK"])
        return s

    @staticmethod
    def _envia(s: socket.socket, tipo: int, texto: str = "") -> None:
        b = texto.encode()
        s.sendall(b"i3-ipc" + struct.pack("=II", len(b), tipo) + b)

    @staticmethod
    def _lee(s: socket.socket):
        def exacto(n: int) -> bytes:
            b = b""
            while len(b) < n:
                t = s.recv(n - len(b))
                if not t:
                    raise ConnectionError("sway ha cerrado la conexión")
                b += t
            return b
        largo, _tipo = struct.unpack("=II", exacto(14)[6:])
        return json.loads(exacto(largo))

    def orden(self, texto: str) -> bool:
        self._envia(self.c, self.ORDEN, texto)
        r = self._lee(self.c)
        mal = [x.get("error") for x in r if not x.get("success")]
        # cerrar las ventanas de un espacio que ya no tiene ninguna no es un error
        if mal and "No matching node" not in str(mal):
            aviso(f"sway: {texto}: {mal}")
        return not mal

    def eventos(self) -> socket.socket:
        s = self._abre()
        self._envia(s, 2, '["window"]')
        self._lee(s)
        return s

    def pantalla(self) -> tuple[int, int]:
        """Tamaño de la pantalla en uso, ya girada y escalada."""
        self._envia(self.c, 3)
        s = [o for o in self._lee(self.c) if o.get("active")]
        r = next((o["rect"] for o in s if o.get("focused")), s[0]["rect"])
        return r["width"], r["height"]

    def ventanas(self) -> dict[str, int]:
        """Ventanas de cada espacio de trabajo."""
        self._envia(self.c, self.ARBOL)
        cuenta: dict[str, int] = {}

        def baja(n: dict, ws: str | None) -> None:
            if n.get("type") == "workspace":
                ws = n["name"]
            if n.get("pid") and ws:
                cuenta[ws] = cuenta.get(ws, 0) + 1
            for h in n.get("nodes", []) + n.get("floating_nodes", []):
                baja(h, ws)
        baja(self._lee(self.c), None)
        return cuenta


# ------------------------------------------------------------------ procesos
def con_systemd() -> bool:
    return (RUN / "systemd/private").exists() and shutil.which("systemd-run") is not None


def unidad(id_: str) -> str:
    return f"suite-kiosko-{id_}.scope"


def cgroup(pid: int) -> Path | None:
    try:
        for li in Path(f"/proc/{pid}/cgroup").read_text().splitlines():
            if li.startswith("0::") and "suite-kiosko-" in li:
                return Path("/sys/fs/cgroup" + li[3:])
    except OSError:
        pass
    return None


def memoria_cgroup(cg: Path) -> int:
    try:
        d = dict(li.split() for li in (cg / "memory.stat").read_text().splitlines())
        return (int(d.get("anon", 0)) + int(d.get("shmem", 0))) >> 20
    except (OSError, ValueError):
        return 0


def memoria_sesion(sid: int) -> int:
    """Sin cgroups: suma la memoria proporcional de los procesos de la sesión."""
    total = 0
    for p in Path("/proc").glob("[0-9]*"):
        try:
            if int((p / "stat").read_text().rsplit(")", 1)[1].split()[3]) == sid:
                total += int(re.search(r"^Pss:\s+(\d+)", (p / "smaps_rollup").read_text(), re.M)[1])
        except (OSError, ValueError, IndexError, TypeError):
            continue
    return total >> 10


def ultima_linea(id_: str) -> str:
    try:
        lineas = [li.strip() for li in (ESTADO / f"{id_}.log").read_text(errors="replace").splitlines() if li.strip()]
        return re.sub(r"\x1b\[[0-9;?]*[a-zA-Z]|[\x00-\x1f]", " ", lineas[-1])[:220] if lineas else ""
    except OSError:
        return ""


def es_flutter(programa: str) -> bool:
    ruta = shutil.which(programa)
    return bool(ruta) and (Path(ruta).resolve().parent / "lib/libflutter_linux_gtk.so").exists()


def ejecuta(id_: str, orden: list[str]) -> None:
    """Se convierte en la orden de una app (kiosko.py _app ID -- ORDEN...), en su propio grupo."""
    base = id_.removeprefix("srv-")
    try:
        os.setsid()
    except OSError:
        pass
    ESTADO.mkdir(parents=True, exist_ok=True)
    log = os.open(ESTADO / f"{id_}.log", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    os.dup2(log, 1)
    os.dup2(log, 2)
    os.dup2(os.open(os.devnull, os.O_RDONLY), 0)
    os.chdir(CASA)
    os.environ.setdefault("NO_AT_BRIDGE", "1")
    if not glob.glob("/dev/dri/renderD*"):
        os.environ["LIBGL_ALWAYS_SOFTWARE"] = "1"
    tamano = AQUI / "suite-kiosko-tamano.so"
    if tamano.exists() and es_flutter(orden[0]):
        try:                                         # ver kiosko/tamano.c
            orden = ["env", "SUITE_PANTALLA={}x{}".format(*Sway().pantalla()), f"LD_PRELOAD={tamano}", *orden]
        except (OSError, KeyError, IndexError, ValueError) as e:
            print(f"kiosko: no se pudo leer el tamaño de la pantalla: {e}", flush=True)
    if con_systemd():
        subprocess.run(["systemctl", "--user", "reset-failed", unidad(id_)], capture_output=True)
        orden = ["systemd-run", "--user", "--scope", "--quiet", "--collect", "-p", "TimeoutStopSec=5", f"--unit={unidad(id_)}",
                 f"--description=Kiosko · {base}", "--", *orden]
    (RUN / f"suite-kiosko-{id_}.pid").write_text(str(os.getpid()))
    try:
        os.execvp(orden[0], orden)
    except OSError as e:
        print(f"{orden[0]}: {e.strerror}", flush=True)
        os._exit(127)


class App:
    """Un proyecto abierto: su proceso, su espacio de trabajo y el servidor que arrancó, si es web."""

    def __init__(self, ficha: dict, modo: str):
        self.f, self.id, self.modo = ficha, ficha["id"], modo
        self.pid = 0
        self.pidfd = -1
        self.lanzada = False       # antes de lanzarla, el fichero con su pid puede ser de la vez anterior
        self.pausada = self.cerrando = self.mostrada = False
        self.nacida = time.monotonic()
        self.sin_ventanas = 0.0
        self.matar_en = 0.0
        self.servidor: str | None = None   # «panel» o «propio» si lo arrancó el kiosko
        self.srv: subprocess.Popen | None = None
        self.ram = 0

    def ws(self) -> str:
        return self.id

    def congela(self, para: bool) -> None:
        if self.pausada == para or not self.pid:
            return
        if cgroup(self.pid):
            r = subprocess.run(["systemctl", "--user", "freeze" if para else "thaw", unidad(self.id)], capture_output=True, text=True)
            if r.returncode:
                aviso(f"{self.id}: {r.stderr.strip()}")
                return
        else:
            self._senal(signal.SIGSTOP if para else signal.SIGCONT)
        self.pausada = para

    def _senal(self, s: int) -> None:
        try:
            os.killpg(self.pid, s)
        except OSError:
            pass

    def mata(self, fuerte: bool = False) -> None:
        self.congela(False)
        if self.pid and cgroup(self.pid):
            subprocess.run(["systemctl", "--user", "--no-block", "stop", unidad(self.id)], capture_output=True)
        s = signal.SIGKILL if fuerte else signal.SIGTERM
        self._senal(s)

    def mide(self) -> int:
        cg = cgroup(self.pid) if self.pid else None
        total = memoria_cgroup(cg) if cg else memoria_sesion(self.pid) if self.pid else 0
        if self.servidor == "panel":
            for g in glob.glob(f"/sys/fs/cgroup/system.slice/**/suite-app@{glob.escape(self.id)}.service", recursive=True):
                total += memoria_cgroup(Path(g))
        elif self.srv:
            cg = cgroup(self.srv.pid)
            total += memoria_cgroup(cg) if cg else memoria_sesion(self.srv.pid)
        self.ram = total or self.ram
        return self.ram


# ------------------------------------------------------------------ servidores de las apps web
def panel(ruta: str, metodo: str = "GET", espera: float = 3):
    try:
        with urllib.request.urlopen(urllib.request.Request(PANEL + ruta, method=metodo), timeout=espera) as r:
            return json.load(r)
    except (OSError, ValueError):
        return None


def panel_app(id_: str) -> dict | None:
    return next((a for a in panel("/api/apps") or [] if a["id"] == id_), None)


def escucha(puerto: int, host: str = "127.0.0.1") -> bool:
    try:
        with socket.create_connection((host, puerto), timeout=1):
            return True
    except OSError:
        return False


def para_servidor(app: App) -> None:
    if app.f.get("mantener_servidor"):
        return
    if app.servidor == "panel":
        panel(f"/api/apps/{app.id}/parar", "POST", 20)
    elif app.srv:
        if cgroup(app.srv.pid):
            subprocess.run(["systemctl", "--user", "--no-block", "stop", unidad("srv-" + app.id)], capture_output=True)
        try:
            os.killpg(app.srv.pid, signal.SIGTERM)
        except OSError:
            pass
        try:
            app.srv.wait(10)
        except subprocess.TimeoutExpired:
            os.killpg(app.srv.pid, signal.SIGKILL)
            app.srv.wait()
    app.servidor = None


# ------------------------------------------------------------------ mando: botón central
def mandos() -> list[int]:
    """Mandos de juego que se pueden leer (la sesión activa tiene permiso) con botón central."""
    fds = []
    try:
        import fcntl
        for d in glob.glob("/dev/input/event*"):
            try:
                fd = os.open(d, os.O_RDONLY | os.O_NONBLOCK)
            except OSError:
                continue
            bits = bytearray(96)
            try:
                fcntl.ioctl(fd, 0x80004521 | len(bits) << 16, bits)   # EVIOCGBIT(EV_KEY)
                if bits[316 // 8] >> (316 % 8) & 1:                    # BTN_MODE
                    fds.append(fd)
                    continue
            except OSError:
                pass
            os.close(fd)
    except ImportError:
        pass
    return fds


EVENTO = struct.Struct("llHHi")


# ------------------------------------------------------------------ el gestor
class Kiosko:
    def __init__(self):
        self.conf = Conf()
        self.sway = Sway()
        self.sel = selectors.DefaultSelector()
        self.apps: dict[str, App] = {}
        self.catalogo: list[dict] = []
        self.hud: subprocess.Popen | None = None
        self.hud_buf = b""
        self.visible = ""          # id de la app en pantalla («» = HUD)
        self.foto = False          # el HUD ya ha dejado el fondo «Abriendo…»
        self.pendiente: tuple | None = None
        self.abriendo = ""         # id de la app que se está abriendo
        self.ultima = ""
        self.msg = ""
        self.personalizando = False
        self.caidas: list[float] = []
        self.tareas: queue.Queue = queue.Queue()
        self.aviso_r, self.aviso_w = os.pipe()
        self.sigue = True
        self.despues = ""          # acción al salir: reiniciar o apagar
        self.token = secrets.token_hex(16)
        self.fds_mando: list[int] = []
        self.proximo_mando = self.proxima_medida = 0.0
        self.memoria_modos = self._json("modos.json")
        self.picos = self._json("picos.json")

    # --- datos guardados
    @staticmethod
    def _json(nombre: str) -> dict:
        try:
            d = json.loads((ESTADO / nombre).read_text())
            return d if isinstance(d, dict) else {}
        except (OSError, ValueError):
            return {}

    @staticmethod
    def _guarda(nombre: str, d: dict) -> None:
        try:
            ESTADO.mkdir(parents=True, exist_ok=True)
            (ESTADO / nombre).write_text(json.dumps(d))
        except OSError as e:
            aviso(e)

    # --- otros hilos
    def en_hilo(self, trabajo, luego) -> None:
        def corre():
            try:
                r = trabajo()
            except Exception as e:  # noqa: BLE001 - el resultado se enseña en el HUD
                r = e
            self.tareas.put((luego, r))
            os.write(self.aviso_w, b"x")
        threading.Thread(target=corre, daemon=True).start()

    # --- HUD
    def sistema(self) -> list[tuple[str, str, int]]:
        if self.personalizando:
            return [("listo", "Listo", 0), ("restablecer", "Quitar los cambios", 1)]
        s = [("personalizar", "Personalizar", 0)]
        if shutil.which("suite-preparar"):
            s.append(("configurar", "Configurar", 0))
        if shutil.which("suite-wifi") or shutil.which("nmtui"):
            s.append(("wifi", "Red y wifi", 0))
        s.append(("terminal", "Terminal", 0))
        if shutil.which("wvkbd-mobintl"):
            s.append(("teclado", "Teclado en pantalla", 0))
        return s + [("salir", "Salir", 1), ("reiniciar", "Reiniciar", 1), ("apagar", "Apagar", 1)]

    def pinta(self) -> None:
        if not self.hud:
            return
        def limpio(x) -> str:
            return re.sub(r"[\t\r\n]+", " ", str(x))
        li = [["titulo", self.conf["titulo"]], ["letra", self.conf["letra"].replace(",", ".")]]
        li += [["tema", k, v.lstrip("#")] for k, v in self.conf.tema.items()]
        if self.conf["diseno"] == "mosaico":
            li.append(["ver", "mosaico"])
        li += [["ver", "sin" + k] for k in ("reloj", "medidor") if not si(self.conf[k])]
        if self.personalizando:
            li += self.filas_ajustes()
        en_panel = {} if self.personalizando else {a["id"]: a["estado"] for a in panel("/api/apps", espera=1) or []}
        for a in [] if self.personalizando else self.catalogo:
            ab = self.apps.get(a["id"])
            estado = "parada"
            if ab and ab.pid:
                ab.mide()
                estado = "cerrando" if ab.cerrando else "pausa" if ab.pausada else "marcha"
            elif en_panel.get(a["id"]) in ("activa", "arrancando"):
                estado = "servidor"
            modo = ab.modo if ab else self.modo(a)
            li.append(["app", a["id"], a["nombre"], a["desc"], estado, ab.ram if ab else 0,
                       self.picos.get(f"{a['id']}/{modo}", 0), ",".join(a["modos"]), modo])
        li += [["sis", *s] for s in self.sistema()]
        if self.ultima:
            li.append(["sel", self.ultima])
            self.ultima = ""
        if self.msg:
            li.append(["msg", self.msg])
        if self.abriendo:
            li.append(["abriendo", self.ficha(self.abriendo)["nombre"]])
        li.append(["fin"])
        try:
            self.hud.stdin.write("".join("\t".join(map(limpio, x)) + "\n" for x in li).encode())
            self.hud.stdin.flush()
        except OSError:
            pass

    def abre_hud(self) -> None:
        if not self.hud:
            binario = os.environ.get("SUITE_HUD") or str(AQUI / "suite-kiosko-hud")
            self.hud = subprocess.Popen([binario, str(AQUI / "fuentes")], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                        env={**os.environ, "SDL_VIDEODRIVER": "wayland,x11", "SUITE_FOTO": str(FOTO)})
            self.hud_buf = b""
            self.sel.register(self.hud.stdout, selectors.EVENT_READ, self.lee_hud)
        self.pinta()

    def cierra_hud(self) -> None:
        h, self.hud = self.hud, None
        if h:
            self.sel.unregister(h.stdout)
            h.stdin.close()
            try:
                h.wait(1)
            except subprocess.TimeoutExpired:
                h.kill()
                h.wait()
            h.stdout.close()

    def lee_hud(self) -> None:
        t = os.read(self.hud.stdout.fileno(), 4096)
        if not t:
            # el HUD se ha caído: se vuelve a abrir, y si no aguanta se sale a la consola
            self.cierra_hud()
            ahora = time.monotonic()
            self.caidas = [c for c in self.caidas if ahora - c < 30] + [ahora]
            if len(self.caidas) > 4:
                aviso("el HUD no se mantiene abierto; salgo")
                self.sigue = False
            elif not self.visible:
                self.abre_hud()
            return
        *lineas, self.hud_buf = (self.hud_buf + t).split(b"\n")
        for li in lineas:
            c = li.decode(errors="replace").split("\t")
            if c[0] == "foto":
                self.foto = True
                self.lanza_pendiente()
                if not self.hud:
                    return
                continue
            self.msg = ""
            if c[0] == "abrir":
                self.abre(c[1], c[2])
            elif c[0] == "cerrar":
                self.cierra(c[1])
            elif c[0] == "modo":
                self.memoria_modos[c[1]] = c[2]
                self._guarda("modos.json", self.memoria_modos)
                self.pinta()
            elif c[0] == "aj":
                self.cambia_ajuste(c[1], int(c[2]))
            elif c[0] == "atras":
                self.accion("listo")
            elif c[0] == "sis":
                self.accion(c[1])

    # --- personalizar
    def valores(self, clave: str) -> dict[str, str]:
        if clave == "app_inicial":
            return {"": "Esta pantalla", **{a["id"]: a["nombre"] for a in self.catalogo}}
        return AJUSTES[clave][2]

    def filas_ajustes(self) -> list[list]:
        li = []
        for clave, (nombre, desc, _v) in AJUSTES.items():
            v = self.valores(clave)
            li.append(["aj", clave, nombre, desc, v.get(self.conf[clave], self.conf[clave]), "Anterior", "Siguiente", ""])
        fuera = self.conf["ocultar"].replace(",", " ").split()
        for n, a in enumerate(catalogo(self.conf, ocultas=True), 1):
            no = a["id"] in fuera
            li.append(["aj", "app:" + a["id"], a["nombre"], "Su sitio entre los proyectos, y si se ve o no.",
                       "Oculto" if no else f"Puesto {n}", "Subir", "Bajar", "Mostrar" if no else "Ocultar"])
        return li

    def cambia_ajuste(self, clave: str, paso: int) -> None:
        if clave.startswith("app:"):
            id_ = clave[4:]
            if paso:
                ids = [a["id"] for a in catalogo(self.conf, ocultas=True)]
                if id_ not in ids:
                    return
                i = ids.index(id_)
                j = max(0, min(len(ids) - 1, i + paso))
                ids.insert(j, ids.pop(i))
                cambio = {"orden": " ".join(ids)}
            else:
                fuera = self.conf["ocultar"].replace(",", " ").split()
                fuera = [x for x in fuera if x != id_] if id_ in fuera else [*fuera, id_]
                cambio = {"ocultar": " ".join(fuera)}
        elif clave in AJUSTES:
            v = list(self.valores(clave))
            ahora = self.conf[clave]
            i = v.index(ahora) if ahora in v else -1 if paso >= 0 else 0
            cambio = {clave: v[(i + (paso or 1)) % len(v)]}
        else:
            return
        self.guarda_ajustes(cambio)

    def guarda_ajustes(self, cambio: dict[str, str] | None) -> None:
        try:
            ajustar(cambio)
        except OSError as e:
            self.msg = f"No se ha podido guardar: {e.strerror}"
        self.recarga()

    def recarga(self) -> None:
        antes, self.conf = self.conf, Conf()
        self.catalogo = catalogo(self.conf)
        if any(antes[k] != self.conf[k] for k in ("escala", "rotar")) or antes.tema.get("fondo") != self.conf.tema.get("fondo"):
            for li in pantalla_sway(self.conf):
                self.sway.orden(li)
        self.pinta()

    # --- fichas
    def ficha(self, id_: str) -> dict:
        extra = {
            "wifi": {"nombre": "Red y wifi", "tui": ["suite-wifi"] if shutil.which("suite-wifi") else ["nmtui"]},
            "configurar": {"nombre": "Preparar el equipo", "orden": ["suite-preparar"], "modos": ["gui"]},
            "terminal": {"nombre": "Terminal", "tui": [os.environ.get("SHELL") or "/bin/bash", "-l"]},
        }
        for a in self.catalogo:
            if a["id"] == id_:
                return a
        if id_ in extra:
            return {"id": id_, "desc": "", "tipo": "x", "modos": ["tui"], **extra[id_]}
        raise KeyError(id_)

    def modo(self, a: dict) -> str:
        m = self.memoria_modos.get(a["id"]) or a.get("modo")
        return m if m in a["modos"] else a["modos"][0]

    # --- abrir
    def abre(self, id_: str, modo: str = "") -> None:
        try:
            f = self.ficha(id_)
        except KeyError:
            self.msg = f"No hay ningún proyecto «{id_}»."
            return self.pinta()
        if self.abriendo or id_ == self.visible:
            return
        self.personalizando = False
        if self.visible:                             # pedido con otra en pantalla (por SSH): esa queda como al volver
            self.vuelve()
        if id_ in self.apps:
            return None if self.apps[id_].cerrando else self.muestra(id_)
        if si(self.conf["una_a_la_vez"]):
            for otra in list(self.apps):
                self.cierra(otra)
        if modo not in f["modos"]:
            modo = self.modo(f)
        app = self.apps[id_] = App(f, modo)
        self.msg = ""
        self.abriendo, self.foto, self.pendiente = id_, False, None
        self.pinta()
        if modo == "gui" and f["tipo"] == "web":
            self.en_hilo(lambda: self.prepara_web(app), lambda r: self.lanza(app, r))
        elif modo == "gui":
            self.en_hilo(lambda: self.libera_panel(id_), lambda _r: self.lanza(app, f["orden"]))
        else:
            letra = int(self.conf.numero("terminal_letra"))
            self.lanza(app, ["foot", f"--app-id=suite-{id_}", f"--title={f['nombre']}",
                             f"--font=monospace:size={letra}", "--", *f["tui"]])

    @staticmethod
    def libera_panel(id_: str) -> None:
        """Una app gráfica abierta en el panel (noVNC) se cierra allí: comparten los mismos datos."""
        a = panel_app(id_)
        if a and a["estado"] != "parada":
            panel(f"/api/apps/{id_}/parar", "POST", 20)
            time.sleep(1)

    def prepara_web(self, app: App) -> list[str]:
        """Deja su servidor en marcha y devuelve la orden que abre la ventana."""
        f, url = app.f, app.f.get("url")
        if not url:
            puerto = int(f["puerto_local"])
            a = panel_app(app.id)
            ruta = f.get("ruta", "/")
            if a:
                ruta = a["ruta"]
                if not escucha(puerto):
                    app.servidor = "panel"
                    r = panel(f"/api/apps/{app.id}/arrancar", "POST", 20)
                    if not r or not r.get("ok"):
                        raise RuntimeError((r or {}).get("detalle") or "el panel no pudo arrancar su servidor")
            elif not escucha(puerto):
                if not f.get("orden"):
                    raise RuntimeError(f"su servidor no está en marcha (puerto {puerto})")
                app.servidor = "propio"
                app.srv = subprocess.Popen([sys.executable, __file__, "_app", "srv-" + app.id, "--", *f["orden"]],
                                           env={**os.environ, "INFINITO_GUI_TOKEN": self.token})
            url = f"http://127.0.0.1:{puerto}" + ruta.replace("{token}", self.token)
            limite = time.monotonic() + self.conf.numero("espera")
            while not escucha(puerto):
                if app.cerrando:
                    raise RuntimeError("cancelado")
                if app.srv and app.srv.poll() is not None:
                    raise RuntimeError(ultima_linea("srv-" + app.id) or "su servidor se ha cerrado")
                if app.servidor == "panel" and (panel_app(app.id) or {}).get("estado") == "error":
                    raise RuntimeError("su servidor ha fallado; mira el registro en el panel")
                if time.monotonic() > limite:
                    raise RuntimeError(f"su servidor no contesta en el puerto {puerto}")
                time.sleep(.4)
        return self.navegador(url, f["nombre"], app.id)

    def navegador(self, url: str, titulo: str, id_: str) -> list[str]:
        n = self.conf["navegador"]
        datos = CASA / ".local/share/suite-kiosko/web"
        if n == "auto":
            webkit = any(glob.glob(f"/usr/lib*/{p}girepository-1.0/WebKit2-4.1.typelib") for p in ("", "*/"))
            n = "webkit" if webkit else next((x for x in ("chromium", "chromium-browser", "google-chrome", "google-chrome-stable",
                                                          "brave-browser", "microsoft-edge", "firefox", "firefox-esr") if shutil.which(x)), "")
            if not n:
                raise RuntimeError("no hay navegador: instala chromium, firefox o WebKitGTK")
        if n == "webkit":
            return [PYTHON, str(AQUI / "navegador.py"), url, titulo, str(datos / "webkit")]
        if "firefox" in n:
            perfil = datos / "firefox"
            perfil.mkdir(parents=True, exist_ok=True)
            return [n, "--no-remote", "--profile", str(perfil), "--kiosk", url]
        # Chromium y derivados: ventana de app sin pestañas y con lo mínimo en segundo plano
        return [n, f"--app={url}", f"--user-data-dir={datos / 'chromium' / id_}", "--ozone-platform-hint=auto", "--no-first-run",
                "--no-default-browser-check", "--disable-extensions", "--disable-sync", "--disable-component-update",
                "--disable-background-networking", "--password-store=basic", "--process-per-site",
                "--autoplay-policy=no-user-gesture-required"]

    def lanza(self, app: App, orden) -> None:
        if self.apps.get(app.id) is not app:       # se canceló mientras se preparaba
            return para_servidor(app)
        if isinstance(orden, Exception) or app.cerrando:
            return self.termina(app, "" if app.cerrando else f"{app.f['nombre']} no se ha podido abrir: {orden}")
        if self.hud and not self.foto:              # falta el fondo con «Abriendo…» que deja el HUD
            self.pendiente = (time.monotonic(), app, orden)
            return None
        # La ventana tiene que nacer a la vista y sin nada encima: si no, las apps de Flutter (Efesto, Director
        # de rol) se quedan a veces congeladas en su primera imagen, a 1280x720 (ver también tamano.c). Por eso el HUD no espera
        # delante: deja su imagen como fondo de pantalla y se cierra ya
        (RUN / f"suite-kiosko-{app.id}.pid").unlink(missing_ok=True)
        app.nacida, app.lanzada = time.monotonic(), True
        if self.hud:
            self.sway.orden(f"output * bg {FOTO} fill")
            time.sleep(.15)
        yo = shlex.join([sys.executable, str(Path(__file__).resolve()), "_app", app.id, "--", *orden])
        self.sway.orden(f"workspace {app.ws()}")
        self.cierra_hud()
        self.sway.orden(f"exec exec {yo}")           # sway pone su ventana en el espacio desde el que se lanzó
        return None

    def lanza_pendiente(self) -> None:
        p, self.pendiente = self.pendiente, None
        if p:
            self.foto = True
            self.lanza(p[1], p[2])

    def busca_pid(self, app: App) -> None:
        if not app.lanzada:
            return
        try:
            app.pid = int((RUN / f"suite-kiosko-{app.id}.pid").read_text())
            app.pidfd = os.pidfd_open(app.pid)
        except (OSError, ValueError) as e:
            if app.pid and getattr(e, "errno", 0) == errno.ESRCH:
                self.ha_acabado(app)             # duró menos que esta vuelta
            else:
                app.pid = 0
            return
        self.sel.register(app.pidfd, selectors.EVENT_READ, lambda: self.ha_acabado(app))

    # --- mostrar y volver
    def muestra(self, id_: str) -> None:
        app = self.apps[id_]
        app.congela(False)
        self.abriendo = "" if self.abriendo == id_ else self.abriendo
        self.msg = ""
        if not app.pid:
            self.busca_pid(app)
        self.sway.orden(f"workspace {app.ws()}")
        self.visible, app.mostrada = id_, True
        self.cierra_hud()

    def vuelve(self) -> None:
        """Vuelve al HUD; la app en pantalla queda en pausa, de fondo o cerrada, según los ajustes."""
        if not self.visible:
            if self.personalizando:
                self.accion("listo")
            if self.abriendo:                       # cancelar la que se está abriendo
                self.cierra(self.abriendo)
            return
        app, self.visible = self.apps.get(self.visible), ""
        self.sway.orden(f"workspace {HUD_WS}")
        if app:
            self.anota(app)
            self.ultima = app.id
            hacer = app.f.get("al_volver") or self.conf["al_volver"]
            if hacer == "pausar":
                app.congela(True)
            elif hacer == "cerrar":
                self.cierra(app.id)
        self.abre_hud()

    def anota(self, app: App) -> None:
        clave, ram = f"{app.id}/{app.modo}", app.mide()
        if ram > self.picos.get(clave, 0) or not app.mostrada:
            self.picos[clave] = ram
            self._guarda("picos.json", self.picos)

    # --- cerrar
    def cierra(self, id_: str) -> None:
        app = self.apps.get(id_)
        if not app:
            a = panel_app(id_)                      # solo está en marcha su servidor
            if a and a["estado"] != "parada":
                return self.en_hilo(lambda: (panel(f"/api/apps/{id_}/parar", "POST", 20), time.sleep(.5)), lambda _r: self.pinta())
            return None
        app.cerrando = True
        if self.abriendo == id_:                    # aún sin ventana: no hay nada que guardar
            if not app.pid:
                self.busca_pid(app)
            self.termina(app, "")
            return None
        if not app.pid:
            return None
        app.congela(False)
        self.sway.orden(f'[workspace="^{re.escape(app.ws())}$"] kill')   # como pulsar la X: deja guardar
        app.matar_en = app.matar_en or time.monotonic() + 8
        self.pinta()
        return None

    def ha_acabado(self, app: App) -> None:
        if app.pidfd >= 0:
            self.sel.unregister(app.pidfd)
            os.close(app.pidfd)
            app.pidfd = -1
        if not app.cerrando and self.sway.ventanas().get(app.ws()):
            return                                   # el lanzador acabó, pero su ventana sigue
        texto = ""
        if not app.mostrada and not app.cerrando:
            texto = f"{app.f['nombre']} se ha cerrado sin abrir ninguna ventana. {ultima_linea(app.id)}"
        self.termina(app, texto)

    def termina(self, app: App, texto: str) -> None:
        if self.apps.pop(app.id, None) is None:
            return
        if app.pidfd >= 0:
            self.sel.unregister(app.pidfd)
            os.close(app.pidfd)
            app.pidfd = -1
        if app.pid:
            app.mata()                               # lo que haya dejado suelto
        self.en_hilo(lambda: para_servidor(app), lambda _r: self.pinta())
        self.msg = texto or self.msg
        if self.abriendo == app.id:
            self.abriendo = ""
        if self.visible == app.id:
            self.ultima = app.id
            self.visible = ""
            self.sway.orden(f"workspace {HUD_WS}")
            self.abre_hud()
        else:
            if not self.visible and not self.hud:    # el HUD ya se había retirado para dejarle sitio
                self.sway.orden(f"workspace {HUD_WS}")
                self.ultima = app.id
                self.abre_hud()
            self.pinta()

    def ventanas_cambian(self) -> None:
        v = self.sway.ventanas()
        for app in list(self.apps.values()):
            n = v.get(app.ws(), 0)
            if n:
                app.sin_ventanas = 0
                if self.abriendo == app.id:
                    self.muestra(app.id)
            elif app.mostrada and not app.sin_ventanas:
                app.sin_ventanas = time.monotonic()

    # --- sistema
    def accion(self, que: str) -> None:
        if que in ("personalizar", "listo"):
            self.personalizando = que == "personalizar"
            self.pinta()
        elif que == "restablecer":
            self.guarda_ajustes(None)
        elif que in ("configurar", "wifi", "terminal"):
            self.abre(que)
        elif que == "teclado":
            if subprocess.run(["pkill", "-x", "-u", str(os.getuid()), "wvkbd-mobintl"], capture_output=True).returncode:
                self.sway.orden("exec wvkbd-mobintl -L 280")
        elif que in ("salir", "reiniciar", "apagar"):
            self.despues, self.sigue = que, False

    def orden_externa(self) -> None:
        c, _ = self.servicio.accept()
        with c:
            c.settimeout(1)
            try:
                p = c.recv(1024).decode().split()
            except OSError:
                return
            if p[:1] == ["inicio"]:
                self.vuelve()
            elif p[:1] == ["abrir"] and len(p) > 1:
                self.abre(p[1], p[2] if len(p) > 2 else "")
            elif p[:1] == ["cerrar"]:
                self.cierra(p[1] if len(p) > 1 else self.visible)
            elif p[:1] == ["salir"]:
                self.accion("salir")
            elif p[:1] == ["recargar"]:
                self.recarga()
            est = {"visible": self.visible or "hud", "abriendo": self.abriendo, "hud": bool(self.hud), "msg": self.msg,
                   "abiertas": {a.id: {"modo": a.modo, "pausada": a.pausada, "ram_mb": a.mide() if a.pid else 0, "pid": a.pid}
                                for a in self.apps.values()}}
            try:
                c.sendall(json.dumps(est, ensure_ascii=False).encode())
            except OSError:
                pass

    def lee_mando(self, fd: int) -> None:
        try:
            b = os.read(fd, EVENTO.size * 64)
        except BlockingIOError:
            return
        except OSError:
            b = b""
        if not b:
            self.sel.unregister(fd)
            os.close(fd)
            self.fds_mando.remove(fd)
            return
        for i in range(0, len(b) - EVENTO.size + 1, EVENTO.size):
            _s, _u, tipo, cod, val = EVENTO.unpack_from(b, i)
            if tipo == 1 and cod == 316 and val == 1:
                self.vuelve()

    # --- bucle
    def periodico(self) -> None:
        ahora = time.monotonic()
        if self.pendiente and ahora - self.pendiente[0] > 1:
            self.lanza_pendiente()
        for app in list(self.apps.values()):
            if not app.pid:
                self.busca_pid(app)
            if app.matar_en and ahora > app.matar_en:
                app.mata(fuerte=ahora > app.matar_en + 5)
            if app.sin_ventanas and ahora - app.sin_ventanas > 5 and not app.cerrando:
                app.cerrando = True
                self.termina(app, "")
            elif self.abriendo == app.id and app.pid and not app.mostrada and ahora - app.nacida > 120:
                app.cerrando = True
                self.termina(app, f"{app.f['nombre']} no ha abierto ninguna ventana en dos minutos.")
        if ahora > self.proxima_medida and self.visible in self.apps:
            self.proxima_medida = ahora + 15
            self.anota(self.apps[self.visible])
        if ahora > self.proximo_mando:
            self.proximo_mando = ahora + 20
            for fd in self.fds_mando:
                self.sel.unregister(fd)
                os.close(fd)
            self.fds_mando = mandos()
            for fd in self.fds_mando:
                self.sel.register(fd, selectors.EVENT_READ, lambda fd=fd: self.lee_mando(fd))

    def corre(self) -> str:
        self.catalogo = catalogo(self.conf)
        aviso(f"{len(self.catalogo)} proyectos:", " ".join(a["id"] for a in self.catalogo))
        ORDENES.unlink(missing_ok=True)
        self.servicio = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.servicio.bind(str(ORDENES))
        os.chmod(ORDENES, 0o600)
        self.servicio.listen(4)
        self.sel.register(self.servicio, selectors.EVENT_READ, self.orden_externa)
        ev = self.sway.eventos()

        def evento():
            if Sway._lee(ev).get("change") in ("new", "close", "move"):
                self.ventanas_cambian()

        def tareas():
            os.read(self.aviso_r, 64)
            while not self.tareas.empty():
                luego, r = self.tareas.get()
                luego(r)
        self.sel.register(ev, selectors.EVENT_READ, evento)
        self.sel.register(self.aviso_r, selectors.EVENT_READ, tareas)
        signal.signal(signal.SIGTERM, lambda *_: self.accion("salir"))
        self.sway.orden(f"workspace {HUD_WS}")
        self.abre_hud()
        if self.conf["app_inicial"]:
            self.abre(self.conf["app_inicial"])
        while self.sigue:
            # solo hay prisa mientras algo se abre o se cierra; si no, casi no despierta
            prisa = self.abriendo or any(not a.pid or a.matar_en or a.sin_ventanas for a in self.apps.values())
            for clave, _ in self.sel.select(.25 if prisa else 15):
                if clave.fileobj in (k.fileobj for k in self.sel.get_map().values()):
                    clave.data()
            self.periodico()
        self.apaga()
        return self.despues

    def apaga(self) -> None:
        for id_ in list(self.apps):
            self.cierra(id_)
        limite = time.monotonic() + 8
        while any(self.sway.ventanas().get(i) for i in self.apps) and time.monotonic() < limite:
            time.sleep(.2)
        for app in list(self.apps.values()):
            app.mata()
            para_servidor(app)
        self.cierra_hud()
        ORDENES.unlink(missing_ok=True)


# ------------------------------------------------------------------ órdenes
def pantalla_sway(conf: Conf) -> list[str]:
    return [f"output * scale {max(.5, min(4, conf.numero('escala')))}",
            f"output * transform {int(conf.numero('rotar')) if conf['rotar'] in ('90', '180', '270') else 'normal'}",
            f"output * bg #{conf.tema.get('fondo', '0e121b').lstrip('#')} solid_color"]


def conf_sway() -> str:
    conf = Conf()
    teclado = conf["teclado"]
    if not teclado:
        try:
            m = re.search(r'^XKBLAYOUT="?([\w,]+)', Path("/etc/default/keyboard").read_text(), re.M)
            teclado = m[1] if m else ""
        except OSError:
            pass
    yo = shlex.join([sys.executable, str(Path(__file__).resolve())])
    lineas = [
        "# Lo genera suite-kiosko en cada arranque; los cambios van en /etc/suite/kiosko.conf",
        "default_border none", "default_floating_border normal", "hide_edge_borders both", "gaps inner 0",
        "focus_follows_mouse no", "mouse_warping none", "focus_on_window_activation none", "xwayland enable",
        *pantalla_sway(conf),
        "seat * hide_cursor 4000",
        f'assign [app_id="^suite-hud$"] workspace {HUD_WS}',
        "input type:touchpad tap enabled", "input type:touchpad natural_scroll enabled",
        *([f"input type:keyboard xkb_layout {teclado}"] if re.fullmatch(r"[\w,]+", teclado) else []),
    ]
    for t in ("Mod4+Escape", "Ctrl+Mod1+BackSpace", "XF86HomePage"):
        lineas.append(f"bindsym {t} exec {yo} inicio")
    lineas += [
        f"bindsym Mod4+q exec {yo} cerrar",
        "bindsym --locked XF86AudioRaiseVolume exec wpctl set-volume -l 1 @DEFAULT_AUDIO_SINK@ 5%+",
        "bindsym --locked XF86AudioLowerVolume exec wpctl set-volume @DEFAULT_AUDIO_SINK@ 5%-",
        "bindsym --locked XF86AudioMute exec wpctl set-mute @DEFAULT_AUDIO_SINK@ toggle",
    ]
    if shutil.which("brightnessctl"):
        lineas += ["bindsym --locked XF86MonBrightnessUp exec brightnessctl set 5%+",
                   "bindsym --locked XF86MonBrightnessDown exec brightnessctl set 5%-"]
    lineas.append(f"exec exec {yo} _sesion")
    return "\n".join(lineas) + "\n"


def sesion() -> None:
    despues = "salir"
    try:
        # las apps que hablan con el gestor del usuario necesitan saber dónde está la pantalla
        if con_systemd():
            subprocess.run(["systemctl", "--user", "import-environment", "WAYLAND_DISPLAY", "DISPLAY", "SWAYSOCK", "XDG_CURRENT_DESKTOP"],
                           capture_output=True)
        despues = Kiosko().corre()
    except ConnectionError:
        return
    finally:
        accion = {"reiniciar": "reboot", "apagar": "poweroff"}.get(despues)
        if accion and subprocess.run(["systemctl", accion], capture_output=True).returncode:
            subprocess.run(["sudo", "-n", "systemctl", accion])
        try:
            Sway().orden("exit")
        except (OSError, KeyError):
            pass


def main() -> int:
    op = sys.argv[1] if len(sys.argv) > 1 else "estado"
    if op == "_app":
        ejecuta(sys.argv[2], sys.argv[4:])
    elif op == "_sesion":
        sesion()
    elif op == "_conf":
        print(conf_sway(), end="")
    elif op == "lista":
        for a in catalogo(Conf()):
            print(f"{a['id']:<16} {a['nombre']:<24} {' '.join(a['modos'])}")
    elif op == "ajustar":
        if len(sys.argv) != 4 or sys.argv[2] not in DEFECTO:
            print("uso: suite-kiosko ajustar CLAVE VALOR\nclaves:", ", ".join(DEFECTO), file=sys.stderr)
            return 2
        ajustar({sys.argv[2]: " ".join(sys.argv[3].split())})
        if ORDENES.exists():
            subprocess.run([sys.executable, __file__, "recargar"], capture_output=True)
    elif op in ("inicio", "abrir", "cerrar", "salir", "recargar", "estado"):
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            s.connect(str(ORDENES))
        except OSError:
            print("El kiosko no está abierto.", file=sys.stderr)
            return 1
        s.sendall(" ".join(sys.argv[1:]).encode())
        r = b"".join(iter(lambda: s.recv(4096), b""))
        if op == "estado":
            print(json.dumps(json.loads(r), ensure_ascii=False, indent=1))
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
