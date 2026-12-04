#!/usr/bin/env bash
# Se ejecuta DENTRO del chroot de la capa base del sistema de Ubuntu MATE (casper/minimal.squashfs,
# o filesystem.squashfs en las ISO sin capas); lo llama construir-iso.sh. Deja los proyectos de la
# suite en /opt/suite, con sus accesos en el menú, para que funcionen ya en la sesión live y se
# copien tal cual al disco al instalar (instalación normal o mínima).
#
# No instala paquetes con apt: las capas superiores de la ISO llevan su propia copia de la base
# de datos de dpkg y la taparían. Todo lo que necesitan los bundles de Flutter (GTK 3, GStreamer,
# libsecret) ya viene en Ubuntu MATE; curl, si falta, lo pone el primer arranque.
#
#   /tmp/suite-iso/proyectos/herrero.tar.gz   Herrero-linux-x64.tar.gz
#   /tmp/suite-iso/proyectos/director.tar.gz  DirectorDeRol-linux-x64.tar.gz (opcional)
#   /tmp/suite-iso/proyectos/infinito         infinito-linux-x64, 9000 tokens con FreeLLMAPI (opcional)
#   /tmp/suite-iso/proyectos/juegos.tar.gz    juegos-linux.tar.gz (opcional) y wheels-juegos/ con
#                                             sus dependencias para el Python de la ISO
#   /tmp/suite-iso/proyectos/oficina.run      Nexus-Office-V-linux-x86_64.run (opcional)
#   /tmp/suite-iso/proyectos/langgraph.run    LangGraph-Chat_V_amd64.run (opcional)
#   /tmp/suite-iso/proyectos/programador/     CodeForge ya preparado por construir-iso.sh (opcional)
#   /tmp/suite-iso/instalar-ubuntu.sh         instalador de la suite (queda en /opt/suite)
#   /tmp/suite-iso/primer-arranque.sh y .service
#   /tmp/suite-iso/suite-iso.conf
set -euo pipefail
export LC_ALL=C.UTF-8
IN=/tmp/suite-iso
SUITE=/opt/suite

paso() { echo -e "\e[1;36m  [chroot] $*\e[0m"; }

paso "Paquetes que necesitan los proyectos"
for pkg in libgtk-3-0t64 libsecret-1-0 libgstreamer1.0-0 gstreamer1.0-plugins-base gstreamer1.0-plugins-good \
           whiptail jq unzip pciutils sudo wget python3 xdg-utils mate-terminal; do
  if ! dpkg-query -W -f='${Status}' "$pkg" 2>/dev/null | grep -q 'ok installed'; then
    # nombres antiguos (22.04) sin el sufijo t64
    dpkg-query -W -f='${Status}' "${pkg%t64}" 2>/dev/null | grep -q 'ok installed' \
      || echo "  aviso: falta el paquete $pkg en esta ISO" >&2
  fi
done

instalar_bundle() { # instalar_bundle ID TAR
  local id="$1" tar="$2" tmp top
  tmp="$(mktemp -d)"
  tar -xzf "$tar" -C "$tmp"
  top="$(find "$tmp" -mindepth 1 -maxdepth 1 -type d | head -1)"
  [[ -n "$top" ]] || { echo "el paquete $tar está vacío" >&2; exit 1; }
  rm -rf "${SUITE:?}/$id"
  mkdir -p "$SUITE"
  mv "$top" "$SUITE/$id"
  rm -rf "$tmp"
  chown -R root:root "$SUITE/$id"
  chmod -R a+rX "$SUITE/$id"
}

dsk() { # dsk ID NOMBRE COMENTARIO ORDEN ICONO CATEGORÍAS (mismos nombres que instalar-ubuntu.sh)
  printf '[Desktop Entry]\nType=Application\nName=%s\nComment=%s\nExec=%s\nIcon=%s\nTerminal=false\nCategories=%s\n' \
    "$2" "$3" "$4" "$5" "$6" > "/usr/share/applications/suite-$1.desktop"
}

if [[ -f $IN/proyectos/herrero.tar.gz ]]; then
  paso "Herrero en $SUITE/herrero"
  instalar_bundle herrero "$IN/proyectos/herrero.tar.gz"
  [[ -x $SUITE/herrero/herrero-tui ]] || { echo "el paquete de Herrero no trae herrero-tui" >&2; exit 1; }
  ln -sfn "$SUITE/herrero" /opt/herrero
  ln -sf "$SUITE/herrero/herrero-tui" /usr/local/bin/herrero-tui
  [[ -x $SUITE/herrero/herrero ]] && ln -sf "$SUITE/herrero/herrero" /usr/local/bin/herrero
  dsk herrero "Herrero" "Oficina técnica de estructuras metálicas" /usr/local/bin/herrero \
    applications-engineering "Office;Engineering;"
  dsk herrero-tui "Herrero (terminal)" "Herrero en modo texto" "mate-terminal --maximize -x herrero-tui" \
    utilities-terminal "Office;Engineering;"
fi

if [[ -f $IN/proyectos/director.tar.gz ]]; then
  paso "Director de rol en $SUITE/director"
  instalar_bundle director "$IN/proyectos/director.tar.gz"
  exe="$(find "$SUITE/director" -maxdepth 1 -type f -executable ! -name '*.so*' | head -1)"
  [[ -n "$exe" ]] || { echo "el paquete de Director de rol no trae ejecutable" >&2; exit 1; }
  ln -sf "$exe" /usr/local/bin/director-de-rol
  dsk director "Director de rol" "Partidas de rol con IA local" /usr/local/bin/director-de-rol \
    applications-games "Game;RolePlaying;"
fi

if [[ -f $IN/proyectos/infinito ]]; then
  # 9000 tokens: un solo binario con Node.js y FreeLLMAPI pegados al final; la primera vez que
  # cada usuario lo abre los descomprime, sin internet, en su ~/.infinito
  paso "9000 tokens (Infinito) y FreeLLMAPI en $SUITE/infinito"
  rm -rf "${SUITE:?}/infinito"
  mkdir -p "$SUITE/infinito"
  install -m 0755 "$IN/proyectos/infinito" "$SUITE/infinito/infinito"
  "$SUITE/infinito/infinito" version
  ln -sf "$SUITE/infinito/infinito" /usr/local/bin/infinito
  cat > /usr/local/bin/freellmapi <<'WRAP'
#!/bin/sh
# FreeLLMAPI de la suite (lo trae 9000 tokens · Infinito): API compatible con OpenAI en
# http://localhost:3001/v1 y su panel en http://localhost:3001. Se para con Ctrl+C.
( for _ in $(seq 180); do
    sleep 1
    if wget -q --spider --no-proxy --timeout=2 http://127.0.0.1:3001 2>/dev/null; then
      [ -n "$DISPLAY$WAYLAND_DISPLAY" ] && xdg-open http://localhost:3001 >/dev/null 2>&1
      break
    fi
  done ) &
exec /usr/local/bin/infinito serve "$@"
WRAP
  chmod 755 /usr/local/bin/freellmapi
  dsk infinito "9000 tokens" "Chat de IA gratis (Infinito)" "/usr/local/bin/infinito gui" \
    internet-chat "Network;Chat;Utility;"
  dsk infinito-tui "9000 tokens (terminal)" "Chat de IA gratis en modo texto" \
    "mate-terminal --maximize -x /usr/local/bin/infinito tui" utilities-terminal "Network;Chat;Utility;"
  dsk freellmapi "FreeLLMAPI" "API de IA gratis en localhost:3001 (abre su panel)" \
    "mate-terminal -x /usr/local/bin/freellmapi" network-server "Network;Development;"
fi

if [[ -f $IN/proyectos/juegos.tar.gz ]]; then
  paso "Juegos Reunidos en $SUITE/juegos"
  instalar_bundle juegos "$IN/proyectos/juegos.tar.gz"
  # venv sin ensurepip (Ubuntu no trae python3-venv de serie): pip sale de su propio wheel
  python3 -m venv --without-pip "$SUITE/juegos/venv"
  pipwhl="$(ls "$IN"/proyectos/wheels-juegos/pip-*.whl | head -1)"
  "$SUITE/juegos/venv/bin/python" "$pipwhl/pip" install -q --disable-pip-version-check --no-warn-script-location \
    --no-index --find-links "$IN/proyectos/wheels-juegos" juegos-linux
  "$SUITE/juegos/venv/bin/python" -c 'import pygame, numpy, PIL, juegos_linux' >/dev/null
  find "$SUITE/juegos/venv" -name __pycache__ -prune -exec rm -rf {} +
  chmod -R a+rX "$SUITE/juegos"
  for b in juegos juegos-tui juegos-x11; do
    printf '#!/bin/sh\nJUEGOS_DATOS=%s/juegos/datos exec %s/juegos/venv/bin/%s "$@"\n' "$SUITE" "$SUITE" "$b" \
      > "/usr/local/bin/$b"
    chmod 755 "/usr/local/bin/$b"
  done
  dsk juegos "Juegos Reunidos" "Bloques, Punto de cruz, DOS y más" /usr/local/bin/juegos-x11 \
    applications-games "Game;"
  dsk juegos-tui "Juegos Reunidos (terminal)" "Los juegos en modo texto" \
    "mate-terminal --maximize -x /usr/local/bin/juegos-tui" utilities-terminal "Game;"
fi

if [[ -f $IN/proyectos/oficina.run ]]; then
  # Oficina (Agente IA, antes Nexus-Office): el .run trae Python, dependencias y motores de IA para
  # cualquier gráfica; se instala sin red y sin limpiar, para que sirva en cualquier equipo. Los
  # datos van en la carpeta de cada usuario (NEXUS_DATA_DIR)
  paso "Oficina (Agente IA / Nexus-Office) en $SUITE/oficina"
  rm -rf "${SUITE:?}/oficina"
  mkdir -p "$SUITE/oficina"
  linea="$(awk '/^__NEXUS_ARCHIVE__$/{print NR + 1; exit 0}' "$IN/proyectos/oficina.run")"
  [[ -n "$linea" ]] || { echo "el instalador de Oficina no tiene el formato esperado" >&2; exit 1; }
  tail -n +"$linea" "$IN/proyectos/oficina.run" | tar -xz -C "$SUITE/oficina" --strip-components=1
  ( cd "$SUITE/oficina" && HOME=/root NEXUS_DATA_DIR=/tmp/suite-iso/nexus-datos \
      bash ./install.sh --offline --skip-extras --modelos=no --no-clean </dev/null )
  rm -rf "$SUITE/oficina/data" "$SUITE/oficina/.cache/hardware-report.json" \
    /root/.local/share/applications/nexus-office.desktop
  [[ -x $SUITE/oficina/venv/bin/python3 ]] || { echo "Oficina no se instaló" >&2; exit 1; }
  chown -R root:root "$SUITE/oficina"
  chmod -R a+rX "$SUITE/oficina"
  cat > /usr/local/bin/oficina <<'WRAP'
#!/bin/sh
# Oficina (Agente IA / Nexus-Office) de la suite: http://127.0.0.1:8775 (se abre en el navegador).
# Los datos y los modelos de cada usuario van en ~/.local/share/nexus-office.
export NEXUS_DATA_DIR="${NEXUS_DATA_DIR:-$HOME/.local/share/nexus-office}"
cd /opt/suite/oficina || exit 1   # como su start.sh: el paquete nexus está en esa carpeta
exec ./venv/bin/python3 -m nexus run "$@"
WRAP
  chmod 755 /usr/local/bin/oficina
  dsk oficina "Oficina (Agente IA)" "Oficina de IA local (Nexus-Office) en el navegador" \
    "mate-terminal -x /usr/local/bin/oficina" "$SUITE/oficina/nexus/web/icon.svg" "Office;"
fi

if [[ -f $IN/proyectos/langgraph.run ]]; then
  # LangGraph Chat: el .run trae un AppImage (Tauri, con el servidor del agente ya empaquetado).
  # Se descomprime aquí, porque Ubuntu 24.04 no trae libfuse2 para montarlo; la configuración y
  # los datos van en ~/.config/LangGraphChat de cada usuario
  paso "LangGraph Chat en $SUITE/langgraph-chat"
  rm -rf "${SUITE:?}/langgraph-chat"
  tmp="$(mktemp -d)"
  linea="$(awk '/^__PAYLOAD_BELOW__$/{print NR + 1; exit 0}' "$IN/proyectos/langgraph.run")"
  [[ -n "$linea" ]] || { echo "el instalador de LangGraph Chat no tiene el formato esperado" >&2; exit 1; }
  tail -n +"$linea" "$IN/proyectos/langgraph.run" | tar -xz -C "$tmp"
  chmod +x "$tmp/LangGraphChat.AppImage"
  ( cd "$tmp" && ./LangGraphChat.AppImage --appimage-extract >/dev/null )
  mv "$tmp/squashfs-root" "$SUITE/langgraph-chat"
  rm -rf "$tmp"
  chown -R root:root "$SUITE/langgraph-chat"
  chmod -R a+rX "$SUITE/langgraph-chat"
  [[ -x $SUITE/langgraph-chat/AppRun ]] || { echo "LangGraph Chat no trae AppRun" >&2; exit 1; }
  ln -sf "$SUITE/langgraph-chat/AppRun" /usr/local/bin/langgraph-chat
  LD_LIBRARY_PATH="$SUITE/langgraph-chat/usr/lib" ldd "$SUITE/langgraph-chat/usr/bin/langgraph-chat" \
    | grep 'not found' && { echo "faltan bibliotecas para LangGraph Chat" >&2; exit 1; }
  dsk langgraph-chat "LangGraph Chat" "Chat con un agente LangGraph (Ollama o API compatible con OpenAI)" \
    /usr/local/bin/langgraph-chat "$SUITE/langgraph-chat/langgraph-chat.png" "Utility;Development;"
fi

if [[ -d $IN/proyectos/programador ]]; then
  # Programador (CodeForge): el programa, su Python y llama-server quedan compartidos en
  # /opt/suite/programador; cada usuario tiene su carpeta ~/CodeForge (configuración, modelos, datos y
  # workspace) con enlaces al resto, que crea el lanzador la primera vez
  paso "Programador (CodeForge) en $SUITE/programador"
  rm -rf "${SUITE:?}/programador"
  cp -a "$IN/proyectos/programador" "$SUITE/programador"
  chown -R root:root "$SUITE/programador"
  chmod -R a+rX "$SUITE/programador"
  LD_LIBRARY_PATH="$SUITE/programador/bin" ldd "$SUITE/programador/bin/llama-server" \
    | grep 'not found' && { echo "faltan bibliotecas para el llama-server de Programador" >&2; exit 1; }
  "$SUITE/programador/bin/llama-server" --version >/dev/null 2>&1 \
    || { echo "el llama-server de Programador no arranca" >&2; exit 1; }
  PYTHONPATH="$SUITE/programador" "$SUITE/programador/python/bin/python3" -c 'import codeforge, yaml, requests, psutil, PIL'
  cat > /usr/local/bin/programador <<'WRAP'
#!/bin/sh
# Programador (CodeForge) de la suite. Sin argumentos abre la WebUI (http://127.0.0.1:7860);
# con argumentos son los de codeforge (run "tarea", chat, doctor, setup --model...).
# Los datos de cada usuario van en ~/CodeForge (o en $CODEFORGE_HOME).
B=/opt/suite/programador
H="${CODEFORGE_HOME:-$HOME/CodeForge}"
if [ ! -e "$H/codeforge.sh" ]; then
  mkdir -p "$H/data" "$H/workspace" "$H/models" || exit 1
  for f in "$B"/*; do
    n="$(basename "$f")"
    case "$n" in config.yaml|data|workspace|models) ;; *) ln -sfn "$f" "$H/$n" ;; esac
  done
  [ -e "$H/config.yaml" ] || cp "$B/config.yaml" "$H/config.yaml"
fi
cd "$H" || exit 1
[ $# -gt 0 ] && exec ./codeforge.sh "$@"
if ! ls models/*.gguf >/dev/null 2>&1; then
  echo "Programador aún no tiene modelo de IA: se descarga el adecuado para este equipo (varios GB)."
  ./codeforge.sh setup --model || echo "No se pudo descargar ahora: hazlo luego desde la WebUI o con  programador setup --model"
fi
exec ./codeforge.sh webui --open
WRAP
  chmod 755 /usr/local/bin/programador
  dsk programador "Programador (CodeForge)" "Programador autónomo con IA local (llama.cpp)" \
    "mate-terminal -x /usr/local/bin/programador" applications-development "Development;"
fi

paso "Comprobar las bibliotecas de los ejecutables"
falta=0
# solo los bundles de Flutter: Infinito es estático y Oficina y Juegos traen su propio Python
bundles=()
for d in "$SUITE/herrero" "$SUITE/director"; do [[ -d $d ]] && bundles+=("$d"); done
while read -r b; do
  # las bibliotecas propias del bundle están en su lib/ (las encuentra por RUNPATH o así)
  if LD_LIBRARY_PATH="$(dirname "$b")/lib:$(dirname "$b")" ldd "$b" 2>/dev/null | grep 'not found'; then
    echo "  ^ en $b" >&2; falta=1
  fi
done < <(find "${bundles[@]}" -maxdepth 2 -type f \( -name '*.so*' -o -perm -u+x \) ! -name 'libdartjni.so' \
           -exec sh -c 'head -c4 "$1" | grep -q ELF' _ {} \; -print)
# (libdartjni.so pide libjvm.so: es de Android y en Linux no se carga)
[[ $falta == 0 ]] || { echo "faltan bibliotecas en la ISO para los bundles" >&2; exit 1; }

paso "Instalador de la suite y configuración del primer arranque"
install -m 0755 "$IN/instalar-ubuntu.sh" "$SUITE/instalar-ubuntu.sh"
mkdir -p "$SUITE/iso"
install -m 0755 "$IN/primer-arranque.sh" "$SUITE/iso/primer-arranque.sh"
install -m 0644 "$IN/suite-iso.conf" /etc/suite-iso.conf
install -m 0644 "$IN/suite-primer-arranque.service" /etc/systemd/system/suite-primer-arranque.service
mkdir -p /etc/systemd/system/multi-user.target.wants
ln -sf /etc/systemd/system/suite-primer-arranque.service \
  /etc/systemd/system/multi-user.target.wants/suite-primer-arranque.service


