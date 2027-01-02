#!/usr/bin/env bash
# Los demás proyectos de la suite (los que no son los siete primeros, que pone personalizar.sh). Se
# ejecuta DENTRO del chroot, llamado por personalizar.sh, con los paquetes en /tmp/suite-iso/proyectos.
# Cada uno es opcional: si no está su paquete, no se pone y no sale ni en el panel ni en el kiosko.
# Los puertos son los de hud/apps.json.
set -euo pipefail
export LC_ALL=C.UTF-8 DEBIAN_FRONTEND=noninteractive
export PATH=/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin   # construir-iso.sh entra sin /usr/local/bin
IN=/tmp/suite-iso
P=$IN/proyectos
SUITE=/opt/suite
paso() { echo -e "\e[1;36m  [chroot] $*\e[0m"; }
falla() { echo "  [chroot] Error: $*" >&2; exit 1; }

carpeta() { rm -rf "${SUITE:?}/$1"; mkdir -p "$SUITE/$1"; }
listo() { chown -R root:root "$SUITE/$1"; chmod -R a+rX "$SUITE/$1"; }
# tar_en ID FICHERO: el contenido de la única carpeta del tar queda en /opt/suite/ID
tar_en() { carpeta "$1"; tar -xzf "$2" -C "$SUITE/$1" --strip-components=1; listo "$1"; }
# deb_en ID FICHERO CARPETA: solo la carpeta del paquete; sin sus guiones, que hacen cosas de escritorio
deb_en() {
  local t; t="$(mktemp -d)"
  dpkg-deb -x "$2" "$t"
  rm -rf "${SUITE:?}/$1"; mv "$t/$3" "$SUITE/$1"; rm -rf "$t"; listo "$1"
}
orden() { { echo '#!/bin/sh'; cat; } > "/usr/local/bin/$1"; chmod 755 "/usr/local/bin/$1"; }
bibliotecas() {  # bibliotecas CARPETA FICHERO…: que no falte ninguna
  local lib=$1 f; shift
  for f in "$@"; do LD_LIBRARY_PATH="$lib" ldd "$f" | grep 'not found' && falla "faltan bibliotecas para $f"; done
  return 0
}

mkdir -p "$SUITE"
rm -rf "$SUITE/apps"; cp -r "$IN/apps" "$SUITE/apps"; listo apps

# ------------------------------------------------------------------ lo que comparten
if [[ -f $P/python312.tar.gz ]]; then
  # Python 3.12 portable: varias bibliotecas aún no publican paquetes para el Python de este Ubuntu
  paso "Python 3.12 para Científico, Studio IA Local y Facturas IA"
  tar_en python "$P/python312.tar.gz"
fi
entorno() {  # entorno ID REQUISITOS…: su venv, con lo que pida
  local id=$1; shift
  "$SUITE/python/bin/python3.12" -m venv "$SUITE/$id/venv"
  "$SUITE/$id/venv/bin/pip" install -q --disable-pip-version-check --no-warn-script-location --no-cache-dir "$@"
  find "$SUITE/$id/venv" -name __pycache__ -prune -exec rm -rf {} +
  listo "$id"
}

if [[ -f $P/ollama.tar.zst ]]; then
  # motor de modelos locales que usan Studio IA Local, Facturas IA, LangGraph Chat, Científico, Veta y
  # MEKARI. Sin las bibliotecas de CUDA (2,7 GB): las gráficas, también las NVIDIA, van por Vulkan
  paso "Ollama"
  carpeta ollama
  tar --zstd -xf "$P/ollama.tar.zst" -C "$SUITE/ollama" --exclude='*cuda*' --exclude='*mlx*'
  listo ollama
  ln -sf "$SUITE/ollama/bin/ollama" /usr/local/bin/ollama
  ollama --version 2>&1 | tail -1
  getent passwd ollama >/dev/null || useradd -r -s /bin/false -U -m -d /var/lib/ollama ollama
  usermod -aG video,render ollama
  cat > /etc/systemd/system/ollama.service <<'U'
[Unit]
Description=Ollama (modelos de IA en este equipo)
After=network.target

[Service]
ExecStart=/opt/suite/ollama/bin/ollama serve
User=ollama
Group=ollama
Environment=HOME=/var/lib/ollama OLLAMA_MODELS=/var/lib/ollama/models OLLAMA_HOST=127.0.0.1:11434 OLLAMA_VULKAN=1
Restart=on-failure
RestartSec=3

[Install]
WantedBy=multi-user.target
U
  systemctl enable ollama.service >/dev/null 2>&1
fi

# ------------------------------------------------------------------ apps web
if [[ -f $P/dialogo.tar.gz ]]; then
  paso "Diálogo"
  tar_en dialogo "$P/dialogo.tar.gz"
  "$SUITE/dialogo/dialogo" -version
  orden dialogo <<<'exec /opt/suite/dialogo/dialogo "$@"'
fi

if [[ -f $P/cientifico.tar.gz ]]; then
  paso "Científico"
  tar_en cientifico "$P/cientifico.tar.gz"
  rm -rf "$SUITE/cientifico/android"
  entorno cientifico "$SUITE/cientifico"
  orden cientifico <<<'exec /opt/suite/cientifico/venv/bin/cientifico "$@"'
  HOME="$(mktemp -d)" cientifico autotest
fi

if [[ -f $P/jarvis.tar.gz ]]; then
  paso "Jarvis"
  tar_en jarvis "$P/jarvis.tar.gz"
  python3 -m compileall -q "$SUITE/jarvis/jarvis" >/dev/null
  orden jarvis <<'W'
# Jarvis: los datos de cada usuario van en ~/.local/share/jarvis
export JARVIS_DATOS="${JARVIS_DATOS:-$HOME/.local/share/jarvis}"
exec /usr/bin/python3 /opt/suite/jarvis/iniciar.py --puerto 8772 --sin-abrir "$@"
W
fi

if [[ -f $P/mekari.tar.gz ]]; then
  paso "MEKARI · Oficina IA"
  tar_en mekari "$P/mekari.tar.gz"
  orden mekari-oficina <<'W'
# MEKARI · Oficina IA: datos, ajustes y papelería de cada usuario en ~/.local/share/mekari
export OFICINA_RAIZ="${OFICINA_RAIZ:-$HOME/.local/share/mekari}"
if [ ! -e "$OFICINA_RAIZ/config/oficina.json" ]; then
  mkdir -p "$OFICINA_RAIZ/config" && chmod 700 "$OFICINA_RAIZ" || exit 1
  cp -rn /opt/suite/mekari/_internal/config/. "$OFICINA_RAIZ/config/"
  # su puerto de siempre (8765) lo quieren también otros proyectos
  sed -i 's/"puerto": 8765/"puerto": 8773/' "$OFICINA_RAIZ/config/oficina.json"
fi
cd "$OFICINA_RAIZ" || exit 1
[ $# -eq 0 ] && set -- servir --sin-navegador
exec /opt/suite/mekari/mekari-oficina "$@"
W
fi

if [[ -f $P/cerebro.AppImage ]]; then
  paso "Cerebro local"
  t="$(mktemp -d)"
  chmod +x "$P/cerebro.AppImage"
  ( cd "$t" && "$P/cerebro.AppImage" --appimage-extract >/dev/null )
  rm -f "$P/cerebro.AppImage"
  rm -rf "${SUITE:?}/cerebro"; mv "$t/squashfs-root" "$SUITE/cerebro"; rm -rf "$t"; listo cerebro
  orden cerebro <<'W'
# Cerebro local: todo lo que escribe va en ~/.local/share/cerebro
export CEREBRO_DATOS="${CEREBRO_DATOS:-$HOME/.local/share/cerebro}"
# el paquete no trae los certificados que espera; sin ellos no puede descargar modelos
export SSL_CERT_FILE="${SSL_CERT_FILE:-/etc/ssl/certs/ca-certificates.crt}"
if [ ! -e "$CEREBRO_DATOS/config.yaml" ]; then
  mkdir -p "$CEREBRO_DATOS" || exit 1
  # solo en este equipo (a la red lo publica el panel) y en un puerto que no usa otro proyecto
  sed 's/^  host: 0\.0\.0\.0/  host: 127.0.0.1/; s/^  puerto: 8765/  puerto: 8774/' \
    /opt/suite/cerebro/app/config.yaml > "$CEREBRO_DATOS/config.yaml"
fi
case "${1:-}" in tui) shift; set -- tui --url http://127.0.0.1:8774 "$@" ;; esac
exec /opt/suite/cerebro/AppRun "$@"
W
fi

if [[ -f $P/studio.tar.gz ]]; then
  paso "Studio IA Local"
  tar_en studio "$P/studio.tar.gz"
  rm -rf "$SUITE/studio/android" "$SUITE/studio/launcher"
  entorno studio -r "$SUITE/studio/backend/requirements.txt"
  orden studio-ia <<'W'
# Studio IA Local: datos en ~/.local/share/studio-ia; sus modelos los sirve Ollama. Se ajusta en
# ~/.local/share/studio-ia/studio.env (ver /opt/suite/studio/studio.env.example)
D="$HOME/.local/share/studio-ia"
mkdir -p "$D/data" "$D/workspace" "$D/voices" || exit 1
[ -f "$D/studio.env" ] && { set -a; . "$D/studio.env"; set +a; }
export DATA_DIR="$D/data" WORKSPACE_DIR="$D/workspace" FRONTEND_DIR=/opt/suite/studio/frontend HOST=127.0.0.1 PORT=8776
[ -x /opt/suite/programador/bin/llama-server ] && export LLAMA_SERVER="${LLAMA_SERVER:-/opt/suite/programador/bin/llama-server}"
cd /opt/suite/studio/backend || exit 1
exec /opt/suite/studio/venv/bin/python -m app.main "$@"
W
fi

if [[ -f $P/facturas.tar.gz ]]; then
  paso "Facturas IA"
  tar_en facturas "$P/facturas.tar.gz"
  entorno facturas "$SUITE/facturas"
  orden facturas <<'W'
# Facturas IA: la carpeta de trabajo de cada usuario es ~/Facturas. Sin argumentos abre su web.
export FACTURAS_CARPETA="${FACTURAS_CARPETA:-$HOME/Facturas}" FACTURAS_ORDEN=/opt/suite/facturas/venv/bin/facturas
mkdir -p "$FACTURAS_CARPETA" || exit 1
[ $# -gt 0 ] && exec "$FACTURAS_ORDEN" "$@"
exec /opt/suite/facturas/venv/bin/python /opt/suite/apps/facturas_web.py 8777
W
  facturas --help >/dev/null
fi

for id in veta visor-catalogo visita3d; do
  [[ -f $P/$id.tar.gz ]] || continue
  paso "$id (web)"
  tar_en "$id" "$P/$id.tar.gz"
  [[ -f $SUITE/$id/index.html ]] || falla "$id no trae index.html"
  case "$id" in veta) puerto=8781 ;; visor-catalogo) puerto=8782 ;; *) puerto=8783 ;; esac
  orden "$id" <<<"exec /usr/bin/python3 /opt/suite/apps/estatica.py /opt/suite/$id $puerto"
done

# ------------------------------------------------------------------ apps de escritorio
if [[ -f $P/web-book-archiver.deb ]]; then
  paso "Web Book Archiver"
  deb_en web-book-archiver "$P/web-book-archiver.deb" opt/web-book-archiver
  orden web-book-archiver <<<'exec /opt/suite/web-book-archiver/web-book-archiver "$@"'
fi
if [[ -f $P/agente-bolsa.deb ]]; then
  paso "Agente de bolsa"
  deb_en agente-bolsa "$P/agente-bolsa.deb" opt/agente-bolsa
  orden agente-bolsa <<<'exec /opt/suite/agente-bolsa/bin/AgenteBolsa "$@"'
fi
if [[ -f $P/suite-ofimatica.deb ]]; then
  paso "Suite de oficina"
  deb_en suite-ofimatica "$P/suite-ofimatica.deb" opt/suite
  orden suite-ofimatica <<<'exec /opt/suite/suite-ofimatica/bin/Suite "$@"'
fi
if [[ -f $P/artista.tar.gz ]]; then
  paso "Artista"
  tar_en artista "$P/artista.tar.gz"
  orden artista <<<'exec /opt/suite/artista/bin/Artista "$@"'
fi
if [[ -f $P/johnny5.tar.gz ]]; then
  paso "Johnny 5"
  tar_en johnny5 "$P/johnny5.tar.gz"
  # el aislamiento de Chromium necesita este ayudante con permisos de root
  chmod 4755 "$SUITE/johnny5/chrome-sandbox"
  bibliotecas "$SUITE/johnny5" "$SUITE/johnny5/johnny5"
  orden johnny5 <<'W'
# Siempre con ese ayudante: en la sesión live Ubuntu no carga sus perfiles de AppArmor, crear un espacio de
# nombres de usuario da EACCES y Chromium se cierra (credentials.cc) en vez de pasar al ayudante por su cuenta
exec /opt/suite/johnny5/johnny5 --disable-namespace-sandbox "$@"
W
fi
if [[ -f $P/esp-flasher.tar.gz ]]; then
  # del código y no de su .deb: el 1.0.0 publicado se cierra al abrirlo («attempted relative import»)
  paso "Grabador del M5StickC Plus2"
  tar_en esp-flasher "$P/esp-flasher.tar.gz"
  entorno esp-flasher -r "$SUITE/esp-flasher/requirements.txt"
  orden esp-flasher <<'W'
# Grabador del M5StickC Plus2: con ventana, o en la consola con --cli
export PYTHONPATH=/opt/suite/esp-flasher
exec /opt/suite/esp-flasher/venv/bin/python -m esp_flasher "$@"
W
  esp-flasher --cli --help >/dev/null
fi
for d in web-book-archiver agente-bolsa suite-ofimatica artista; do
  [[ -d $SUITE/$d ]] || continue
  while read -r f; do bibliotecas "$(dirname "$f"):$SUITE/$d/lib:$SUITE/$d/lib/runtime/lib:$SUITE/$d/lib/runtime/lib/server:$SUITE/$d/_internal" "$f"; done \
    < <(find "$SUITE/$d" -type f -perm -u+x ! -name '*.so*' -exec sh -c 'head -c4 "$1" | grep -q ELF' _ {} \; -print)
done

# ------------------------------------------------------------------ firmware (para otros aparatos)
if compgen -G "$P/firmware-*.tar.gz" >/dev/null; then
  paso "Proyectos para otros aparatos"
  mkdir -p "$SUITE/firmware"
  for f in "$P"/firmware-*.tar.gz; do n="$(basename "$f" .tar.gz)"; tar_en "firmware/${n#firmware-}" "$f"; done
fi
