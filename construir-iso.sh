#!/usr/bin/env bash
# ISO de Ubuntu MATE con la suite ya instalada: Herrero, Director de rol (Rol-master),
# 9000 tokens (Infinito, con FreeLLMAPI), Juegos Reunidos, Oficina (Agente IA / Nexus-Office),
# LangGraph Chat y Programador (CodeForge, repositorio JosebaMuro/Programador).
# Repositorio: https://github.com/JosebaMuro/suite-iso
#
# Parte de la ISO oficial de Ubuntu MATE, abre la capa base de su sistema (casper/minimal.squashfs),
# instala dentro los proyectos en /opt/suite con sus accesos en el menú y vuelve a generar la ISO
# con el mismo arranque (BIOS y UEFI, Secure Boot). Así:
#   · en la sesión live («Probar Ubuntu MATE») ya se pueden usar las aplicaciones
#   · al instalar se copian al disco tal cual, y en el primer arranque del sistema instalado
#     un servicio pone lo que depende del equipo y del usuario: controlador NVIDIA, paquete
#     CUDA y modelos de IA de Herrero (chroot/primer-arranque.sh)
#
#   sudo ./construir-iso.sh                          descarga lo necesario y construye la ISO
#   sudo ./construir-iso.sh --iso ubuntu-mate-24.04.5-desktop-amd64.iso
#
# Opciones:
#   --iso FICHERO       ISO original de Ubuntu MATE (si no, se descarga y se comprueba su SHA256)
#   --version V         versión de Ubuntu MATE que descargar (por defecto 24.04.5)
#   --salida FICHERO    ISO resultante (por defecto ubuntu-mate-V-suite-amd64.iso)
#   --herrero TAR       Herrero-linux-x64.tar.gz ya descargado
#   --director TAR      DirectorDeRol-linux-x64.tar.gz ya descargado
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
#   --sin-juegos        no incluir Juegos Reunidos (≈80 MB menos)
#   --sin-oficina       no incluir Oficina (≈1,8 GB menos)
#   --sin-langgraph     no incluir LangGraph Chat (≈170 MB menos)
#   --sin-programador   no incluir Programador (CodeForge; ≈150 MB menos y sin compilar llama.cpp)
#   --sin-nvidia        el primer arranque no instala el controlador NVIDIA ni CUDA
#   --sin-modelos       el primer arranque no descarga los modelos de IA de Herrero
#   --trabajo CARPETA   carpeta de trabajo (necesita ≈25 GB libres; por defecto ./trabajo-iso)
#   --rapido            squashfs con zstd en vez de xz: construye antes, ISO algo mayor
#
# Necesita Ubuntu o Debian x86-64 con: sudo apt install xorriso squashfs-tools curl python3-pip
#   y, para compilar el llama-server de Programador: cmake ninja-build g++ libvulkan-dev glslc spirv-headers
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
GH=https://github.com/JosebaMuro
VERSION=24.04.5
ISO=""
OUT=""
HERRERO_TAR=""
DIRECTOR_TAR=""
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
    -h|--help|--ayuda) sed -n '2,43p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) fallo "opción desconocida: $1 (usa --ayuda)" ;;
  esac
  shift
done

[[ $EUID -eq 0 ]] || fallo "ejecútalo con sudo (hace falta para el chroot)"
[[ "$(uname -m)" == x86_64 ]] || fallo "hay que construirla en un equipo x86-64"
for t in xorriso unsquashfs mksquashfs curl sha256sum md5sum chroot; do
  command -v "$t" >/dev/null || fallo "falta $t: sudo apt install xorriso squashfs-tools curl"
done
if [[ $WITH_JUEGOS == 1 ]]; then
  python3 -m pip --version >/dev/null 2>&1 || fallo "falta pip para preparar Juegos: sudo apt install python3-pip (o --sin-juegos)"
fi
OUT="${OUT:-$PWD/ubuntu-mate-$VERSION-suite-amd64.iso}"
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
  base="https://cdimage.ubuntu.com/ubuntu-mate/releases/$VERSION/release"
  name="ubuntu-mate-$VERSION-desktop-amd64.iso"
  ISO="$DL/$name"
  paso "ISO de Ubuntu MATE $VERSION"
  [[ -f "$ISO" ]] || dl "$base/$name" "$ISO" || fallo "no se pudo descargar $base/$name"
  sum="$(curl -fsSL "$base/SHA256SUMS" | awk -v n="*$name" '$2==n || $2==substr(n,2) {print $1}')"
  [[ -n "$sum" ]] || fallo "no encuentro el SHA256 de $name"
  echo "$sum  $ISO" | sha256sum -c --quiet || { rm -f "$ISO"; fallo "la ISO descargada está dañada"; }
  ok "SHA256 correcto"
fi
[[ -f "$ISO" ]] || fallo "no existe $ISO"

if [[ -z "$INSTALADOR" ]]; then
  paso "Instalador completo de la suite (scripts/instalar-ubuntu.sh de Herrero)"
  INSTALADOR="$DL/instalar-ubuntu.sh"
  dl "https://raw.githubusercontent.com/JosebaMuro/Herrero/main/scripts/instalar-ubuntu.sh" "$INSTALADOR" \
    || fallo "no se pudo descargar instalar-ubuntu.sh de Herrero"
fi
if [[ -z "$HERRERO_TAR" ]]; then
  paso "Herrero para Linux (última versión publicada)"
  HERRERO_TAR="$DL/Herrero-linux-x64.tar.gz"
  dl "$GH/Herrero/releases/latest/download/Herrero-linux-x64.tar.gz" "$HERRERO_TAR" \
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

# ------------------------------------------------------------------ sistema live
# Ubuntu MATE 24.04 trae el sistema por capas: minimal.squashfs (base) + minimal.standard
# (instalación completa) + minimal.standard.live (solo live). Se modifica la capa base, así las
# apps se ven en la sesión live y quedan en las dos opciones de instalación. Las ISO antiguas
# traen un único casper/filesystem.squashfs.
listado="$(xorriso -indev "$ISO" -find /casper -type f 2>/dev/null)"
if grep -q "'/casper/minimal.squashfs'" <<<"$listado"; then CAPA=minimal
elif grep -q "'/casper/filesystem.squashfs'" <<<"$listado"; then CAPA=filesystem
else fallo "no encuentro el sistema live en /casper: $(grep -o "'/casper/[^']*squashfs'" <<<"$listado" | tr '\n' ' ')"; fi
SQ=/casper/$CAPA.squashfs
paso "Sistema live de la ISO ($SQ)"
rm -rf "$WORK/iso" "$RAIZ"
mkdir -p "$WORK/iso/casper"
extra=()
for f in /md5sum.txt /casper/SHA256SUMS /casper/install-sources.yaml /casper/$CAPA.size /casper/filesystem.size; do
  grep -q "'$f'" <<<"$listado$(printf "\n'/md5sum.txt'")" && extra+=(-extract "$f" "$WORK/iso$f")
done
xorriso -osirrox on -indev "$ISO" -extract "$SQ" "$WORK/iso$SQ" "${extra[@]}" >/dev/null 2>&1 || true
[[ -f "$WORK/iso$SQ" ]] || fallo "no se pudo extraer $SQ"
chmod -R u+w "$WORK/iso"
unsquashfs -no-progress -d "$RAIZ" "$WORK/iso$SQ" >/dev/null
rm -f "$WORK/iso$SQ"
antes="$(du -sx --block-size=1 "$RAIZ" | cut -f1)"
ok "$(du -sh "$RAIZ" | cut -f1) descomprimidos"

if [[ $WITH_JUEGOS == 1 ]]; then
  # Juegos es Python: sus dependencias se bajan aquí como wheels para la versión de Python de la
  # ISO y dentro del chroot se instalan sin red en un venv propio
  pyv="$(chroot "$RAIZ" python3 -c 'import sys; print("%d.%d" % sys.version_info[:2])')" \
    || fallo "la ISO no trae python3 (hace falta para Juegos; usa --sin-juegos)"
  paso "Dependencias de Juegos para Python $pyv"
  WHEELS="$WORK/wheels-juegos"
  rm -rf "$WHEELS" "$WORK/juegos-src"
  mkdir -p "$WHEELS" "$WORK/juegos-src"
  tar -xzf "$JUEGOS_TAR" -C "$WORK/juegos-src"
  src="$(find "$WORK/juegos-src" -mindepth 1 -maxdepth 1 -type d | head -1)"
  python3 -m pip wheel -q --no-deps -w "$WHEELS" "$src" || fallo "no se pudo preparar el paquete de Juegos"
  rm -rf "$WORK/juegos-src"
  python3 -m pip download -q --only-binary=:all: --implementation cp --python-version "$pyv" \
    --platform manylinux_2_28_x86_64 --platform manylinux_2_17_x86_64 --platform manylinux2014_x86_64 \
    -d "$WHEELS" pip "$(ls "$WHEELS"/juegos_linux-*.whl)" \
    || fallo "no se pudieron descargar las dependencias de Juegos"
  ok "$(ls "$WHEELS" | wc -l) paquetes"
fi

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
mkdir -p "$IN/proyectos"
# enlace duro si está en el mismo disco (los paquetes grandes no se copian dos veces)
poner() { ln -f "$1" "$2" 2>/dev/null || cp "$1" "$2"; }
poner "$HERRERO_TAR" "$IN/proyectos/herrero.tar.gz"
if [[ $WITH_DIRECTOR == 1 ]]; then poner "$DIRECTOR_TAR" "$IN/proyectos/director.tar.gz"; fi
if [[ $WITH_INFINITO == 1 ]]; then poner "$INFINITO_BIN" "$IN/proyectos/infinito"; fi
if [[ $WITH_JUEGOS == 1 ]]; then
  poner "$JUEGOS_TAR" "$IN/proyectos/juegos.tar.gz"
  cp -r "$WHEELS" "$IN/proyectos/wheels-juegos"
fi
if [[ $WITH_OFICINA == 1 ]]; then poner "$OFICINA_RUN" "$IN/proyectos/oficina.run"; fi
if [[ $WITH_LANGGRAPH == 1 ]]; then poner "$LANGGRAPH_RUN" "$IN/proyectos/langgraph.run"; fi
if [[ $WITH_PROGRAMADOR == 1 ]]; then mv "$WORK/programador" "$IN/proyectos/programador"; fi
cp "$HERE/chroot/personalizar.sh" "$HERE/chroot/primer-arranque.sh" \
   "$HERE/chroot/suite-primer-arranque.service" "$IN/"
cp "$INSTALADOR" "$IN/instalar-ubuntu.sh"
printf 'WITH_NVIDIA=%s\nWITH_MODELS=%s\n' "$WITH_NVIDIA" "$WITH_MODELS" > "$IN/suite-iso.conf"

montar --bind /dev "$RAIZ/dev"
montar -t proc proc "$RAIZ/proc"
montar -t sysfs sysfs "$RAIZ/sys"
chroot "$RAIZ" /bin/bash /tmp/suite-iso/personalizar.sh
desmontar
rm -rf "$RAIZ/tmp/suite-iso"
despues="$(du -sx --block-size=1 "$RAIZ" | cut -f1)"
delta=$((despues - antes))
ok "$((delta / 1024 / 1024)) MB añadidos"

# ------------------------------------------------------------------ squashfs e ISO
paso "Comprimir el sistema live (${COMP[1]}; tarda un rato)"
mksquashfs "$RAIZ" "$WORK/iso$SQ" "${COMP[@]}" -noappend -no-progress -quiet
rm -rf "$RAIZ"
ok "$(du -h "$WORK/iso$SQ" | cut -f1)"

paso "Tamaños y sumas de comprobación"
( cd "$WORK/iso/casper"
  # espacio que necesita el instalador: se suma lo añadido
  for f in "$CAPA.size" filesystem.size; do
    [[ -f $f ]] && echo $(($(cat "$f") + delta)) > "$f"
  done
  if [[ -f install-sources.yaml ]]; then
    awk -v d="$delta" '/^  size: [0-9]+$/ {print "  size: " ($2 + d); next} {print}' install-sources.yaml > i.tmp
    mv i.tmp install-sources.yaml
  fi
  if [[ -f SHA256SUMS ]]; then
    s="$(sha256sum "$CAPA.squashfs" | cut -d' ' -f1)"
    sed -i "s|^[0-9a-f]* \*$CAPA.squashfs\$|$s *$CAPA.squashfs|" SHA256SUMS
  fi )
mapas=()
while read -r f; do
  f="${f#"$WORK/iso"}"
  mapas+=(-map "$WORK/iso$f" "$f")
done < <(find "$WORK/iso" -type f ! -name md5sum.txt)
if [[ -f "$WORK/iso/md5sum.txt" ]]; then
  ( cd "$WORK/iso"
    while read -r f; do
      s="$(md5sum "$f" | cut -d' ' -f1)"
      sed -i "s|^[0-9a-f]*  ${f//./\\.}\$|$s  $f|" md5sum.txt
    done < <(find . -type f ! -name md5sum.txt) )
  mapas+=(-map "$WORK/iso/md5sum.txt" /md5sum.txt)
fi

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
echo "    o con balenaEtcher / Ventoy). En la sesión live, las aplicaciones de la suite están en el menú."
