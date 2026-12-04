"""Capa LLM sobre llama.cpp.

Backends:
  * ServerLLM  -> llama-server (API compatible OpenAI). Soporta visión (--mmproj),
                  salida JSON forzada por esquema (gramática GBNF generada por llama.cpp)
                  y embeddings (/embedding). Puede arrancar el binario automáticamente.
  * InprocLLM  -> llama-cpp-python en el mismo proceso.
  * MockLLM    -> respuestas guionizadas para pruebas.
"""
from __future__ import annotations

import atexit
import base64
import hashlib
import json
import math
import mimetypes
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Callable, Iterable

from codeforge import placement

Message = dict[str, Any]


# ----------------------------------------------------------------- utilidades
def image_to_data_uri(path: str | Path) -> str:
    p = Path(path)
    mime = mimetypes.guess_type(p.name)[0] or "image/png"
    return f"data:{mime};base64," + base64.b64encode(p.read_bytes()).decode()


def user_message(text: str, images: Iterable[str | Path] = ()) -> Message:
    imgs = list(images)
    if not imgs:
        return {"role": "user", "content": text}
    parts: list[dict] = [{"type": "text", "text": text}]
    for im in imgs:
        parts.append({"type": "image_url", "image_url": {"url": image_to_data_uri(im)}})
    return {"role": "user", "content": parts}


def extract_json(text: str) -> Any:
    """Extrae el primer objeto JSON válido de un texto (tolerante a ```json ...```)."""
    text = text.strip()
    try:
        return json.loads(text)
    except Exception:
        pass
    m = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.S)
    if m:
        try:
            return json.loads(m.group(1))
        except Exception:
            pass
    depth, start = 0, None
    for i, ch in enumerate(text):
        if ch == "{":
            if depth == 0:
                start = i
            depth += 1
        elif ch == "}" and depth:
            depth -= 1
            if depth == 0 and start is not None:
                try:
                    return json.loads(text[start : i + 1])
                except Exception:
                    start = None
    raise ValueError("No se encontró JSON válido en la respuesta del modelo")


def hash_embedding(text: str, dim: int = 384) -> list[float]:
    """Embedding de respaldo (bag-of-ngrams con hashing) cuando no hay modelo de embeddings."""
    vec = [0.0] * dim
    tokens = re.findall(r"\w+", text.lower())
    grams = tokens + [a + "_" + b for a, b in zip(tokens, tokens[1:])]
    for g in grams:
        h = int(hashlib.md5(g.encode()).hexdigest(), 16)
        vec[h % dim] += 1.0 if (h >> 8) & 1 else -1.0
    n = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / n for v in vec]


class ContextOverflowError(RuntimeError):
    """La petición no cabe en el contexto del modelo (n_ctx)."""


# ----------------------------------------------------------------- base
class BaseLLM:
    supports_vision = False

    def chat(self, messages: list[Message], *, schema: dict | None = None,
             temperature: float | None = None, max_tokens: int | None = None) -> str:
        raise NotImplementedError

    def chat_json(self, messages: list[Message], schema: dict | None = None, retries: int = 2) -> dict:
        last_err: Exception | None = None
        msgs = list(messages)
        for attempt in range(retries + 1):
            try:
                raw = self.chat(msgs, schema=schema)
            except ContextOverflowError:
                raise  # repetir la misma petición no sirve: quien llama debe acortarla
            except Exception as e:  # noqa: BLE001 - p.ej. respuesta truncada que el servidor no puede analizar
                last_err = e
                time.sleep(0.5 * (attempt + 1))
                continue
            try:
                data = extract_json(raw)
                if isinstance(data, dict):
                    return data
                raise ValueError("La respuesta JSON no es un objeto")
            except Exception as e:  # pide corrección al modelo
                last_err = e
                msgs = msgs + [
                    {"role": "assistant", "content": raw},
                    {"role": "user", "content": f"Respuesta inválida ({e}). Devuelve SOLO un objeto JSON válido."},
                ]
        raise RuntimeError(f"El modelo no devolvió JSON válido: {last_err}")

    def embed(self, text: str) -> list[float]:
        return hash_embedding(text)


# ----------------------------------------------------------------- llama-server
LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1", "[::1]", "0.0.0.0"}


def check_local(url: str, cfg: dict) -> None:
    """Garantía de inferencia 100 % local: el modelo tiene que estar en esta máquina, salvo que se
    permita a propósito un servidor de la red de casa con ``llm.allow_remote: true``."""
    from urllib.parse import urlparse

    host = (urlparse(url).hostname or "").lower()
    if host in LOCAL_HOSTS or cfg.get("allow_remote"):
        return
    raise RuntimeError(f"llm.server_url apunta a otra máquina ({host}). CodeForge solo usa modelos locales; "
                       "si es un llama-server tuyo en tu red, pon llm.allow_remote: true en config.yaml")


def requests_session():
    import requests

    s = requests.Session()
    s.trust_env = False
    return s


class ServerLLM(BaseLLM):
    def __init__(self, cfg: dict, home: Path | None = None):
        import requests  # noqa: F401  (comprobación temprana)

        self.cfg = cfg
        self.url = cfg["server_url"].rstrip("/")
        check_local(self.url, cfg)
        # sesión que ignora HTTP(S)_PROXY del sistema: llama-server está en esta máquina y un proxy
        # corporativo no debe ver (ni romper) las peticiones al modelo
        self._http = requests_session()
        self.timeout = cfg.get("timeout", 600)
        self.home = home or Path.cwd()
        self.proc: subprocess.Popen | None = None
        self.supports_vision = bool(cfg.get("mmproj_path"))
        self._embed_ok: bool | None = None
        # modelo de embeddings propio: segundo llama-server --embeddings en el puerto siguiente
        self.embed_proc: subprocess.Popen | None = None
        self.embed_url = ""
        self._embed_target: str | None = None
        if cfg.get("embed_model_path"):
            base, port = self.url.rsplit(":", 1)
            self.embed_url = (cfg.get("embed_server_url") or f"{base}:{int(port.split('/')[0]) + 1}").rstrip("/")

    # -- gestión del proceso llama-server
    def healthy(self, url: str | None = None) -> bool:
        import requests

        try:
            return self._http.get((url or self.url) + "/health", timeout=3).status_code == 200
        except Exception:
            return False

    def find_binary(self, binary: str | None = None) -> str | None:
        """Prioridad: argumento → llm.server_bin → <carpeta portable>/bin → PATH."""
        exe_name = "llama-server.exe" if os.name == "nt" else "llama-server"
        cands = [binary, self.cfg.get("server_bin") and str(self._abs(self.cfg["server_bin"])),
                 str(self.home / "bin" / exe_name), shutil.which("llama-server")]
        return next((c for c in cands if c and os.path.isfile(c)), None)

    def ensure_running(self, binary: str | None = None, wait: int = 300) -> None:
        if not self.healthy():
            exe = self.find_binary(binary)
            if not exe:
                raise RuntimeError("No se encontró llama-server. Ejecuta: codeforge setup --llama")
            model = self._abs(self.cfg["model_path"])
            if not model.exists():
                raise RuntimeError(f"No existe el modelo {model}. Ejecuta: codeforge setup --model")
            cmd = [exe, "-m", str(model), "--host", "127.0.0.1", "--port", self._port(self.url),
                   "-c", str(self.cfg.get("n_ctx", 16384)), "--jinja"] + placement.llama_args(self.cfg)
            if self.cfg.get("threads"):
                cmd += ["-t", str(self.cfg["threads"])]
            if self.cfg.get("mmproj_path"):
                cmd += ["--mmproj", str(self._abs(self.cfg["mmproj_path"]))]
            for lora in self.cfg.get("lora_paths") or []:  # adaptadores LoRA del modelo de lenguaje
                cmd += ["--lora", str(self._abs(lora))]
            cmd += [str(a) for a in self.cfg.get("extra_args") or []]  # p. ej. los que fija la app Android
            self.proc = self._spawn(cmd, "llama-server.log", self.url, wait)
            atexit.register(self.close)
        if self.embed_url and not self.healthy(self.embed_url):
            emb = self._abs(self.cfg["embed_model_path"])
            exe = self.find_binary(binary)
            if emb.exists() and exe:  # si falla, embed() usa el servidor principal o el respaldo
                try:
                    self.embed_proc = self._spawn([exe, "-m", str(emb), "--host", "127.0.0.1", "--port",
                                                   self._port(self.embed_url), "--embeddings", "-ngl",
                                                   placement.embed_ngl(self.cfg), "-c", "8192", "-ub", "8192"]
                                                  + (["-t", str(self.cfg["threads"])] if self.cfg.get("threads") else []),
                                                  "llama-embed.log", self.embed_url, 180)
                except Exception:  # noqa: BLE001
                    self.embed_proc = None

    @staticmethod
    def _port(url: str) -> str:
        return url.rsplit(":", 1)[-1].split("/")[0]

    def _spawn(self, cmd: list[str], log_name: str, url: str, wait: int) -> subprocess.Popen:
        env = dict(os.environ)
        bindir = os.path.dirname(cmd[0])
        if sys.platform.startswith("linux"):
            env["LD_LIBRARY_PATH"] = bindir + os.pathsep + env.get("LD_LIBRARY_PATH", "")
        elif sys.platform == "darwin":
            env["DYLD_LIBRARY_PATH"] = bindir + os.pathsep + env.get("DYLD_LIBRARY_PATH", "")
        log_path = self.home / "data" / log_name
        log_path.parent.mkdir(parents=True, exist_ok=True)
        log = open(log_path, "ab")
        proc = subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT, env=env, cwd=bindir)
        t0 = time.time()
        while time.time() - t0 < wait:
            if self.healthy(url):
                return proc
            if proc.poll() is not None:
                tail = log_path.read_text(encoding="utf-8", errors="replace")[-1500:]
                raise RuntimeError(f"llama-server terminó al arrancar. Últimas líneas de {log_path}:\n{tail}")
            time.sleep(1)
        proc.terminate()
        raise TimeoutError("llama-server no respondió a tiempo")

    def _abs(self, p: str) -> Path:
        pp = Path(p)
        return pp if pp.is_absolute() else (self.home / pp)

    def chat(self, messages, *, schema=None, temperature=None, max_tokens=None) -> str:
        import requests

        body: dict[str, Any] = {
            "messages": messages,
            "temperature": self.cfg.get("temperature", 0.2) if temperature is None else temperature,
            "max_tokens": max_tokens or self.cfg.get("max_tokens", 2048),
            "stream": False,
        }
        if schema is not None:
            body["response_format"] = {"type": "json_object", "schema": schema}
        r = self._http.post(self.url + "/v1/chat/completions", json=body, timeout=self.timeout)
        if r.status_code == 400 and "context" in r.text and "exceed" in r.text:
            raise ContextOverflowError(r.text[:300])
        r.raise_for_status()
        return r.json()["choices"][0]["message"]["content"] or ""

    def embed(self, text: str) -> list[float]:
        import requests

        if self._embed_ok is False:
            return hash_embedding(text)
        try:
            if self._embed_target is None:  # se decide una vez: servidor de embeddings propio o el principal
                self._embed_target = self.embed_url if self.embed_url and self.healthy(self.embed_url) else self.url
            r = self._http.post(self._embed_target + "/embedding", json={"content": text[:8000]}, timeout=60)
            r.raise_for_status()
            data = r.json()
            emb = data[0]["embedding"] if isinstance(data, list) else data["embedding"]
            if emb and isinstance(emb[0], list):  # pooling none -> media
                emb = [sum(c) / len(emb) for c in zip(*emb)]
            self._embed_ok = True
            return emb
        except Exception:
            self._embed_ok = False  # servidor sin --embeddings: respaldo
            return hash_embedding(text)

    def count_tokens(self, text: str) -> int:
        """Tokens exactos según el tokenizador del modelo (endpoint /tokenize de llama-server)."""
        import requests

        r = self._http.post(self.url + "/tokenize", json={"content": text}, timeout=30)
        r.raise_for_status()
        return len(r.json()["tokens"])

    def close(self):
        for p in (self.proc, self.embed_proc):
            if p and p.poll() is None:
                p.terminate()


# ----------------------------------------------------------------- llama-cpp-python
class InprocLLM(BaseLLM):
    def __init__(self, cfg: dict, home: Path | None = None):
        from llama_cpp import Llama  # type: ignore

        home = home or Path.cwd()
        absp = lambda p: str(p if Path(p).is_absolute() else home / p)  # noqa: E731
        self.cfg = cfg
        handler = None
        if cfg.get("mmproj_path"):
            try:
                from llama_cpp.llama_chat_format import Qwen25VLChatHandler as H  # type: ignore
            except Exception:
                from llama_cpp.llama_chat_format import Llava15ChatHandler as H  # type: ignore
            handler = H(clip_model_path=absp(cfg["mmproj_path"]))
            self.supports_vision = True
        loras = cfg.get("lora_paths") or []
        self.llm = Llama(model_path=absp(cfg["model_path"]), n_ctx=cfg.get("n_ctx", 16384),
                         n_gpu_layers=cfg.get("n_gpu_layers", -1), chat_handler=handler, verbose=False,
                         lora_path=absp(loras[0]) if loras else None)
        self.embedder = None
        if cfg.get("embed_model_path"):
            self.embedder = Llama(model_path=absp(cfg["embed_model_path"]), embedding=True, verbose=False)

    def chat(self, messages, *, schema=None, temperature=None, max_tokens=None) -> str:
        kw: dict[str, Any] = dict(
            messages=messages,
            temperature=self.cfg.get("temperature", 0.2) if temperature is None else temperature,
            max_tokens=max_tokens or self.cfg.get("max_tokens", 2048),
        )
        if schema is not None:
            kw["response_format"] = {"type": "json_object", "schema": schema}
        out = self.llm.create_chat_completion(**kw)
        return out["choices"][0]["message"]["content"] or ""

    def embed(self, text: str) -> list[float]:
        if not self.embedder:
            return hash_embedding(text)
        e = self.embedder.embed(text[:8000])
        if e and isinstance(e[0], list):
            e = [sum(c) / len(e) for c in zip(*e)]
        return e


# ----------------------------------------------------------------- mock
class MockLLM(BaseLLM):
    """Devuelve respuestas de una lista o de una función (para tests)."""

    supports_vision = True

    def __init__(self, script: list[str | dict] | Callable[[list[Message]], str | dict] | None = None):
        self.script = script if script is not None else []
        self.calls: list[list[Message]] = []

    def chat(self, messages, *, schema=None, temperature=None, max_tokens=None) -> str:
        self.calls.append(messages)
        if callable(self.script):
            out = self.script(messages)
        elif self.script:
            out = self.script.pop(0)
        else:
            out = {"thought": "fin", "action": "finish", "args": {"answer": "ok"}}
        return out if isinstance(out, str) else json.dumps(out, ensure_ascii=False)


def build_llm(cfg, home: Path | None = None) -> BaseLLM:
    llm_cfg = cfg["llm"]
    backend = llm_cfg.get("backend", "server")
    if backend == "mock":
        return MockLLM()
    if backend == "inproc":
        return InprocLLM(llm_cfg, home)
    srv = ServerLLM(llm_cfg, home)
    srv.ensure_running()
    return srv
