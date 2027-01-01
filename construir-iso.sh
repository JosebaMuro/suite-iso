#!/usr/bin/env bash
# ISO live de Ubuntu en modo texto (sin escritorio) con la suite ya instalada: Efesto (antes Herrero),
# Director de rol (Rol-master), 9000 tokens (Infinito, con FreeLLMAPI y el editor de avatares), Juegos
# Reunidos, Oficina (Agente IA / Nexus-Office), LangGraph Chat, Programador (CodeForge) y los demás
# proyectos de chroot/mas-proyectos.sh (Diálogo, Científico, Jarvis, Cerebro, Artista, Johnny 5…).
# Repositorio: https://github.com/JosebaMuro/suite-iso
#
# Parte de la ISO oficial «Ubuntu Server» LTS (sin escritorio). Su sistema va en capas squashfs que se
# montan una sobre otra (casper/); aquí no se toca ninguna y se añaden dos:
#   casper/ubuntu-server-minimal.ubuntu-server.suite.squashfs        lo que se instala con apt y los
#       proyectos en /opt/suite. Es lo que ve la sesión live y lo que el instalador copia al disco
#   casper/ubuntu-server-minimal.ubuntu-server.suite.live.squashfs   solo la sesión live (usuario, consola)
# Así:
#   · al arrancar se abre el kiosko gráfico: los proyectos a pantalla completa en el propio equipo, sin
#     escritorio. Hay otra entrada para gráficas problemáticas
#   · el «inicio normal» (segunda entrada) abre un escritorio ligero para preparar el equipo: wifi, avatares,
#     modelos de IA, claves… Lo que se cambia se guarda en el propio USB, en la partición «writable» que
#     casper crea en el sitio libre, y lo usan todas las entradas menos la última («sin los cambios guardados»)
#   · en modo texto (cuarta entrada, o al salir del kiosko) queda el menú de la suite con las TUI
#   · las GUI se publican en la red local bajo un único panel (HUD) en http://IP-del-equipo/
#   · el instalador de Ubuntu Server (entrada «Instalar…» del arranque) instala «Ubuntu con la suite», y
#     en el primer arranque del sistema instalado un servicio pone lo que depende del equipo y del
#     usuario: controlador NVIDIA, paquete CUDA y modelos de IA de Herrero (chroot/primer-arranque.sh)
#
#   sudo ./construir-iso.sh                          descarga lo necesario y construye la ISO
#   sudo ./construir-iso.sh --iso ubuntu-26.04.1-live-server-amd64.iso
#
# Opciones:
#   --iso FICHERO       ISO original de Ubuntu Server (si no, se descarga y se comprueba su SHA256)
#   --version V         versión de Ubuntu que descargar (p. ej. 26.04.1; por defecto la última 26.04.x)
#   --salida FICHERO    ISO resultante (por defecto ubuntu-V-suite-amd64.iso)
#   --herrero TAR       Efesto-linux-x64.tar.gz ya descargado
#   --director TAR      DirectorDeRol-linux-x64.tar.gz ya descargado
#   --director-src CARPETA  código de Rol-master ya descargado (para compilar el motor de director-tui)
#   --infinito BIN      infinito-linux-x64 (9000 tokens, versión completa) ya descargado
#   --juegos TAR        juegos-linux.tar.gz ya descargado
#   --oficina RUN       Nexus-Office-V-linux-x86_64.run ya descargado
#   --langgraph RUN     LangGraph-Chat_V_amd64.run ya descargado
#   --programador CARPETA  código de Programador ya descargado (si no, se baja la rama main de
#                       https://github.com/JosebaMuro/Programador)
#   --programador-llama CARPETA  llama-server de Programador ya compilado (si no, se compila aquí)
#   --programador-python TAR  CPython 3.12 install_only de python-build-standalone ya descargado
#   --instalador FICHERO  instalar-ubuntu.sh de Herrero ya descargado (instalador completo de la suite)
#   --sin-director      no incluir Director de rol (la ISO ocupa ≈1 GB menos)
#   --sin-infinito      no incluir 9000 tokens ni FreeLLMAPI (≈100 MB menos)
#   --sin-juegos        no incluir Juegos Reunidos
#   --sin-oficina       no incluir Oficina (≈1,8 GB menos)
#   --sin-langgraph     no incluir LangGraph Chat (≈170 MB menos)
#   --sin-programador   no incluir Programador (CodeForge; ≈150 MB menos y sin compilar llama.cpp)
#   --sin-mas-proyectos  solo los siete primeros proyectos (≈5 GB menos)
#   --sin-X             sin uno de los demás. X: dialogo, cientifico, jarvis, mekari, cerebro, studio, facturas,
#                       veta, visor-catalogo, visita3d, web-book-archiver, agente-bolsa, suite-ofimatica,
#                       artista, johnny5, esp-flasher, ollama, firmware
#   --paquetes CARPETA  paquetes de los proyectos sin otra descarga pública (herramientas/paquetes.sh), en vez
#                       de los de paquetes/
#   --sin-nvidia        el primer arranque no instala el controlador NVIDIA ni CUDA
#   --sin-modelos       el primer arranque no descarga los modelos de IA de Herrero
#   --trabajo CARPETA   carpeta de trabajo (necesita ≈50 GB libres; por defecto ./trabajo-iso)
#   --rapido            comprime menos: construye antes, ISO algo mayor
#
# Necesita Debian o Ubuntu x86-64 con conexión y: sudo apt install xorriso squashfs-tools curl
#   y, para compilar el llama-server de Programador: cmake ninja-build g++ libvulkan-dev glslc spirv-headers
#   y, para Visita 3D y Johnny 5: nodejs (22 o posterior) y npm
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
GH=https://github.com/JosebaMuro
SERIE=26.04   # LTS de la que se toma la última revisión publicada
VERSION=""
ISO=""
OUT=""
HERRERO_TAR=""
DIRECTOR_TAR=""
DIRECTOR_SRC=""
INFINITO_BIN=""
JUEGOS_TAR=""
OFICINA_RUN=""
LANGGRAPH_RUN=""
PROGRAMADOR_SRC=""
INSTALADOR=""
PROGRAMADOR_LLAMA=""
PROGRAMADOR_PYTHON=""
WITH_DIRECTOR=1
WITH_INFINITO=1
WITH_JUEGOS=1
WITH_OFICINA=1
WITH_LANGGRAPH=1
WITH_PROGRAMADOR=1
WITH_NVIDIA=1
WITH_MODELS=1
MAS=(ollama dialogo cientifico jarvis mekari cerebro studio facturas veta visor-catalogo visita3d
     web-book-archiver agente-bolsa suite-ofimatica artista johnny5 esp-flasher firmware)
SIN=" "
PAQUETES=""
WORK="$PWD/trabajo-iso"
# zstd y no xz: la ISO ocupa un 2 % más, pero se lee bastante más deprisa
COMP=(-comp zstd -Xcompression-level 19 -b 256K)

c_h=$'\e[1;36m'; c_ok=$'\e[1;32m'; c_err=$'\e[1;31m'; c_0=$'\e[0m'
paso() { echo "${c_h}==> $*${c_0}"; }
ok() { echo "${c_ok}    $*${c_0}"; }
fallo() { echo "${c_err}Error: $*${c_0}" >&2; exit 1; }

while [[ $# -gt 0 ]]; do
  case "$1" in
    --iso) ISO="${2:?falta el fichero}"; shift ;;
    --version) VERSION="${2:?falta la versión}"; shift ;;
    --salida) OUT="${2:?falta el fichero}"; shift ;;
    --herrero) HERRERO_TAR="${2:?falta el fichero}"; shift ;;
    --director) DIRECTOR_TAR="${2:?falta el fichero}"; shift ;;
    --director-src) DIRECTOR_SRC="${2:?falta la carpeta}"; shift ;;
    --infinito) INFINITO_BIN="${2:?falta el fichero}"; shift ;;
    --juegos) JUEGOS_TAR="${2:?falta el fichero}"; shift ;;
    --oficina) OFICINA_RUN="${2:?falta el fichero}"; shift ;;
    --langgraph) LANGGRAPH_RUN="${2:?falta el fichero}"; shift ;;
    --programador) PROGRAMADOR_SRC="${2:?falta la carpeta}"; shift ;;
    --programador-llama) PROGRAMADOR_LLAMA="${2:?falta la carpeta}"; shift ;;
    --programador-python) PROGRAMADOR_PYTHON="${2:?falta el fichero}"; shift ;;
    --instalador) INSTALADOR="${2:?falta el fichero}"; shift ;;
    --sin-director) WITH_DIRECTOR=0 ;;
    --sin-infinito) WITH_INFINITO=0 ;;
    --sin-juegos) WITH_JUEGOS=0 ;;
    --sin-oficina) WITH_OFICINA=0 ;;
    --sin-langgraph) WITH_LANGGRAPH=0 ;;
    --sin-programador) WITH_PROGRAMADOR=0 ;;
    --sin-mas-proyectos) SIN=" ${MAS[*]} " ;;
    --paquetes) PAQUETES="${2:?falta la carpeta}"; shift ;;
    --sin-nvidia) WITH_NVIDIA=0 ;;
    --sin-modelos) WITH_MODELS=0 ;;
    --trabajo) WORK="${2:?falta la carpeta}"; shift ;;
    --rapido) COMP=(-comp zstd -Xcompression-level 9 -b 256K) ;;
    -h|--help|--ayuda) sed -n '2,/^set -euo/p' "$0" | sed '$d' | sed 's/^# \{0,1\}//'; exit 0 ;;
    --sin-*) [[ " ${MAS[*]} " == *" ${1#--sin-} "* ]] || fallo "opción desconocida: $1 (usa --ayuda)"
             SIN+="${1#--sin-} " ;;
    *) fallo "opción desconocida: $1 (usa --ayuda)" ;;
  esac
  shift
done

[[ $EUID -eq 0 ]] || fallo "ejecútalo con sudo (hace falta para el chroot)"
[[ "$(uname -m)" == x86_64 ]] || fallo "hay que construirla en un equipo x86-64"
for t in xorriso mksquashfs curl unzip sha256sum md5sum chroot; do
  command -v "$t" >/dev/null || fallo "falta $t: sudo apt install xorriso squashfs-tools curl unzip"
done
mkdir -p "$WORK"
WORK="$(cd "$WORK" && pwd)"
RAIZ="$WORK/raiz"
DL="$WORK/descargas"
mkdir -p "$DL"

dl() { curl -fL --retry 3 --retry-delay 5 -o "$2.part" "$1" && mv "$2.part" "$2"; }
# url_asset REPO PATRÓN [todas]: enlace de descarga del fichero de la última release que encaja con PATRÓN;
# con «todas» también mira las preliminares, de la más nueva a la más vieja
url_asset() {
  local auth=() ruta=/latest
  [[ -n "${3:-}" ]] && ruta="?per_page=30"
  [[ -n "${GH_TOKEN:-}" ]] && auth=(-H "Authorization: Bearer $GH_TOKEN")
  curl -fsSL "${auth[@]}" "https://api.github.com/repos/JosebaMuro/$1/releases$ruta" \
    | grep -o '"browser_download_url": *"[^"]*"' | cut -d'"' -f4 | grep -E "$2" | head -1
}

# url_python: el CPython 3.12 portable (python-build-standalone); sin acceso a la API, la versión probada
url_python() {
  local auth=() u
  [[ -n "${GH_TOKEN:-}" ]] && auth=(-H "Authorization: Bearer $GH_TOKEN")
  u="$(curl -fsSL "${auth[@]}" https://api.github.com/repos/astral-sh/python-build-standalone/releases/latest 2>/dev/null \
      | grep -oE 'https://[^"]*cpython-3\.12\.[0-9]+(\+|%2B)[0-9]+-x86_64-unknown-linux-gnu-install_only\.tar\.gz' \
      | head -1)" || true
  echo "${u:-https://github.com/astral-sh/python-build-standalone/releases/download/20261009/cpython-3.12.15%2B20261009-x86_64-unknown-linux-gnu-install_only.tar.gz}"
}

# ------------------------------------------------------------------ descargas
if [[ -z "$ISO" ]]; then
  base="https://releases.ubuntu.com/$(cut -d. -f1,2 <<<"${VERSION:-$SERIE}")"
  sums="$(curl -fsSL "$base/SHA256SUMS")" || fallo "no se pudo leer $base/SHA256SUMS"
  name="$(awk '{sub(/^\*/, "", $2); print $2}' <<<"$sums" | grep -E "^ubuntu-${VERSION:-[0-9.]+}-live-server-amd64\.iso$" | sort -V | tail -1)" || true
  sum="$(awk -v n="$name" '{sub(/^\*/, "", $2)} $2==n {print $1; exit}' <<<"$sums")"
  [[ -n "$name" && -n "$sum" ]] || fallo "no encuentro la ISO de Ubuntu Server en $base"
  ISO="$DL/$name"
  paso "ISO de Ubuntu Server: $name"
  [[ -f "$ISO" ]] || dl "$base/$name" "$ISO" || fallo "no se pudo descargar $base/$name"
  echo "$sum  $ISO" | sha256sum -c --quiet || { rm -f "$ISO"; fallo "la ISO descargada está dañada"; }
  ok "SHA256 correcto"
fi
[[ -f "$ISO" ]] || fallo "no existe $ISO"
UBV="$(basename "$ISO" | sed -n 's/^ubuntu-\([0-9.]*\)-.*/\1/p')"
UBV="${UBV:-${VERSION:-$SERIE}}"
OUT="${OUT:-$PWD/ubuntu-$UBV-suite-amd64.iso}"

if [[ -z "$INSTALADOR" ]]; then
  paso "Instalador completo de la suite (scripts/instalar-ubuntu.sh de Herrero)"
  INSTALADOR="$DL/instalar-ubuntu.sh"
  dl "https://raw.githubusercontent.com/JosebaMuro/Herrero/main/scripts/instalar-ubuntu.sh" "$INSTALADOR" \
    || fallo "no se pudo descargar instalar-ubuntu.sh de Herrero"
fi
if [[ -z "$HERRERO_TAR" ]]; then
  paso "Efesto (antes Herrero) para Linux (última versión publicada)"
  HERRERO_TAR="$DL/Efesto-linux-x64.tar.gz"
  dl "$GH/Herrero/releases/latest/download/Efesto-linux-x64.tar.gz" "$HERRERO_TAR" \
    || fallo "no se pudo descargar Herrero"
fi
if [[ $WITH_DIRECTOR == 1 && -z "$DIRECTOR_TAR" ]]; then
  paso "Director de rol para Linux (≈1,1 GB, con voces y Whisper)"
  DIRECTOR_TAR="$DL/DirectorDeRol-linux-x64.tar.gz"
  dl "$GH/Rol-master/releases/download/linux-latest/DirectorDeRol-linux-x64.tar.gz" "$DIRECTOR_TAR" \
    || fallo "no se pudo descargar Director de rol"
fi
if [[ $WITH_INFINITO == 1 && -z "$INFINITO_BIN" ]]; then
  paso "9000 tokens · Infinito para Linux (versión completa, con Node.js y FreeLLMAPI)"
  INFINITO_BIN="$DL/infinito-linux-x64"
  dl "$GH/9000-tokens/releases/latest/download/infinito-linux-x64" "$INFINITO_BIN" \
    || fallo "no se pudo descargar Infinito"
fi
if [[ $WITH_JUEGOS == 1 && -z "$JUEGOS_TAR" ]]; then
  paso "Juegos Reunidos para Linux"
  JUEGOS_TAR="$DL/juegos-linux.tar.gz"
  dl "$GH/juegos/releases/download/linux-latest/juegos-linux.tar.gz" "$JUEGOS_TAR" \
    || fallo "no se pudo descargar Juegos"
fi
if [[ $WITH_OFICINA == 1 && -z "$OFICINA_RUN" ]]; then
  u="$(url_asset Nexus-AI 'linux-x86_64\.run$')" || true
  [[ -n "$u" ]] || fallo "no encuentro el instalador .run de Linux en la última release de Nexus-AI"
  paso "Oficina (Agente IA / Nexus-Office) para Linux: ${u##*/} (≈1,8 GB)"
  OFICINA_RUN="$DL/${u##*/}"
  [[ -f "$OFICINA_RUN" ]] || dl "$u" "$OFICINA_RUN" || fallo "no se pudo descargar Oficina"
fi
if [[ $WITH_LANGGRAPH == 1 && -z "$LANGGRAPH_RUN" ]]; then
  u="$(url_asset langgraph-chat-ap '_amd64\.run$')" || true
  [[ -n "$u" ]] || fallo "no encuentro el instalador .run de Linux en la última release de LangGraph Chat"
  paso "LangGraph Chat para Linux: ${u##*/}"
  LANGGRAPH_RUN="$DL/${u##*/}"
  [[ -f "$LANGGRAPH_RUN" ]] || dl "$u" "$LANGGRAPH_RUN" || fallo "no se pudo descargar LangGraph Chat"
fi
if [[ $WITH_PROGRAMADOR == 1 && -z "$PROGRAMADOR_SRC" ]]; then
  PROGRAMADOR_SRC="$DL/Programador-main"
  rm -rf "$PROGRAMADOR_SRC"
  mkdir -p "$PROGRAMADOR_SRC"
  dl "$GH/Programador/archive/refs/heads/main.tar.gz" "$DL/Programador-main.tar.gz" \
    || fallo "no se pudo descargar el código de Programador"
  tar -xzf "$DL/Programador-main.tar.gz" -C "$PROGRAMADOR_SRC" --strip-components=1
  paso "Programador (CodeForge) $(sed -n 's/^version = "\(.*\)"/\1/p' "$PROGRAMADOR_SRC/pyproject.toml") (rama main de su repositorio)"
fi

if [[ $WITH_DIRECTOR == 1 && -z "$DIRECTOR_SRC" ]]; then
  paso "Código de Director de rol (rama main de Rol-master, para su TUI)"
  DIRECTOR_SRC="$DL/Rol-master-main"
  rm -rf "$DIRECTOR_SRC"
  mkdir -p "$DIRECTOR_SRC"
  dl "$GH/Rol-master/archive/refs/heads/main.tar.gz" "$DL/Rol-master-main.tar.gz" \
    || fallo "no se pudo descargar el código de Director de rol"
  tar -xzf "$DL/Rol-master-main.tar.gz" -C "$DIRECTOR_SRC" --strip-components=1
fi

# los demás proyectos: quedan en $DL/mas con el nombre que espera chroot/mas-proyectos.sh
con() { [[ "$SIN" != *" $1 "* ]]; }
algun() { local x; for x in "$@"; do con "$x" && return 0; done; return 1; }
mkdir -p "$DL/mas"
asset() {  # asset ID FICHERO REPO PATRÓN [todas]
  con "$1" || return 0
  local u; u="$(url_asset "$3" "$4" "${5:-}")" || true
  [[ -n "$u" ]] || fallo "no encuentro el paquete de Linux de $1 en las releases de $3"
  paso "$1: ${u##*/} ($(cut -d/ -f8 <<<"$u"))"
  [[ -f $DL/mas/$2 ]] || dl "$u" "$DL/mas/$2" || fallo "no se pudo descargar $1"
}
fuente() {  # fuente ID REPO: el código de su rama main
  con "$1" || return 0
  paso "$1: código de $2 (rama main)"
  [[ -f $DL/mas/$1.tar.gz ]] || dl "$GH/$2/archive/refs/heads/main.tar.gz" "$DL/mas/$1.tar.gz" || fallo "no se pudo descargar $2"
}
asset dialogo dialogo.tar.gz Dialogo 'linux-x64\.tar\.gz$'
asset cerebro cerebro.AppImage Asistente-github-public '\.AppImage$'
asset web-book-archiver web-book-archiver.deb web-book-archiver '_amd64\.deb$'
asset agente-bolsa agente-bolsa.deb agente-bolsa 'linux-amd64\.deb$'
asset suite-ofimatica suite-ofimatica.deb suite-android 'linux-x64\.deb$' todas
asset artista artista.tar.gz Artista '[Ll]inux.*\.tar\.gz$' todas
fuente cientifico cient-fico
fuente studio Prueba
# estos dos no publican paquete de Linux: se compilan aquí con Node.js
for id in visita3d johnny5; do
  con "$id" && [[ ! -f $DL/mas/$id.tar.gz ]] || continue
  command -v npm >/dev/null || fallo "falta npm para $id: instala Node.js 22 o posterior (o --sin-$id)"
  paso "$id: compilar su código (rama main)"
  rm -rf "$DL/$id"; mkdir -p "$DL/$id"
  dl "$GH/$id/archive/refs/heads/main.tar.gz" "$DL/$id.tar.gz" || fallo "no se pudo descargar $id"
  tar -xzf "$DL/$id.tar.gz" -C "$DL/$id" --strip-components=1
  ( cd "$DL/$id" && npm ci --no-audit --no-fund && if [[ $id == johnny5 ]]; then
      npm run bundle && npx electron-builder --linux dir
    else npm run build; fi ) > "$WORK/$id.log" 2>&1 || { tail -30 "$WORK/$id.log"; fallo "no se pudo compilar $id"; }
  if [[ $id == johnny5 ]]; then tar -czf "$DL/mas/$id.tar.gz" -C "$DL/$id/dist" linux-unpacked
  else tar -czf "$DL/mas/$id.tar.gz" -C "$DL/$id" dist; fi
  rm -rf "$DL/$id"
done
if con firmware; then
  dl "$GH/flipperZero/archive/refs/heads/main.tar.gz" "$DL/mas/firmware-flipperzero.tar.gz" || fallo "no se pudo descargar flipperZero"
fi
if con ollama; then
  paso "Ollama (última versión)"
  [[ -f $DL/mas/ollama.tar.zst ]] || dl https://github.com/ollama/ollama/releases/latest/download/ollama-linux-amd64.tar.zst \
    "$DL/mas/ollama.tar.zst" || fallo "no se pudo descargar Ollama"
fi
# los que no tienen otra descarga pública van en la carpeta paquetes/ de este repositorio
PROPIOS=(jarvis mekari facturas veta visor-catalogo esp-flasher firmware)
if algun "${PROPIOS[@]}"; then
  paso "Paquetes de este repositorio"
  PAQUETES="${PAQUETES:-$HERE/paquetes}"
  ( cd "$PAQUETES" && sha256sum -c --quiet SHA256SUMS ) || fallo "los paquetes de $PAQUETES están dañados"
  for id in "${PROPIOS[@]}"; do
    con "$id" || continue
    [[ $id == firmware ]] && id="firmware-nexusled"
    [[ -f $PAQUETES/$id.tar.gz ]] || fallo "falta $id.tar.gz en $PAQUETES"
    cp "$PAQUETES/$id.tar.gz" "$DL/mas/"
  done
fi
if algun cientifico studio facturas esp-flasher && [[ ! -f $DL/mas/python312.tar.gz ]]; then
  PY312="$(url_python)"
  dl "$PY312" "$DL/mas/python312.tar.gz" || fallo "no se pudo descargar el Python portable ($PY312)"
fi

# ------------------------------------------------------------------ sistema live
# casper monta en orden las capas que dicen los puntos del nombre; una capa nueva es lo que cambia
# sobre las anteriores (la parte de arriba de un overlay)
C_SRV=ubuntu-server-minimal.ubuntu-server
C_SUITE=$C_SRV.suite
C_LIVE=$C_SUITE.live
CAPAS=(ubuntu-server-minimal "$C_SRV")
montado=()
desmontar() {  # desmontar [N]: todo, o lo montado después de los N primeros
  local i
  for ((i = ${#montado[@]} - 1; i >= ${1:-0}; i--)); do
    umount "${montado[$i]}" 2>/dev/null || umount -l "${montado[$i]}" 2>/dev/null || true
    unset "montado[$i]"
  done
}
trap desmontar EXIT
montar() { mount "$@" && montado+=("${*: -1}"); }

paso "Sistema de la ISO"
rm -rf "$WORK/iso" "$WORK/capas" "$RAIZ"
mkdir -p "$WORK/iso/casper" "$WORK/iso/boot/grub" "$WORK/capas" "$RAIZ"
extraer=()
for c in "${CAPAS[@]}"; do extraer+=(-extract "/casper/$c.squashfs" "$WORK/capas/$c.squashfs"); done
xorriso -osirrox on -indev "$ISO" "${extraer[@]}" \
  -extract /casper/install-sources.yaml "$WORK/iso/casper/install-sources.yaml" \
  -extract /md5sum.txt "$WORK/iso/md5sum.txt" \
  -extract /boot/grub/grub.cfg "$WORK/iso/boot/grub/grub.cfg" >/dev/null 2>&1 || true
chmod -R u+w "$WORK/iso"
debajo=""   # capas de debajo, de arriba abajo, como las quiere overlay
for c in "${CAPAS[@]}"; do
  [[ -f "$WORK/capas/$c.squashfs" ]] || fallo "la ISO no trae casper/$c.squashfs (¿es una ISO de Ubuntu Server?)"
  mkdir -p "$WORK/capas/$c"
  montar -o loop,ro "$WORK/capas/$c.squashfs" "$WORK/capas/$c"
  debajo="$WORK/capas/$c${debajo:+:$debajo}"
done
ok "$(. "$WORK/capas/ubuntu-server-minimal/etc/os-release" && echo "$PRETTY_NAME")"

if [[ $WITH_PROGRAMADOR == 1 ]]; then
  # Programador (CodeForge) se prepara aquí, fuera del chroot: llama-server portable compilado del
  # llama.cpp que trae su código (vendor/), su Python portable (python-build-standalone 3.12) con las
  # dependencias, y sus lanzadores. Dentro del chroot solo se copia a /opt/suite/programador
  [[ -f $PROGRAMADOR_SRC/installer/install.py ]] || fallo "no encuentro el código de Programador en $PROGRAMADOR_SRC"
  P="$WORK/programador"
  rm -rf "$P" "$WORK/llama-src"
  cp -a "$PROGRAMADOR_SRC" "$P"
  rm -rf "$P/prebuilt" "$P/bin"
  if [[ -n "$PROGRAMADOR_LLAMA" ]]; then
    paso "Programador: llama-server ya compilado ($PROGRAMADOR_LLAMA)"
    cp -a "$PROGRAMADOR_LLAMA" "$P/bin"
  else
    paso "Programador: compilar llama-server portable (variantes de CPU + Vulkan; tarda un rato)"
    for t in cmake g++ glslc; do
      command -v "$t" >/dev/null || fallo "falta $t: sudo apt install cmake ninja-build g++ libvulkan-dev glslc spirv-headers (o --sin-programador)"
    done
    mkdir -p "$WORK/llama-src"
    tar -xJf "$P/vendor/llama.cpp-src.tar.xz" -C "$WORK/llama-src"
    src="$(find "$WORK/llama-src" -mindepth 1 -maxdepth 1 -type d | head -1)"
    sh "$P/installer/build_llama.sh" "$src" linux-x64 > "$WORK/llama-build.log" 2>&1 \
      || { tail -30 "$WORK/llama-build.log"; fallo "no se pudo compilar llama-server para Programador"; }
    mv "$P/prebuilt/linux-x64" "$P/bin"
    rm -rf "$P/prebuilt" "$WORK/llama-src"
  fi
  [[ -x $P/bin/llama-server ]] || fallo "Programador: falta bin/llama-server"

  paso "Programador: Python portable y dependencias"
  if [[ -z "$PROGRAMADOR_PYTHON" ]]; then
    u="$(url_python)"
    PROGRAMADOR_PYTHON="$DL/python-standalone-3.12.tar.gz"
    dl "$u" "$PROGRAMADOR_PYTHON" || fallo "no se pudo descargar el Python portable ($u)"
  fi
  tar -xzf "$PROGRAMADOR_PYTHON" -C "$P"
  # las mismas dependencias que pone su instalador (sin playwright/Chromium: ≈150 MB menos)
  "$P/python/bin/python3" -m pip install -q --disable-pip-version-check --no-warn-script-location \
    requests PyYAML psutil pillow beautifulsoup4 pytest mss pyautogui pyperclip \
    || fallo "no se pudieron instalar las dependencias de Programador"
  # los guiones de pip llevan la ruta de esta carpeta: se cambia por la definitiva
  for f in "$P"/python/bin/*; do
    [[ -f $f && ! -L $f ]] && head -c2 "$f" | grep -q '#!' \
      && sed -i "1s|^#!$P/|#!/opt/suite/programador/|" "$f"
  done
  find "$P/python" -name __pycache__ -prune -exec rm -rf {} +
  # lanzadores como los que escribe installer/install.py (ROOT = carpeta donde está el lanzador)
  cat > "$P/codeforge.sh" <<'LANZ'
#!/bin/sh
# Lanzador portable de CodeForge: funciona aunque muevas la carpeta.
ROOT="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
PY="$ROOT/python/bin/python3"
[ -x "$PY" ] || PY="$(command -v python3)"
export PLAYWRIGHT_BROWSERS_PATH="${PLAYWRIGHT_BROWSERS_PATH:-$ROOT/data/browsers}"
export PYTHONPATH="$ROOT${PYTHONPATH:+:$PYTHONPATH}"
exec "$PY" -m codeforge --config "$ROOT/config.yaml" "$@"
LANZ
  printf '#!/bin/sh\nROOT="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"\necho "Iniciando CodeForge en http://127.0.0.1:7860 …"\nexec "$ROOT/codeforge.sh" webui --open\n' \
    > "$P/CodeForge-WebUI.sh"
  chmod 755 "$P/codeforge.sh" "$P/CodeForge-WebUI.sh"
  rm -rf "$P/vendor" "$P/tests" "$P/installer/android" "$P/installer/android-app"
  "$P/python/bin/python3" -c "import sys; sys.path.insert(0, '$P'); import codeforge, yaml, requests, psutil, PIL" \
    || fallo "Programador no se puede importar"
  ok "$(du -sh "$P" | cut -f1)"
fi

# ------------------------------------------------------------------ chroot
BASE_MONTADA=${#montado[@]}
# abrir_capa CAPA: $RAIZ pasa a ser el sistema con esa capa encima (lo que se escriba queda en ella) y
# listo para entrar con chroot
abrir_capa() {
  mkdir -p "$WORK/capas/$1" "$WORK/capas/$1.tmp"
  # sin redirect_dir ni metacopy: la capa tiene que valer suelta, dentro de un squashfs
  montar -t overlay overlay \
    -o "lowerdir=$debajo,upperdir=$WORK/capas/$1,workdir=$WORK/capas/$1.tmp,index=off,metacopy=off,redirect_dir=off" "$RAIZ"
  # un /dev propio: con el del equipo, lo que instala apt le cambia los permisos (p. ej. a /dev/kvm)
  montar -t tmpfs -o mode=755 tmpfs "$RAIZ/dev"
  local n
  for n in null:3 zero:5 full:7 random:8 urandom:9; do mknod -m 666 "$RAIZ/dev/${n%:*}" c 1 "${n#*:}"; done
  mknod -m 666 "$RAIZ/dev/tty" c 5 0
  ln -s /proc/self/fd "$RAIZ/dev/fd"
  for n in stdin:0 stdout:1 stderr:2; do ln -s "/proc/self/fd/${n#*:}" "$RAIZ/dev/${n%:*}"; done
  mkdir -m 1777 "$RAIZ/dev/shm"
  mkdir "$RAIZ/dev/pts"
  montar -t devpts -o newinstance,ptmxmode=0666,mode=620,gid=5 devpts "$RAIZ/dev/pts"
  ln -s pts/ptmx "$RAIZ/dev/ptmx"
  montar -t proc proc "$RAIZ/proc"
  montar -t sysfs sysfs "$RAIZ/sys"
  montar -t tmpfs tmpfs "$RAIZ/run"
  # red dentro del chroot (apt y pip): /etc/resolv.conf es un enlace a /run, que aquí es temporal
  mkdir -p "$RAIZ/run/systemd/resolve"
  cp -L /etc/resolv.conf "$RAIZ/run/systemd/resolve/stub-resolv.conf"
}
# cerrar_capa CAPA: la comprime en la ISO y la deja de base para la siguiente
cerrar_capa() {
  du -sx --block-size=1 --apparent-size "$RAIZ" | cut -f1 > "$WORK/iso/casper/$1.size"
  chroot "$RAIZ" dpkg-query -W --showformat='${Package}\t${Version}\n' > "$WORK/iso/casper/$1.manifest"
  desmontar "$BASE_MONTADA"
  rm -rf "$WORK/capas/$1.tmp"
  paso "Comprimir la capa $1 (${COMP[1]}; puede tardar un rato)"
  mksquashfs "$WORK/capas/$1" "$WORK/iso/casper/$1.squashfs" "${COMP[@]}" -noappend -no-progress -quiet
  ok "$(du -h "$WORK/iso/casper/$1.squashfs" | cut -f1)"
  debajo="$WORK/capas/$1:$debajo"
}
entrar() {
  chroot "$RAIZ" /usr/bin/env -i HOME=/root PATH=/usr/sbin:/usr/bin:/sbin:/bin TERM=dumb \
    ${http_proxy:+http_proxy="$http_proxy"} ${https_proxy:+https_proxy="$https_proxy"} /bin/bash "$@"
}

abrir_capa "$C_SUITE"
paso "Instalar la suite en el sistema de la ISO"
IN="$RAIZ/tmp/suite-iso"
rm -rf "$IN"
mkdir -p "$IN/proyectos"
# enlace duro si está en el mismo disco (los paquetes grandes no se copian dos veces)
poner() { ln -f "$1" "$2" 2>/dev/null || cp "$1" "$2"; }
poner "$HERRERO_TAR" "$IN/proyectos/herrero.tar.gz"
if [[ $WITH_DIRECTOR == 1 ]]; then
  poner "$DIRECTOR_TAR" "$IN/proyectos/director.tar.gz"
  # director-tui: la lógica de Director de rol (sin Flutter) compilada con Dart como servidor local
  paso "Compilar el motor de director-tui con la lógica de Director de rol"
  if ! command -v dart >/dev/null; then
    DARTV="$(curl -fsSL https://storage.googleapis.com/dart-archive/channels/stable/release/latest/VERSION \
      | grep -o '"version": *"[^"]*"' | cut -d'"' -f4)"
    [[ -n "$DARTV" ]] || fallo "no se pudo saber la última versión de Dart"
    if [[ ! -x $DL/dart-sdk/bin/dart || "$(cat "$DL/dart-sdk/version" 2>/dev/null)" != "$DARTV" ]]; then
      dl "https://storage.googleapis.com/dart-archive/channels/stable/release/$DARTV/sdk/dartsdk-linux-x64-release.zip" \
        "$DL/dart-sdk.zip" || fallo "no se pudo descargar Dart $DARTV"
      rm -rf "$DL/dart-sdk"
      unzip -q "$DL/dart-sdk.zip" -d "$DL"
    fi
    export PATH="$DL/dart-sdk/bin:$PATH"
  fi
  ok "Dart $(dart --version 2>&1 | grep -o '[0-9][0-9.]*' | head -1)"
  DT="$DL/director-tui-build"
  rm -rf "$DT"
  cp -a "$HERE/director-tui" "$DT"
  rm -rf "$DT/.dart_tool" "$DT/build" "$DT/lib/rol"
  bash "$DT/tool/preparar.sh" "$DIRECTOR_SRC"
  (cd "$DT" && dart pub get && dart build cli -t bin/director_api.dart -o build) \
    || fallo "no se pudo compilar el motor de director-tui"
  cp "$DT/lib/rol/VERSION" "$DT/build/bundle/bin/VERSION"
  tar -czf "$IN/proyectos/director-tui.tar.gz" -C "$DT/build/bundle" .
  ok "director-tui: $(du -sh "$DT/build/bundle" | cut -f1) (Rol-master $(cat "$DT/lib/rol/VERSION"))"
fi
if [[ $WITH_INFINITO == 1 ]]; then poner "$INFINITO_BIN" "$IN/proyectos/infinito"; fi
if [[ $WITH_JUEGOS == 1 ]]; then poner "$JUEGOS_TAR" "$IN/proyectos/juegos.tar.gz"; fi
if [[ $WITH_OFICINA == 1 ]]; then poner "$OFICINA_RUN" "$IN/proyectos/oficina.run"; fi
if [[ $WITH_LANGGRAPH == 1 ]]; then poner "$LANGGRAPH_RUN" "$IN/proyectos/langgraph.run"; fi
if [[ $WITH_PROGRAMADOR == 1 ]]; then mv "$WORK/programador" "$IN/proyectos/programador"; fi
for f in "$DL"/mas/*; do
  b="$(basename "$f")"; id="${b%%.*}"; id="${id/#firmware-*/firmware}"
  # «python312» lo usan varios: va si va alguno de ellos
  if [[ $id == python312 ]] && algun cientifico studio facturas esp-flasher || { [[ $id != python312 ]] && con "$id"; }; then
    poner "$f" "$IN/proyectos/$b"
  fi
done
cp -r "$HERE/chroot" "$IN/chroot"
cp -r "$HERE/tui" "$HERE/hud" "$HERE/kiosko" "$HERE/escritorio" "$HERE/apps" "$HERE/docs" "$IN/"
rm -f "$IN"/kiosko/suite-kiosko-{hud,tamano.so}   # se compila dentro, con las bibliotecas de la ISO
cp "$INSTALADOR" "$IN/instalar-ubuntu.sh"
printf 'WITH_NVIDIA=%s\nWITH_MODELS=%s\n' "$WITH_NVIDIA" "$WITH_MODELS" > "$IN/suite-iso.conf"

entrar /tmp/suite-iso/chroot/personalizar.sh
rm -rf "$RAIZ/tmp/suite-iso"
ok "$(du -sxh "$WORK/capas/$C_SUITE" | cut -f1) añadidos"
cerrar_capa "$C_SUITE"

paso "Sesión live"
abrir_capa "$C_LIVE"
mkdir -p "$RAIZ/tmp/suite-iso"
cp "$HERE/chroot/live.sh" "$RAIZ/tmp/suite-iso/"
entrar /tmp/suite-iso/live.sh
rm -rf "$RAIZ/tmp/suite-iso"
cerrar_capa "$C_LIVE"
desmontar
rm -rf "$WORK/capas"

# ------------------------------------------------------------------ instalador y arranque
paso "Instalador y menú de arranque"
# el instalador ofrece (y marca) Ubuntu con la suite; los Ubuntu Server de la ISO original siguen ahí
python3 - "$WORK/iso/casper/install-sources.yaml" "$C_SUITE" "$(cat "$WORK/iso/casper/$C_SUITE.size")" <<'PY' \
  || fallo "no se pudo añadir la suite al instalador"
import sys
from pathlib import Path
f, capa, tam = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
s = f.read_text(encoding="utf-8")
if "\nsources:\n" not in s or "- default: true\n" not in s:
    sys.exit("install-sources.yaml no tiene el formato esperado")
s = s.replace("- default: true\n", "- default: false\n")
s = s.replace("\nsources:\n", f"""
sources:
- default: true
  description:
    en: Text-mode Ubuntu Server with every project of the suite, the LAN panel and the kiosk.
    es: Ubuntu Server en modo texto con todos los proyectos de la suite, el panel de la red local y el kiosko.
  id: suite
  locale_support: locale-only
  name:
    en: Ubuntu + Suite
    es: Ubuntu con la suite
  path: {capa}.squashfs
  size: {tam}
  type: fsimage-layered
  variant: server
""", 1)
f.write_text(s, encoding="utf-8")
PY

# entradas nuevas delante de la del instalador; casper lee de ahí la capa, el usuario y el teclado
python3 - "$WORK/iso/boot/grub/grub.cfg" "$C_LIVE" <<'PY' || fallo "no se pudo cambiar el menú de arranque"
import re, sys
from pathlib import Path
f, capa = Path(sys.argv[1]), sys.argv[2]
s = f.read_text(encoding="utf-8")
m = re.search(r'^menuentry "Try or Install Ubuntu Server"', s, re.M)
if not m:
    sys.exit("grub.cfg no tiene la entrada de Ubuntu Server")
def entrada(titulo, tecla, extra=""):
    return f"""menuentry "{titulo}" --hotkey={tecla} {{
    set gfxpayload=keep
    linux  /casper/vmlinuz layerfs-path={capa}.squashfs username=suite hostname=suite console-setup/layoutcode=es{extra} ---
    initrd /casper/initrd
}}
"""
# «persistent»: casper escribe en la partición «writable» del USB (la crea en el primer arranque) y no en la
# memoria; si no la hay (CD, Ventoy), sigue en memoria como siempre
# la primera es la que arranca sola. La compatible no usa el controlador de la grafica sino la pantalla que
# deja preparada el firmware (simpledrm), que funciona con cualquiera
s = (s[:m.start()].replace("set timeout=30", "set timeout=8")
     + entrada("Suite - Ubuntu live (grafico)", "g", " suite.kiosko persistent")
     + entrada("Suite - Inicio normal (preparar wifi, avatares, modelos...)", "n", " suite.normal persistent")
     + entrada("Suite - Ubuntu live (grafico, modo compatible)", "m", " suite.kiosko nomodeset persistent")
     + entrada("Suite - Ubuntu live (modo texto)", "t", " suite.texto persistent")
     + entrada("Suite - Ubuntu live (grafico, sin los cambios guardados)", "s", " suite.kiosko")
     + 'menuentry "Instalar Ubuntu con la suite en el disco" --hotkey=i' + s[m.end():])
f.write_text(s, encoding="utf-8")
PY

# ------------------------------------------------------------------ ISO
paso "Sumas de comprobación"
mapas=()
while read -r f; do
  f="${f#"$WORK/iso"}"
  mapas+=(-map "$WORK/iso$f" "$f")
done < <(find "$WORK/iso" -type f ! -name md5sum.txt)
( cd "$WORK/iso"
  while read -r f; do
    m="$(md5sum "$f" | cut -d' ' -f1)"
    grep -vF "  $f" md5sum.txt > "$WORK/md5.tmp" || true
    echo "$m  $f" >> "$WORK/md5.tmp"
    mv "$WORK/md5.tmp" md5sum.txt
  done < <(find . -type f ! -name md5sum.txt) )
mapas+=(-map "$WORK/iso/md5sum.txt" /md5sum.txt)

paso "Generar $OUT"
rm -f "$OUT"
xorriso -indev "$ISO" -outdev "$OUT" \
  -compliance iso_9660_level=3 "${mapas[@]}" \
  -boot_image any replay 2>&1 | grep -E 'Writing to|Written to medium|FAILURE|SORRY' || true
[[ -s "$OUT" ]] || fallo "xorriso no generó la ISO"
rm -rf "$WORK/iso"
( cd "$(dirname "$OUT")" && sha256sum "$(basename "$OUT")" > "$(basename "$OUT").sha256" )
paso "Listo: $OUT ($(du -h "$OUT" | cut -f1))"
echo "    Grábala en un USB (p. ej. con  sudo dd if=$OUT of=/dev/sdX bs=4M status=progress oflag=sync,"
echo "    o con balenaEtcher / Ventoy). Al arrancar sale el kiosko gráfico de la suite; el panel de las GUI queda"
echo "    en http://IP-del-equipo/ para cualquier navegador de la red local."
