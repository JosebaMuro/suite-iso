#!/usr/bin/env python3
"""Panel de la red local (HUD) de la suite.

Un unico panel web en http://IP-del-equipo/ con todas las GUI de los proyectos:
  - las apps web (9000 tokens, editor de avatares, FreeLLMAPI, Oficina, Programador) se publican
    en la red local por nginx, cada una en su puerto (8101...), tal cual;
  - las apps de escritorio (Herrero, Director de rol, Juegos, LangGraph Chat) corren en un servidor
    grafico virtual (Xvfb) y se ven en el navegador con noVNC (8111...).
El panel las arranca bajo demanda (servicio suite-app@ID) y las muestra en pestanas.

  hud.py --servir        servicio del panel (API en 127.0.0.1:8090; nginx lo publica en :80)
  hud.py --nginx         configuracion de nginx para el panel y las apps
  hud.py --estado        estado de las apps (texto)
  hud.py --lista         ids y nombres de las apps instaladas (para whiptail)
"""
from __future__ import annotations

import json
import os
import secrets
import socket
import subprocess
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

AQUI = Path(__file__).resolve().parent
APPS_JSON = AQUI / "apps.json"
RUN = Path("/run/suite-hud")
TOKEN = RUN / "token"
PUERTO_API = 8090


def apps(todas: bool = False) -> list[dict]:
    datos = json.loads(APPS_JSON.read_text(encoding="utf-8"))["apps"]
    if todas:
        return datos
    return [a for a in datos if Path(a["requiere"]).exists()]


def app(id_: str) -> dict | None:
    return next((a for a in apps() if a["id"] == id_), None)


def puerto_interno(a: dict) -> int:
    """Puerto de 127.0.0.1 donde escucha la app (web) o su noVNC (x)."""
    return a["puerto_local"] if a["tipo"] == "web" else 6100 + a["pantalla"]


def token() -> str:
    try:
        return TOKEN.read_text().strip()
    except OSError:
        RUN.mkdir(parents=True, exist_ok=True)
        t = secrets.token_hex(16)
        TOKEN.write_text(t)
        os.chmod(TOKEN, 0o600)
        return t


def escucha(puerto: int) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", puerto), timeout=0.4):
            return True
    except OSError:
        return False


def servicio_activo(id_: str) -> str:
    r = subprocess.run(["systemctl", "is-active", f"suite-app@{id_}.service"],
                       capture_output=True, text=True)
    return r.stdout.strip() or "inactive"


def estado(a: dict) -> dict:
    s = servicio_activo(a["id"])
    if escucha(puerto_interno(a)):
        e = "activa"
    elif s in ("active", "activating", "reloading"):
        e = "arrancando"
    elif s == "failed":
        e = "error"
    else:
        e = "parada"
    ruta = a.get("ruta", "/vnc.html?autoconnect=1&reconnect=1&resize=scale&path=websockify")
    if a["tipo"] == "x":
        ruta = "/vnc.html?autoconnect=1&reconnect=1&resize=scale&path=websockify"
    return {
        "id": a["id"], "nombre": a["nombre"], "desc": a["desc"], "tipo": a["tipo"],
        "icono": a.get("icono", ""), "puerto": a["puerto_lan"], "estado": e,
        "ruta": ruta.replace("{token}", token()),
    }


def systemctl(accion: str, id_: str) -> tuple[bool, str]:
    r = subprocess.run(["systemctl", "--no-block", accion, f"suite-app@{id_}.service"],
                       capture_output=True, text=True)
    return r.returncode == 0, (r.stderr or r.stdout).strip()


def ips() -> list[str]:
    try:
        out = subprocess.run(["hostname", "-I"], capture_output=True, text=True).stdout.split()
    except OSError:
        out = []
    return [i for i in out if "." in i]


def sistema() -> dict:
    mem = {}
    try:
        for linea in Path("/proc/meminfo").read_text().splitlines():
            k, v = linea.split(":", 1)
            mem[k] = int(v.split()[0]) // 1024
    except OSError:
        pass
    try:
        carga = Path("/proc/loadavg").read_text().split()[:3]
    except OSError:
        carga = []
    try:
        arriba = int(float(Path("/proc/uptime").read_text().split()[0]))
    except OSError:
        arriba = 0
    return {
        "equipo": socket.gethostname(), "ips": ips(), "live": Path("/etc/suite/live").exists(),
        "ram_mb": mem.get("MemTotal", 0), "ram_libre_mb": mem.get("MemAvailable", 0),
        "carga": carga, "arriba_s": arriba,
    }


# ------------------------------------------------------------------ servicio HTTP
class Manejador(BaseHTTPRequestHandler):
    server_version = "suite-hud"

    def log_message(self, *args):  # sin ruido en el diario
        pass

    def _json(self, datos, codigo: int = 200):
        b = json.dumps(datos, ensure_ascii=False).encode()
        self.send_response(codigo)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        if self.path.startswith("/api/apps"):
            return self._json([estado(a) for a in apps()])
        if self.path.startswith("/api/sistema"):
            return self._json(sistema())
        if self.path.startswith("/api/registro/"):
            id_ = self.path.rsplit("/", 1)[-1]
            if not app(id_):
                return self._json({"error": "no existe"}, 404)
            r = subprocess.run(["journalctl", "-u", f"suite-app@{id_}.service", "-n", "80", "--no-pager",
                                "-o", "cat"], capture_output=True, text=True)
            return self._json({"texto": r.stdout[-12000:]})
        self._json({"error": "no existe"}, 404)

    def do_POST(self):
        partes = self.path.strip("/").split("/")  # api apps ID accion
        if len(partes) == 4 and partes[:2] == ["api", "apps"] and partes[3] in ("arrancar", "parar", "reiniciar"):
            a = app(partes[2])
            if not a:
                return self._json({"error": "no existe"}, 404)
            accion = {"arrancar": "start", "parar": "stop", "reiniciar": "restart"}[partes[3]]
            ok, msg = systemctl(accion, a["id"])
            return self._json({"ok": ok, "detalle": msg, **estado(a)}, 200 if ok else 500)
        self._json({"error": "no existe"}, 404)


def servir():
    token()
    srv = ThreadingHTTPServer(("127.0.0.1", PUERTO_API), Manejador)
    srv.daemon_threads = True
    srv.serve_forever()


# ------------------------------------------------------------------ nginx
def nginx() -> str:
    auth = "    include /etc/suite/hud-auth*.conf;\n"
    trozos = [f"""# Panel de la red local de la suite (lo genera {AQUI}/hud.py --nginx)
map $http_upgrade $suite_conexion {{
    default upgrade;
    ''      close;
}}

map $upstream_http_content_security_policy $suite_csp {{
    default $upstream_http_content_security_policy;
    "~^(?<antes>.*)frame-ancestors 'none'(?<despues>.*)$" "$antes$despues";
}}

server {{
    listen 80 default_server;
    server_name _;
{auth}    root {AQUI}/web;
    index index.html;
    location / {{ try_files $uri $uri/ /index.html; }}
    location /api/ {{
        proxy_pass http://127.0.0.1:{PUERTO_API};
        proxy_read_timeout 60s;
    }}
    location /docs/ {{
        alias /opt/suite/docs/;
        autoindex on;
        default_type text/plain;
        charset utf-8;
    }}
}}
"""]
    for a in apps(todas=True):
        p = puerto_interno(a)
        if a.get("en_marco"):
            # sigue su política de seguridad, pero deja que el panel la muestre en una pestaña
            csp = ("        proxy_hide_header Content-Security-Policy;\n"
                   "        add_header Content-Security-Policy $suite_csp always;\n")
        else:
            csp = "        proxy_hide_header Content-Security-Policy;\n" if a.get("quitar_csp") else ""
        trozos.append(f"""# {a['nombre']} ({a['tipo']})
server {{
    listen {a['puerto_lan']};
    server_name _;
{auth}    client_max_body_size 0;
    location / {{
        proxy_pass http://127.0.0.1:{p};
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection $suite_conexion;
        # las apps solo aceptan conexiones de este mismo equipo: para ellas, la peticion es local
        proxy_set_header Host 127.0.0.1:{p};
        proxy_set_header Origin http://127.0.0.1:{p};
        proxy_set_header Referer "";
        proxy_buffering off;
        proxy_request_buffering off;
        proxy_read_timeout 1d;
        proxy_send_timeout 1d;
        proxy_hide_header X-Frame-Options;
{csp}        proxy_redirect http://127.0.0.1:{p}/ /;
        error_page 502 504 = @parada;
    }}
    location @parada {{
        default_type text/html;
        return 503 '<!doctype html><meta charset=utf-8><meta http-equiv=refresh content=3><body style="font:16px sans-serif;background:#0f1420;color:#e8ecf4;display:grid;place-items:center;height:100vh;margin:0"><div>{a['nombre']} se está arrancando o está parada. Ábrela desde el panel (puerto 80).</div>';
    }}
}}
""")
    return "\n".join(trozos)


def texto_estado() -> str:
    filas = []
    for a in apps():
        e = estado(a)
        filas.append(f"{a['nombre']:<20} {e['estado']:<11} puerto {a['puerto_lan']}")
    return "\n".join(filas) or "(no hay apps instaladas)"


if __name__ == "__main__":
    arg = sys.argv[1] if len(sys.argv) > 1 else "--estado"
    if arg == "--servir":
        servir()
    elif arg == "--nginx":
        print(nginx())
    elif arg == "--lista":
        for a in apps():
            print(a["id"], json.dumps(a["nombre"], ensure_ascii=False).replace(" ", "_").strip('"'))
    elif arg == "--json":
        print(json.dumps([estado(a) for a in apps()], ensure_ascii=False, indent=1))
    elif arg == "--esperar":
        a = app(sys.argv[2])
        fin = time.time() + float(sys.argv[3] if len(sys.argv) > 3 else 120)
        while a and time.time() < fin and not escucha(puerto_interno(a)):
            time.sleep(1)
        sys.exit(0 if a and escucha(puerto_interno(a)) else 1)
    else:
        print(texto_estado())
