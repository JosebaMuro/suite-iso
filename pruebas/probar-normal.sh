#!/usr/bin/env bash
# Arranca la ISO como si estuviera grabada en un USB de 32 GB (con su propio GRUB) y comprueba el «Inicio normal»:
#   1. la entrada «Inicio normal» abre el escritorio con «Preparar el equipo»
#   2. lo que se cambia allí (el tema del kiosko) sigue al pasar al kiosko
#   3. apagando y encendiendo con la entrada de siempre, el cambio sigue ahí: se guarda en el USB
#   4. con «sin los cambios guardados» el sistema arranca como de fábrica
# Uso: pruebas/probar-normal.sh ISO CARPETA_DE_RESULTADOS     Necesita lo de probar-iso.sh, y qemu-img.
set -uo pipefail
AQUI="$(cd "$(dirname "$0")" && pwd)"
ISO="$(realpath "${1:?falta la ISO}")"
OUT="$(mkdir -p "${2:?falta la carpeta de resultados}" && cd "$2" && pwd)"
TMP="$(mktemp -d -p "${RUNNER_TEMP:-/tmp}")"
MON="$TMP/monitor"
INFORME="$OUT/informe.md"
ESPERA="${ESPERA:-300}"
FALLOS=0
QEMU=""
trap '[[ -n "$QEMU" ]] && kill "$QEMU" 2>/dev/null; rm -rf "$TMP"' EXIT
nota() { echo "$*" | tee -a "$INFORME"; }
bien() { nota "- ✅ $*"; }
mal() { nota "- ❌ $*"; FALLOS=$((FALLOS + 1)); }
monitor() { echo "$*" | socat - "unix-connect:$MON" >/dev/null 2>&1; }
captura() {
  monitor "screendump $TMP/$1.ppm"; sleep 1
  python3 -c "from PIL import Image; Image.open('$TMP/$1.ppm').save('$OUT/$1.png')" 2>/dev/null
}
escribir() {  # minúsculas, espacios y guiones con el teclado español, y después Intro
  local i c
  for ((i = 0; i < ${#1}; i++)); do
    c="${1:i:1}"
    case "$c" in " ") c=spc ;; -) c=slash ;; esac
    monitor "sendkey $c"; sleep 0.2
  done
  monitor "sendkey ret"
}
enciende() {  # enciende TECLA_DE_LA_ENTRADA
  local i
  qemu-system-x86_64 "${KVM[@]}" -m 4096 -smp 4 -drive "file=$TMP/usb.qcow2,if=none,id=usb" -device qemu-xhci \
    -device usb-storage,drive=usb,bootindex=1 -netdev user,id=n0 -device virtio-net-pci,netdev=n0 \
    -vga std -display none -monitor "unix:$MON,server,nowait" &
  QEMU=$!
  if [[ -n "$1" ]]; then for ((i = 0; i < 40; i++)); do monitor "sendkey $1"; sleep .5; done; fi
}
apaga() {
  local i
  monitor system_powerdown
  for ((i = 0; i < 60; i++)); do kill -0 "$QEMU" 2>/dev/null || break; sleep 1; done
  kill "$QEMU" 2>/dev/null && nota "- ⚠️ no se apagó solo en 60 s"
  wait "$QEMU" 2>/dev/null; QEMU=""
}
espera_ver() {  # espera_ver CAPTURA [escritorio|COLOR]
  local i
  for ((i = 0; i < ESPERA; i += 5)); do
    sleep 4; captura "$1"
    python3 "$AQUI/hud_visible.py" "$OUT/$1.png" "${@:2}" 2>/dev/null && return 0
  done
  return 1
}

if [[ -w /dev/kvm ]]; then KVM=(-enable-kvm -cpu host); else KVM=(-cpu max); fi
qemu-img create -q -f qcow2 -b "$ISO" -F raw "$TMP/usb.qcow2" 32G || { echo "falta qemu-img" >&2; exit 1; }
echo "# Inicio normal y cambios guardados en el USB" > "$INFORME"
[[ ${KVM[0]} == -enable-kvm ]] || nota "- ⚠️ sin KVM: máquina virtual emulada"
nota ""
enciende n
if espera_ver 1-normal escritorio; then
  bien "«Inicio normal» abre el escritorio con «Preparar el equipo»"
  sleep 10; captura 1-normal
  monitor "sendkey ctrl-alt-t"; sleep 8
  escribir "suite-kiosko ajustar paleta oceano"; sleep 3; captura 2-terminal
  escribir "suite-escritorio kiosko"
  if espera_ver 3-kiosko 35b8d6; then bien "del escritorio se pasa al kiosko, con lo que se ha cambiado"; else mal "del escritorio no se llega al kiosko con el cambio"; fi
else
  mal "«Inicio normal» no abre el escritorio en $ESPERA s"
fi
apaga
enciende ""
if espera_ver 4-despues 35b8d6; then bien "al volver a encender, el cambio sigue ahí"; else mal "al volver a encender, el cambio no está"; fi
apaga
enciende s
if espera_ver 5-fabrica; then bien "«sin los cambios guardados» arranca como de fábrica"; else mal "«sin los cambios guardados» no arranca como de fábrica"; fi
apaga
nota ""
if [[ $FALLOS -eq 0 ]]; then nota "**Todo correcto.**"; else nota "**$FALLOS fallos.**"; fi
exit $((FALLOS > 0))
