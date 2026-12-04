"""CLI de CodeForge.

  python -m codeforge run "crea una API REST de tareas con FastAPI y tests"
  python -m codeforge run "arregla el bug de esta captura" --image error.png
  python -m codeforge chat                 # sesión interactiva (varias tareas, misma memoria)
  python -m codeforge tools                # catálogo de herramientas (integradas + plugins)
  python -m codeforge memory               # lecciones, skills y fiabilidad de herramientas
  python -m codeforge doctor               # comprueba dependencias y modelo
  python -m codeforge resume <checkpoint>  # reanuda una tarea interrumpida
  python -m codeforge sandbox shell        # shell dentro del contenedor PyBox
  python -m codeforge webui --open         # interfaz web en http://127.0.0.1:7860
"""
from __future__ import annotations

import argparse
import json
import os
import importlib
import shutil
import subprocess
import sys
import time
from pathlib import Path

from codeforge.config import Config

COLORS = {"plan": "36", "act": "33", "ok": "32", "fail": "31", "verify": "35", "reflect": "34", "dim": "90"}


def c(text: str, kind: str) -> str:
    if not sys.stdout.isatty():
        return text
    return f"\033[{COLORS.get(kind, '0')}m{text}\033[0m"


def printer(kind: str, data: dict) -> None:
    if kind == "recall":
        print(c(f"🧠 Memoria: {data['lessons']} lecciones, {data['skills']} procedimientos relevantes", "dim"))
    elif kind == "plan":
        print(c("\n📋 PLAN", "plan"))
        for i, st in enumerate(data.get("steps", []), 1):
            print(c(f"  {i}. {st}", "plan"))
    elif kind == "act":
        print(c(f"\n💭 {data.get('thought', '')[:400]}", "dim"))
        args = str(data.get("args", {}))
        print(c(f"⚙  {data.get('action')} {args[:300]}{'…' if len(args) > 300 else ''}", "act"))
    elif kind == "observe":
        first = data["result"].strip().splitlines()[:6]
        print(c(("  ✓ " if data["ok"] else "  ✗ ") + "\n    ".join(first)[:700], "ok" if data["ok"] else "fail"))
    elif kind == "verify":
        ev = "; ".join(data.get("evidence") or [])
        print(c("\n🔎 Verificación: " + (f"superada ({ev})" if data["ok"] else data["feedback"][:500]), "verify"))
    elif kind == "stuck":
        print(c(f"\n🔁 Bucle detectado: {data['message'][:300]}", "fail"))
    elif kind == "commit":
        print(c(f"📦 Commit git: codeforge: {data['message']}", "dim"))
    elif kind == "reflect":
        print(c(f"\n📚 Aprendido: {len(data.get('lessons', []))} lecciones"
                + (f", skill «{data['skill']['name']}»" if data.get("skill") else ""), "reflect"))


def build(args) -> "tuple":
    from codeforge.agent import Agent, Context
    from codeforge.llm import build_llm

    overrides: dict = {}
    if getattr(args, "yes", False):
        overrides.setdefault("safety", {})["mode"] = "auto"
    if getattr(args, "safe", False):
        overrides.setdefault("safety", {})["mode"] = "safe"
    if getattr(args, "workspace", None):
        overrides["workspace"] = {"root": args.workspace}
    cfg = Config.load(args.config, overrides)
    llm = build_llm(cfg, cfg.home)
    ask = None if getattr(args, "unattended", False) else (lambda q: input(f"\n❓ {q}\n> "))
    ctx = Context(cfg, llm, ask=ask)
    return Agent(ctx, on_event=printer), ctx


def _build_or_explain(args):
    try:
        return build(args)
    except Exception as e:  # noqa: BLE001
        print(c(f"✗ No se pudo iniciar CodeForge: {e}", "fail"))
        print(c("  Ejecuta `codeforge doctor` para ver qué falta (o `codeforge setup` para reinstalar el modelo).", "dim"))
        return None, None


def cmd_run(args) -> int:
    agent, ctx = _build_or_explain(args)
    if agent is None:
        return 1
    try:
        st = agent.run(args.goal, images=args.image or [], resume=Path(args.resume) if args.resume else None)
    except KeyboardInterrupt:
        print(c("\n⏸  Interrumpido. Reanuda con: codeforge resume <checkpoint>", "fail"))
        return 130
    except Exception as e:  # noqa: BLE001
        print(c(f"\n✗ Error: {e}\n  Diagnóstico: codeforge doctor · log del modelo: data/llama-server.log", "fail"))
        return 1
    finally:
        ctx.close()
    print(c(f"\n══ Estado: {st['status']} · {st['step']} pasos ══", "ok" if st["status"] == "done" else "fail"))
    print(st.get("answer") or st.get("summary", ""))
    print(c(f"Checkpoint: {st['checkpoint']}", "dim"))
    return 0 if st["status"] == "done" else 1


def cmd_chat(args) -> int:
    agent, ctx = _build_or_explain(args)
    if agent is None:
        return 1
    print("CodeForge interactivo. Escribe una tarea (/img ruta para adjuntar imagen, /salir para terminar).")
    images: list[str] = []
    try:
        while True:
            goal = input(c("\ntú › ", "plan")).strip()
            if not goal:
                continue
            if goal in ("/salir", "/exit", "/quit"):
                break
            if goal.startswith("/img "):
                images.append(goal[5:].strip())
                print(f"Imagen adjunta ({len(images)})")
                continue
            try:
                st = agent.run(goal, images=images)
                images = []
                print(c(f"\n══ {st['status']} ══\n", "ok" if st["status"] == "done" else "fail") + (st.get("answer") or ""))
            except KeyboardInterrupt:
                print(c("\n⏸  Tarea interrumpida", "fail"))
    finally:
        ctx.close()
    return 0


def cmd_tools(args) -> int:
    from codeforge.tools.base import ToolRegistry

    cfg = Config.load(args.config)
    reg = ToolRegistry(cfg.resolve(cfg.get_path("tools.user_dir"))).load_all()
    print(reg.catalog())
    for f, e in reg.load_errors.items():
        print(c(f"[error de carga] {f}: {e.splitlines()[-1]}", "fail"))
    return 0


def cmd_memory(args) -> int:
    from codeforge.llm import hash_embedding
    from codeforge.memory import Memory

    cfg = Config.load(args.config)
    m = Memory(cfg.resolve(cfg.get_path("memory.db")), hash_embedding)
    rows = m._exec("SELECT text, score, uses FROM lessons ORDER BY score DESC LIMIT 30").fetchall()
    print(c("Lecciones (mejor puntuadas):", "plan"))
    for t, sc, u in rows:
        print(f"  [{sc:+.1f} · {u} usos] {t}")
    print(c("\nSkills:", "plan"))
    for n, d, ok, ko in m._exec("SELECT name, description, successes, failures FROM skills").fetchall():
        print(f"  {n} ({ok}✓/{ko}✗): {d}")
    print(c("\nFiabilidad de herramientas:", "plan"))
    for t, st in sorted(m.tool_stats().items()):
        print(f"  {t:<20} {st['ok']}✓ {st['fail']}✗ {st['avg_s']}s")
    print(c("\nÚltimas tareas:", "plan"))
    for e in m.recent_episodes(10):
        print(f"  [{e['status']}] {e['goal'][:80]}")
    return 0


def cmd_models(args) -> int:
    from codeforge.models import KINDS, ROLES, ModelManager, restart_llm

    cfg = Config.load(args.config)
    cfg_path = Path(args.config) if args.config else cfg.home / "config.yaml"
    mm = ModelManager(cfg, cfg_path)
    a, rest = args.action, args.args
    if a in ("lista", "list"):
        models = mm.scan()
        for kind in KINDS:
            rows = [m for m in models if m["kind"] == kind and (not rest or rest[0] == kind)]
            if rows:
                print(c(f"{KINDS[kind]} ({len(rows)})", "plan"))
            for m in rows:
                det = " · ".join(x for x in (m["family"], m["params"], m["quant"], m["size_h"]) if x)
                act = c(f"  ★ {', '.join(m['active'])}", "ok") if m["active"] else ""
                print(f"  {m['path']}  {c(det, 'dim')}{act}")
        s = mm.summary(models)
        print(c(f"\n{s['count']} modelos · {s['size_h']} · libre {s['free_h']} · carpetas: "
                f"{', '.join(f['path'] for f in s['folders'])}", "dim"))
    elif a in ("activos", "active"):
        for role, v in mm.active().items():
            if v:
                print(f"  {role:<18} {v}")
    elif a in ("activar", "activate"):
        r = mm.activate(rest[0], rest[1] if len(rest) > 1 else None, float(rest[2]) if len(rest) > 2 else 1.0)
        print(c(f"✓ {r['path']} activo como {r['role']}", "ok") + "".join(f"\n  {n}" for n in r["notes"]))
        if r["restart"]:
            print(c("  se aplicará al arrancar llama-server (codeforge modelos aplicar)", "dim"))
    elif a in ("desactivar", "deactivate"):
        mm.deactivate(rest[0], rest[1] if len(rest) > 1 else None)
        print(c(f"✓ {rest[0]} desactivado", "ok"))
    elif a in ("tipo", "kind"):
        mm.set_meta(rest[0], kind=rest[1])
        print(c(f"✓ {rest[0]} marcado como {rest[1]}", "ok"))
    elif a in ("descargar", "download"):
        if rest and rest[0].startswith(("http://", "https://")):
            job = mm.download(url=rest[0], kind=rest[1] if len(rest) > 1 else "", background=False)
        elif len(rest) >= 2:
            job = mm.download(repo=rest[0], filename=rest[1], kind=rest[2] if len(rest) > 2 else "", background=False)
        else:
            for f in mm.hf_files(rest[0]):
                print(f"  {f['name']}  {c(f['size_h'], 'dim')}")
            return 0
        print(c(f"✓ descargado en {job['dest']}", "ok"))
    elif a in ("buscar", "search"):
        for r in mm.hf_search(" ".join(rest)):
            print(f"  {r['repo']}  " + c(f"⬇ {r['downloads']}", "dim"))
    elif a in ("importar", "import"):
        print(c(f"✓ importado en {mm.import_file(rest[0], rest[1] if len(rest) > 1 else None)['path']}", "ok"))
    elif a in ("carpeta", "folder"):
        print(c("✓ carpetas: " + ", ".join(mm.add_folder(rest[0])["folders"]), "ok"))
    elif a in ("borrar", "delete"):
        print(c(f"✓ borrado ({mm.delete(rest[0])['freed']} liberados)", "ok"))
    elif a in ("aplicar", "apply"):
        r = restart_llm(cfg)
        print(c(f"✓ llama-server parado ({r['stopped']}); el próximo uso lo arranca con los modelos activos", "ok"))
    elif a in ("imagen", "image"):
        out = Path(args.out or f"imagen-{int(time.time())}.png").resolve()
        from codeforge.webui.server import _prompt_llm

        r = mm.generate_image(" ".join(rest), out, llm=_prompt_llm(cfg))
        if r.get("prompt_en"):
            print(c(f"· prompt en inglés: {r['prompt_en']}", "dim"))
        print(c(f"✓ {r['image']} ({r['seconds']} s)", "ok"))
    else:
        print("Acciones: lista [tipo] | activos | activar RUTA [papel] [peso] | desactivar PAPEL [RUTA] | "
              "tipo RUTA TIPO | buscar TEXTO | descargar REPO [FICHERO] [tipo] | descargar URL [tipo] | "
              "importar RUTA [tipo] | carpeta RUTA | borrar RUTA | aplicar | imagen PROMPT [--out f.png]")
        print("Tipos: " + ", ".join(KINDS) + "\nPapeles: " + ", ".join(ROLES))
    return 0


def cmd_doctor(args) -> int:
    cfg = Config.load(args.config)
    print(f"Config: {cfg.home} · backend={cfg.get_path('llm.backend')}")
    for mod, why in [("requests", "obligatorio"), ("yaml", "config"), ("llama_cpp", "backend inproc"),
                     ("psutil", "procesos/sistema"), ("mss", "capturas"), ("pyautogui", "ratón/teclado"),
                     ("PIL", "imágenes/visión"), ("bs4", "lectura web"), ("playwright", "navegador"),
                     ("pyperclip", "portapapeles"), ("pytest", "tests")]:
        try:
            importlib.import_module(mod)
            print(c(f"  ✓ {mod:<11} {why}", "ok"))
        except Exception:
            print(c(f"  ✗ {mod:<11} {why}", "fail"))
    print(c(f"  {'✓' if shutil.which('git') else '·'} git", "ok" if shutil.which("git") else "dim"))
    model = cfg.resolve(cfg.get_path("llm.model_path"))
    print(c(f"  {'✓' if model.exists() else '✗'} modelo {model}", "ok" if model.exists() else "fail"))
    if cfg.get_path("llm.mmproj_path"):
        mm = cfg.resolve(cfg.get_path("llm.mmproj_path"))
        print(c(f"  {'✓' if mm.exists() else '✗'} visión {mm.name}", "ok" if mm.exists() else "fail"))
    if cfg.get_path("llm.backend") == "server":
        from codeforge.llm import ServerLLM

        srv = ServerLLM(cfg["llm"], cfg.home)
        exe = srv.find_binary()
        print(c(f"  {'✓' if exe else '✗'} llama-server {exe or '(no encontrado: codeforge setup --llama)'}",
                "ok" if exe else "fail"))
        print(c(f"  · servidor {'en marcha' if srv.healthy() else 'se arrancará al usarlo'} ({srv.url})", "dim"))
    _print_sandbox(cfg)
    try:
        from codeforge import drivers
        from codeforge.hardware import detect, recommend

        hw = detect()
        rec = recommend(hw)
        print(c(f"  · aceleración recomendada: {rec['backend']} ({'; '.join(rec['reasons'])})", "dim"))
        for f in drivers.check(hw):
            if f.status in ("update", "missing"):
                print(c(f"  ↑ driver {f.vendor}: {f.message} → codeforge drivers --install", "fail"))
    except Exception as e:  # noqa: BLE001
        print(c(f"  ! hardware: {e}", "fail"))
    return 0


def _make_sandbox(cfg):
    from codeforge.sandbox import Sandbox

    return Sandbox(cfg["sandbox"], cfg.resolve(cfg.get_path("workspace.root")),
                   cfg.resolve(cfg.get_path("sandbox.state_dir")))


def _print_sandbox(cfg) -> None:
    try:
        d = _make_sandbox(cfg).describe()
    except Exception as e:  # noqa: BLE001
        print(c(f"  ✗ sandbox: {e}", "fail"))
        return
    ok = d["backend"] != "local"
    print(c(f"  {'✓' if ok else '!'} sandbox PyBox: {d['backend']}", "ok" if ok else "fail"))
    for f in d["features"]:
        print(c(f"      · {f}", "dim"))
    if d["probe_error"]:
        print(c(f"      motivo: {d['probe_error']}", "fail"))


def cmd_hardware(args) -> int:
    from codeforge.hardware import detect, recommend, report

    hw = detect()
    if args.json:
        print(json.dumps({"hardware": hw.to_dict(), "recommendation": recommend(hw)}, indent=1, ensure_ascii=False))
    else:
        print(report(hw))
    return 0


def cmd_drivers(args) -> int:
    from codeforge import drivers

    drivers.print_check()
    if args.install:
        print()
        return drivers.install(dry_run=args.dry_run)
    return 0


def cmd_setup(args) -> int:
    from codeforge.provision import setup

    cfg_path = Path(args.config) if args.config else Path(os.environ.get("CODEFORGE_CONFIG", "config.yaml"))
    root = cfg_path.resolve().parent
    if args.browser:
        env = dict(os.environ, PLAYWRIGHT_BROWSERS_PATH=str(root / "data" / "browsers"))
        return subprocess.run([sys.executable, "-m", "playwright", "install", "chromium"], env=env).returncode
    everything = not (args.llama or args.model)
    r = setup(root, llama=args.llama or everything, model=args.model or everything, local_bin=args.llama_bin,
              model_file=args.model_file, mmproj_file=args.mmproj_file, repo=args.repo, quant=args.quant,
              variant=args.variant, test=not args.no_test)
    for w in r["warnings"]:
        print(c(f"⚠ {w}", "fail"))
    return 0 if not r["warnings"] else 2


def cmd_sandbox(args) -> int:
    cmd = list(args.command)
    while cmd and cmd[0] in ("--network", "--"):  # opciones escritas después de la acción
        args.network = args.network or cmd.pop(0) == "--network"
    args.command = cmd
    cfg = Config.load(args.config)
    sb = _make_sandbox(cfg)
    if args.action == "status":
        _print_sandbox(cfg)
        return 0
    if args.action == "setup":
        print("Preparando el entorno Python del contenedor…")
        print("Entorno:", sb.ensure_env(force=True))
        return 0
    if args.action == "shell":
        print(c(f"Shell en PyBox ({sb.backend}) · workspace {sb.workspace} · red: "
                f"{'sí' if args.network else 'no'} · exit para salir", "dim"))
        return sb.shell(network=args.network)
    r = sb.run(" ".join(args.command), network=args.network, timeout=args.timeout)
    sys.stdout.write(r["stdout"])
    sys.stderr.write(r["stderr"])
    return r["returncode"]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="codeforge", description="Programador autónomo 100 % local (llama.cpp)")
    ap.add_argument("--config", default=None, help="ruta a config.yaml")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def common(p):
        p.add_argument("--workspace", help="directorio de trabajo")
        p.add_argument("--yes", action="store_true", help="permitir acciones en el anfitrión sin preguntar")
        p.add_argument("--safe", action="store_true", help="prohibir acciones en el anfitrión")
        p.add_argument("--unattended", action="store_true", help="no hacer preguntas al usuario")

    r = sub.add_parser("run", help="ejecuta una tarea")
    r.add_argument("goal")
    r.add_argument("--image", action="append", help="imagen de referencia (repetible)")
    r.add_argument("--resume", help=argparse.SUPPRESS)
    common(r)
    rs = sub.add_parser("resume", help="reanuda una tarea desde un checkpoint")
    rs.add_argument("resume")
    common(rs)
    ch = sub.add_parser("chat", help="sesión interactiva")
    common(ch)
    sub.add_parser("tools", help="lista herramientas")
    sub.add_parser("memory", help="muestra lo aprendido")
    sub.add_parser("doctor", help="diagnóstico del entorno")
    hwp = sub.add_parser("hardware", help="hardware detectado y ajustes recomendados")
    hwp.add_argument("--json", action="store_true")
    dr = sub.add_parser("drivers", help="comprobar drivers de GPU; --install para instalarlos desde la fuente oficial")
    dr.add_argument("--install", action="store_true", help="instalar/actualizar (pide administrador una vez)")
    dr.add_argument("--dry-run", action="store_true", help="mostrar qué haría sin cambiar nada")
    st = sub.add_parser("setup", help="(re)instalar llama.cpp y el modelo adecuados a tu hardware")
    st.add_argument("--llama", action="store_true", help="solo llama.cpp")
    st.add_argument("--model", action="store_true", help="solo el modelo")
    st.add_argument("--variant", choices=["cuda", "vulkan", "metal", "cpu"], help="forzar variante de llama.cpp")
    st.add_argument("--repo", help="repositorio GGUF de Hugging Face")
    st.add_argument("--quant", help="cuantización (Q4_K_M, Q5_K_M, Q8_0…)")
    st.add_argument("--model-file", help="usar un .gguf local (instalación sin conexión)")
    st.add_argument("--mmproj-file", help="proyector de visión local")
    st.add_argument("--llama-bin", help="carpeta con llama-server ya descargado/compilado")
    st.add_argument("--no-test", action="store_true", help="no probar el modelo al terminar")
    st.add_argument("--browser", action="store_true", help="(re)instalar Chromium para la herramienta browser")
    sb = sub.add_parser("sandbox", help="contenedor PyBox: status | setup | shell | exec <cmd>")
    sb.add_argument("action", choices=["status", "setup", "shell", "exec"])
    sb.add_argument("command", nargs=argparse.REMAINDER)
    sb.add_argument("--network", action="store_true", help="permitir red dentro del contenedor")
    sb.add_argument("--timeout", type=int, default=600)
    md = sub.add_parser("modelos", aliases=["models"], help="gestor de modelos: lista | activar | descargar | … (ayuda)")
    md.add_argument("action", nargs="?", default="lista")
    md.add_argument("args", nargs="*")
    md.add_argument("--out", help="fichero de salida para «imagen»")
    w = sub.add_parser("webui", help="interfaz web de uso y configuración")
    w.add_argument("--host", default="127.0.0.1")
    w.add_argument("--port", type=int, default=7860)
    w.add_argument("--token", help="token de acceso (recomendado con --host 0.0.0.0)")
    w.add_argument("--open", action="store_true", help="abrir el navegador")

    args = ap.parse_args(argv)
    if args.cmd == "webui":
        from codeforge.webui.server import serve

        if args.open:
            import threading
            import webbrowser

            url = f"http://127.0.0.1:{args.port}" + (f"/?token={args.token}" if args.token else "")
            opener = shutil.which("termux-open-url")  # Android (Termux)
            threading.Timer(1.0, lambda: subprocess.run([opener, url]) if opener else webbrowser.open(url)).start()
        serve(args.config, args.host, args.port, args.token)
        return 0
    if args.cmd == "resume":
        args.goal, args.image = "", []
        return cmd_run(args)
    return {"run": cmd_run, "chat": cmd_chat, "tools": cmd_tools, "sandbox": cmd_sandbox,
            "hardware": cmd_hardware, "drivers": cmd_drivers, "setup": cmd_setup,
            "memory": cmd_memory, "doctor": cmd_doctor, "modelos": cmd_models, "models": cmd_models}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
