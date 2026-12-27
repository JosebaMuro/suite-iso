#!/usr/bin/env bash
# ISO live de Debian en modo texto (sin escritorio) con la suite ya instalada: Herrero, Director de
# rol (Rol-master), 9000 tokens (Infinito, con FreeLLMAPI y el editor de avatares), Juegos Reunidos,
# Oficina (Agente IA / Nexus-Office), LangGraph Chat y Programador (CodeForge).
# Repositorio: https://github.com/JosebaMuro/suite-iso
#
# Parte de la ISO oficial «Debian live standard» (sin escritorio), abre su sistema
# (live/filesystem.squashfs), instala dentro con apt lo que hace falta (firmware wifi, NetworkManager,
# el servidor gráfico virtual del panel…) y los proyectos en /opt/suite, y vuelve a generar la ISO con
# el mismo arranque (BIOS y UEFI). Así:
#   · en la sesión live la consola abre el menú de la suite con las TUI de todos los proyectos
#   · el kiosko (segunda entrada del arranque, o suite-kiosko) abre los proyectos a pantalla completa en el
#     propio equipo, sin escritorio
#   · las GUI se publican en la red local bajo un único panel (HUD) en http://IP-del-equipo/
#   · el instalador de Debian (menú de arranque «Install») copia al disco el sistema live tal cual, y
#     en el primer arranque del sistema instalado un servicio pone lo que depende del equipo y del
#     usuario: controlador NVIDIA, paquete CUDA y modelos de IA de Herrero (chroot/primer-arranque.sh)
#
#   sudo ./construir-iso.sh                          descarga lo necesario y construye la ISO
#   sudo ./construir-iso.sh --iso debian-live-13.8.0-amd64-standard.iso
#
# Opciones:
#   --iso FICHERO       ISO original de Debian live standard (si no, se descarga y se comprueba su SHA256)
#   --version V         versión de Debian live que descargar (p. ej. 13.8.0; por defecto la actual)
#   --salida FICHERO    ISO resultante (por defecto debian-live-V-suite-amd64.iso)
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
#   --sin-nvidia        el primer arranque no instala el controlador NVIDIA ni CUDA
#   --sin-modelos       el primer arranque no descarga los modelos de IA de Herrero
#   --trabajo CARPETA   carpeta de trabajo (necesita ≈30 GB libres; por defecto ./trabajo-iso)
#   --rapido            squashfs con zstd en vez de xz: construye antes, ISO algo mayor
#
# Necesita Debian o Ubuntu x86-64 con conexión y: sudo apt install xorriso squashfs-tools curl
#   y, para compilar el llama-server de Programador: cmake ninja-build g++ libvulkan-dev glslc spirv-headers
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
GH=https://github.com/JosebaMuro
VERSION=actual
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
WORK="$PWD/trabajo-iso"
COMP=(-comp xz -Xbcj x86)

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
    --sin-nvidia) WITH_NVIDIA=0 ;;
    --sin-modelos) WITH_MODELS=0 ;;
    --trabajo) WORK="${2:?falta la carpeta}"; shift ;;
    --rapido) COMP=(-comp zstd -Xcompression-level 15) ;;
    -h|--help|--ayuda) sed -n '2,49p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) fallo "opción desconocida: $1 (usa --ayuda)" ;;
  esac
  shift
done

[[ $EUID -eq 0 ]] || fallo "ejecútalo con sudo (hace falta para el chroot)"
[[ "$(uname -m)" == x86_64 ]] || fallo "hay que construirla en un equipo x86-64"
for t in xorriso unsquashfs mksquashfs curl unzip sha256sum md5sum chroot; do
  command -v "$t" >/dev/null || fallo "falta $t: sudo apt install xorriso squashfs-tools curl unzip"
done
mkdir -p "$WORK"
WORK="$(cd "$WORK" && pwd)"
RAIZ="$WORK/raiz"
DL="$WORK/descargas"
mkdir -p "$DL"

dl() { curl -fL --retry 3 --retry-delay 5 -o "$2.part" "$1" && mv "$2.part" "$2"; }
# url_asset REPO PATRÓN: enlace de descarga del fichero de la última release que encaja con PATRÓN
url_asset() {
  local auth=()
  [[ -n "${GH_TOKEN:-}" ]] && auth=(-H "Authorization: Bearer $GH_TOKEN")
  curl -fsSL "${auth[@]}" "https://api.github.com/repos/JosebaMuro/$1/releases/latest" \
    | grep -o '"browser_download_url": *"[^"]*"' | cut -d'"' -f4 | grep -E "$2" | head -1
}

# ------------------------------------------------------------------ descargas
if [[ -z "$ISO" ]]; then
  if [[ $VERSION == actual ]]; then
    base="https://cdimage.debian.org/debian-cd/current-live/amd64/iso-hybrid"
  else
    base="https://cdimage.debian.org/cdimage/archive/$VERSION-live/amd64/iso-hybrid"
    curl -fsSI "$base/SHA256SUMS" >/dev/null 2>&1 \
      || base="https://cdimage.debian.org/debian-cd/$VERSION-live/amd64/iso-hybrid"
  fi
  sums="$(curl -fsSL "$base/SHA256SUMS")" || fallo "no se pudo leer $base/SHA256SUMS"
  name="$(awk '$2 ~ /^debian-live-.*-amd64-standard\.iso$/ {print $2; exit}' <<<"$sums")"
  sum="$(awk -v n="$name" '$2==n {print $1; exit}' <<<"$sums")"
  [[ -n "$name" && -n "$sum" ]] || fallo "no encuentro la ISO standard en $base"
  ISO="$DL/$name"
  paso "ISO de Debian live: $name"
  [[ -f "$ISO" ]] || dl "$base/$name" "$ISO" || fallo "no se pudo descargar $base/$name"
  echo "$sum  $ISO" | sha256sum -c --quiet || { rm -f "$ISO"; fallo "la ISO descargada está dañada"; }
  ok "SHA256 correcto"
fi
[[ -f "$ISO" ]] || fallo "no existe $ISO"
DEBV="$(basename "$ISO" | sed -n 's/^debian-live-\([0-9.]*\)-.*/\1/p')"
DEBV="${DEBV:-$VERSION}"
OUT="${OUT:-$PWD/debian-live-$DEBV-suite-amd64.iso}"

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

# ------------------------------------------------------------------ sistema live
# La ISO live de Debian trae todo el sistema en live/filesystem.squashfs; el instalador de Debian
# (live-installer) lo copia al disco, así que lo que se ponga aquí queda también en el sistema instalado
SQ=/live/filesystem.squashfs
paso "Sistema live de la ISO ($SQ)"
rm -rf "$WORK/iso" "$RAIZ"
mkdir -p "$WORK/iso/live" "$WORK/iso/boot/grub" "$WORK/iso/isolinux"
xorriso -osirrox on -indev "$ISO" -extract "$SQ" "$WORK/iso$SQ" \
  -extract /live/filesystem.packages "$WORK/iso/live/filesystem.packages" \
  -extract /md5sum.txt "$WORK/iso/md5sum.txt" -extract /sha256sum.txt "$WORK/iso/sha256sum.txt" \
  -extract /boot/grub/grub.cfg "$WORK/iso/boot/grub/grub.cfg" \
  -extract /isolinux/live.cfg "$WORK/iso/isolinux/live.cfg" >/dev/null 2>&1 || true
[[ -f "$WORK/iso$SQ" ]] || fallo "no se pudo extraer $SQ (¿es una ISO live de Debian?)"
chmod -R u+w "$WORK/iso"
unsquashfs -no-progress -d "$RAIZ" "$WORK/iso$SQ" >/dev/null
rm -f "$WORK/iso$SQ"
ok "Debian $(cat "$RAIZ/etc/debian_version"), $(du -sh "$RAIZ" | cut -f1) descomprimidos"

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
    auth=()
    [[ -n "${GH_TOKEN:-}" ]] && auth=(-H "Authorization: Bearer $GH_TOKEN")
    u="$(curl -fsSL "${auth[@]}" https://api.github.com/repos/astral-sh/python-build-standalone/releases/latest \
        | grep -oE 'https://[^"]*cpython-3\.12\.[0-9]+(\+|%2B)[0-9]+-x86_64-unknown-linux-gnu-install_only\.tar\.gz' \
        | head -1)" || true
    # sin acceso a la API: la versión probada
    [[ -n "$u" ]] || u="https://github.com/astral-sh/python-build-standalone/releases/download/20261009/cpython-3.12.15%2B20261009-x86_64-unknown-linux-gnu-install_only.tar.gz"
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
montado=()
desmontar() {
  local i
  for ((i = ${#montado[@]} - 1; i >= 0; i--)); do umount -l "${montado[$i]}" 2>/dev/null || true; done
  montado=()
}
trap desmontar EXIT
montar() { mount "$@" && montado+=("${*: -1}"); }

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
cp -r "$HERE/chroot" "$IN/chroot"
cp -r "$HERE/tui" "$HERE/hud" "$HERE/kiosko" "$HERE/docs" "$IN/"
rm -f "$IN"/kiosko/suite-kiosko-{hud,tamano.so}   # se compila dentro, con las bibliotecas de la ISO
cp "$INSTALADOR" "$IN/instalar-ubuntu.sh"
printf 'WITH_NVIDIA=%s\nWITH_MODELS=%s\n' "$WITH_NVIDIA" "$WITH_MODELS" > "$IN/suite-iso.conf"

montar --bind /dev "$RAIZ/dev"
montar --bind /dev/pts "$RAIZ/dev/pts"
montar -t proc proc "$RAIZ/proc"
montar -t sysfs sysfs "$RAIZ/sys"
montar -t tmpfs tmpfs "$RAIZ/run"
# red dentro del chroot (apt y pip): el resolv.conf del equipo que construye
mv "$RAIZ/etc/resolv.conf" "$WORK/resolv.conf.iso" 2>/dev/null || true
cp -L /etc/resolv.conf "$RAIZ/etc/resolv.conf"
chroot "$RAIZ" /usr/bin/env -i HOME=/root PATH=/usr/sbin:/usr/bin:/sbin:/bin TERM=dumb \
  /bin/bash /tmp/suite-iso/chroot/personalizar.sh
rm -f "$RAIZ/etc/resolv.conf"
if [[ -e "$WORK/resolv.conf.iso" || -L "$WORK/resolv.conf.iso" ]]; then mv "$WORK/resolv.conf.iso" "$RAIZ/etc/resolv.conf"; fi
desmontar
rm -rf "$RAIZ/tmp/suite-iso"
# lista de paquetes de la ISO (la usa el instalador para saber qué quitar al acabar)
chroot "$RAIZ" dpkg-query -W --showformat='${Package}\t${Version}\n' > "$WORK/iso/live/filesystem.packages"
ok "$(du -sh "$RAIZ" | cut -f1) con la suite"

# ------------------------------------------------------------------ arranque en español
# live-config lee idioma, teclado y zona horaria de la línea de arranque
for f in "$WORK/iso/boot/grub/grub.cfg" "$WORK/iso/isolinux/live.cfg"; do
  [[ -f $f ]] || continue
  sed -i -E '/boot=live/ { /locales=/! s/boot=live components/boot=live components locales=es_ES.UTF-8 keyboard-layouts=es timezone=Europe\/Madrid/ }' "$f"
  sed -i 's/Live system (amd64)/Suite · Debian live (modo texto)/; s/\^Live system (amd64)/^Suite · Debian live (modo texto)/' "$f"
done

# segunda entrada del arranque: la misma sesión live, que abre directamente el kiosko gráfico
python3 - "$WORK/iso/boot/grub/grub.cfg" "$WORK/iso/isolinux/live.cfg" <<'PY' || fallo "no se pudo añadir la entrada del kiosko al arranque"
import re, sys
from pathlib import Path
grub, isolinux = map(Path, sys.argv[1:])
def duplica(f, patron):
    s = f.read_text(encoding="utf-8")
    m = re.search(patron, s, re.S | re.M)
    if not m:
        return False
    b = m[0]
    n = b.replace("(modo texto)", "(kiosko gráfico)").replace("boot=live components", "boot=live components suite.kiosko")
    n = re.sub(r"--hotkey=\w", "--hotkey=k", n)
    n = re.sub(r"(?m)^label (\S+)", r"label \1-kiosko", n)
    n = re.sub(r"(?m)^\s*menu default\n", "", n).replace("^Suite", "Suite").replace("kiosko gráfico", "^kiosko gráfico" if "menu label" in n else "kiosko gráfico")
    if "suite.kiosko" not in n:
        return False
    f.write_text(s[:m.end()] + n + s[m.end():], encoding="utf-8")
    return True
ok = grub.exists() and duplica(grub, r'^menuentry "Suite · Debian live \(modo texto\)".*?^\}\n')
if isolinux.exists() and not duplica(isolinux, r"^label \S+\n(?:(?!^label ).)*?menu label \^?Suite · Debian live \(modo texto\)(?:(?!^label ).)*"):
    print("  aviso: isolinux no tiene la entrada del kiosko (arranque BIOS): está en el menú de la suite", file=sys.stderr)
sys.exit(not ok)
PY

# ------------------------------------------------------------------ squashfs e ISO
paso "Comprimir el sistema live (${COMP[1]}; tarda un rato)"
mksquashfs "$RAIZ" "$WORK/iso$SQ" "${COMP[@]}" -noappend -no-progress -quiet
rm -rf "$RAIZ"
ok "$(du -h "$WORK/iso$SQ" | cut -f1)"

paso "Sumas de comprobación"
mapas=()
while read -r f; do
  f="${f#"$WORK/iso"}"
  mapas+=(-map "$WORK/iso$f" "$f")
done < <(find "$WORK/iso" -type f ! -name md5sum.txt ! -name sha256sum.txt)
( cd "$WORK/iso"
  while read -r f; do
    m="$(md5sum "$f" | cut -d' ' -f1)"; s="$(sha256sum "$f" | cut -d' ' -f1)"
    [[ -f md5sum.txt ]] && sed -i "s|^[0-9a-f]*  ${f//./\\.}\$|$m  $f|" md5sum.txt
    [[ -f sha256sum.txt ]] && sed -i "s|^[0-9a-f]*  ${f//./\\.}\$|$s  $f|" sha256sum.txt
  done < <(find . -type f ! -name md5sum.txt ! -name sha256sum.txt) )
for f in md5sum.txt sha256sum.txt; do
  [[ -f "$WORK/iso/$f" ]] && mapas+=(-map "$WORK/iso/$f" "/$f")
done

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
echo "    o con balenaEtcher / Ventoy). Al arrancar sale el menú de la suite; el panel de las GUI queda"
echo "    en http://IP-del-equipo/ para cualquier navegador de la red local."
