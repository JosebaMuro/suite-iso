#!/usr/bin/env python3
"""Interfaz web de Facturas IA: subir facturas, leerlas con la IA del equipo y bajar el Excel y el CSV de GnuCash.

Es una capa sobre la orden «facturas» (facturas-ia/pc), con su misma carpeta de trabajo. Uso: facturas_web.py PUERTO
"""
import html
import json
import os
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote, urlsplit

CARPETA = Path(os.environ["FACTURAS_CARPETA"])
ORDEN = [sys.executable, "-m", "facturas_ia.cli"] if not os.environ.get("FACTURAS_ORDEN") else [os.environ["FACTURAS_ORDEN"]]
TIPOS = {".pdf", ".jpg", ".jpeg", ".png", ".webp", ".tif", ".tiff"}
LUGARES = {"entrada": "Por leer", "revisar": "A revisar", "procesadas": "Leídas", "salida": "Resultados"}
ACCIONES = {
    "procesar": ["procesar"], "exportar": ["exportar"], "comprobar": ["comprobar"],
    "bajo": ["perfil", "bajo"], "medio": ["perfil", "medio"], "alto": ["perfil", "alto"],
}
LIMITE = 60 << 20
cerrojo = threading.Lock()
trabajo = {"orden": "", "texto": "", "en_marcha": False}


def corre(orden: list[str]) -> None:
    try:
        p = subprocess.Popen([*ORDEN, *orden], cwd=CARPETA, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                             env={**os.environ, "PYTHONUNBUFFERED": "1"})
        for linea in p.stdout:
            trabajo["texto"] = (trabajo["texto"] + linea)[-20000:]
        p.wait()
    except OSError as e:
        trabajo["texto"] += f"Error: {e}\n"
    finally:
        trabajo["en_marcha"] = False


def ficheros(lugar: str) -> list[Path]:
    d = CARPETA / lugar
    return sorted((f for f in d.rglob("*") if f.is_file()), key=lambda f: f.stat().st_mtime, reverse=True) if d.is_dir() else []


def pagina() -> str:
    partes = []
    for lugar, titulo in LUGARES.items():
        fs = ficheros(lugar)
        filas = "".join(f'<li><a href="/f/{quote(str(f.relative_to(CARPETA)))}" download>{html.escape(f.name)}</a></li>' for f in fs[:200])
        partes.append(f"<section><h2>{titulo} <small>{len(fs)}</small></h2><ul>{filas or '<li class=nada>Nada todavía</li>'}</ul></section>")
    return PAGINA.replace("@@LISTAS@@", "".join(partes)).replace("@@CARPETA@@", html.escape(str(CARPETA)))


PAGINA = """<!doctype html><html lang=es><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
<title>Facturas IA</title><style>
:root{--f:#f4f6f5;--p:#fff;--t:#1c2a26;--s:#5d6e68;--l:#d5dfda;--a:#12694f}
@media(prefers-color-scheme:dark){:root{--f:#101715;--p:#18221f;--t:#e5eeea;--s:#9db0a8;--l:#2b3a35;--a:#4cc39a}}
*{box-sizing:border-box}body{margin:0;background:var(--f);color:var(--t);font:16px/1.5 system-ui,sans-serif}
main{max-width:1000px;margin:auto;padding:24px 16px}h1{margin:0;font-size:1.7rem}p{color:var(--s);margin:.3rem 0 1rem}
.zona{border:2px dashed var(--l);border-radius:12px;padding:28px;text-align:center;background:var(--p)}.zona.sobre{border-color:var(--a)}
.fila{display:flex;flex-wrap:wrap;gap:10px;margin:16px 0}button{font:inherit;padding:10px 16px;border-radius:8px;border:1px solid var(--l);background:var(--p);color:var(--t);cursor:pointer}
button.p{background:var(--a);border-color:var(--a);color:var(--f);font-weight:600}button:disabled{opacity:.5}
pre{background:var(--p);border:1px solid var(--l);border-radius:8px;padding:12px;white-space:pre-wrap;max-height:260px;overflow:auto;min-height:3em}
.listas{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:16px}section{background:var(--p);border:1px solid var(--l);border-radius:12px;padding:14px}
h2{font-size:1rem;margin:0 0 8px}small,.nada{color:var(--s)}ul{list-style:none;margin:0;padding:0;max-height:260px;overflow:auto}li{overflow-wrap:anywhere;padding:3px 0}a{color:var(--a)}
</style><main><h1>Facturas IA</h1><p>Lee tus facturas con la IA de este equipo. Nada sale de él. Carpeta: @@CARPETA@@</p>
<div class=zona id=z>Arrastra aquí las facturas (PDF o foto) o <label style="color:var(--a);cursor:pointer;text-decoration:underline">elígelas<input type=file id=i multiple accept=".pdf,image/*" hidden></label></div>
<div class=fila><button class=p data-a=procesar>Leer las facturas</button><button data-a=exportar>Rehacer el Excel y GnuCash</button>
<button data-a=comprobar>Comprobar la IA</button><button data-a=bajo>Equipo modesto</button><button data-a=medio>Gráfica de 8 GB</button><button data-a=alto>Gráfica de 24 GB</button></div>
<pre id=s>Los modelos se descargan en «Inicio normal», apartado Modelos de IA.</pre><div class=listas>@@LISTAS@@</div></main><script>
const s=document.getElementById('s'),z=document.getElementById('z'),H={'X-Facturas':'1'};
async function sube(fs){for(const f of fs){s.textContent='Subiendo '+f.name+'…';const r=await fetch('/subir?n='+encodeURIComponent(f.name),{method:'POST',headers:H,body:f});if(!r.ok){s.textContent=await r.text();return}}location.reload()}
document.getElementById('i').onchange=e=>sube(e.target.files);
z.ondragover=e=>{e.preventDefault();z.classList.add('sobre')};z.ondragleave=()=>z.classList.remove('sobre');z.ondrop=e=>{e.preventDefault();sube(e.dataTransfer.files)};
let antes=false;async function mira(){const e=await(await fetch('/estado')).json();if(e.orden)s.textContent=e.texto||'Trabajando…';document.querySelectorAll('button').forEach(b=>b.disabled=e.en_marcha);
if(antes&&!e.en_marcha){location.reload();return}antes=e.en_marcha;if(antes)setTimeout(mira,1000)}
document.querySelectorAll('button').forEach(b=>b.onclick=async()=>{await fetch('/hacer/'+b.dataset.a,{method:'POST',headers:H});mira()});mira();</script>"""


class Manejador(BaseHTTPRequestHandler):
    def log_message(self, *_a):
        pass

    def envia(self, codigo: int, cuerpo: bytes, tipo: str, extra: dict | None = None) -> None:
        self.send_response(codigo)
        for k, v in {"Content-Type": tipo, "Content-Length": str(len(cuerpo)), "Cache-Control": "no-store", **(extra or {})}.items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(cuerpo)

    def error(self, codigo: int, texto: str) -> None:
        self.envia(codigo, texto.encode(), "text/plain; charset=utf-8")

    def do_GET(self):
        ruta = urlsplit(self.path).path
        if ruta == "/":
            return self.envia(200, pagina().encode(), "text/html; charset=utf-8")
        if ruta == "/estado":
            return self.envia(200, json.dumps(trabajo).encode(), "application/json")
        if ruta.startswith("/f/"):
            f = (CARPETA / unquote(ruta[3:])).resolve()
            if f.is_file() and any(f.is_relative_to((CARPETA / x).resolve()) for x in LUGARES):
                return self.envia(200, f.read_bytes(), "application/octet-stream",
                                  {"Content-Disposition": "attachment; filename*=UTF-8''" + quote(f.name)})
        return self.error(404, "No existe")

    def do_POST(self):
        u = urlsplit(self.path)
        # una página de otra web no puede poner esta cabecera sin permiso: evita órdenes ajenas
        if self.headers.get("X-Facturas") != "1":
            return self.error(403, "Petición no permitida")
        if u.path == "/subir":
            nombre = Path(parse_qs(u.query).get("n", [""])[0].replace("\\", "/")).name
            largo = int(self.headers.get("Content-Length") or 0)
            if Path(nombre).suffix.lower() not in TIPOS:
                return self.error(415, f"{nombre}: solo PDF o imágenes")
            if not 0 < largo <= LIMITE:
                return self.error(413, f"{nombre}: vacío o de más de 60 MB")
            datos = self.rfile.read(largo)
            destino, n = CARPETA / "entrada" / nombre, 1
            while destino.exists():
                destino, n = CARPETA / "entrada" / f"{Path(nombre).stem}-{n}{Path(nombre).suffix}", n + 1
            destino.write_bytes(datos)
            return self.envia(200, b"{}", "application/json")
        if u.path.startswith("/hacer/") and (o := ACCIONES.get(u.path[7:])):
            with cerrojo:
                if not trabajo["en_marcha"]:
                    trabajo.update(orden=u.path[7:], texto="", en_marcha=True)
                    threading.Thread(target=corre, args=(o,), daemon=True).start()
            return self.envia(200, b"{}", "application/json")
        return self.error(404, "No existe")


if __name__ == "__main__":
    CARPETA.mkdir(parents=True, exist_ok=True)
    if not (CARPETA / "config.toml").exists():
        subprocess.run([*ORDEN, "iniciar"], cwd=CARPETA, capture_output=True)
    for x in LUGARES:
        (CARPETA / x).mkdir(exist_ok=True)
    ThreadingHTTPServer(("127.0.0.1", int(sys.argv[1])), Manejador).serve_forever()
