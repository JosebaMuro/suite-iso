#!/usr/bin/env bash
# Arranca la ISO como en un equipo de verdad (con su propio GRUB, sin tocar nada) y comprueba que lo que
# acaba en pantalla es la interfaz gráfica: el HUD del kiosko.
#   · BIOS, entrada por defecto
#   · UEFI, entrada por defecto
#   · UEFI, modo compatible (sin el controlador de la gráfica)
# Uso: pruebas/probar-grafico.sh ISO CARPETA_DE_RESULTADOS     Necesita lo de probar-iso.sh, y ovmf.
set -uo pipefail
AQUI="$(cd "$(dirname "$0")" && pwd)"
ISO="$(realpath "${1:?falta la ISO}")"
OUT="$(mkdir -p "${2:?falta la carpeta de resultados}" && cd "$2" && pwd)"
TMP="$(mktemp -d)"
MON="$TMP/monitor"
INFORME="$OUT/informe.md"
ESPERA="${ESPERA:-300}"
FALLOS=0
QEMU=""
trap '[[ -n "$QEMU" ]] && kill "$QEMU" 2>/dev/null; rm -rf "$TMP"' EXIT
nota() { echo "$*" | tee -a "$INFORME"; }
monitor() { echo "$*" | socat - "unix-connect:$MON" >/dev/null 2>&1; }
captura() {
  monitor "screendump $TMP/$1.ppm"; sleep 1
  python3 -c "from PIL import Image; Image.open('$TMP/$1.ppm').save('$OUT/$1.png')" 2>/dev/null
}
# sin KVM todo va entre 5 y 50 veces más lento, y el procesador por defecto de QEMU no le vale a numpy
if [[ -w /dev/kvm ]]; then KVM=(-enable-kvm -cpu host); else KVM=(-cpu max); fi

arranque() {  # arranque NOMBRE TEXTO TECLA [OPCIONES DE QEMU…]
  local nombre=$1 texto=$2 tecla=$3 i; shift 3
  qemu-system-x86_64 "${KVM[@]}" -m 4096 -smp 4 -cdrom "$ISO" -boot d -vga std -display none \
    -monitor "unix:$MON,server,nowait" "$@" &
  QEMU=$!
  # la tecla de la entrada se repite mientras puede estar el menú en pantalla
  if [[ -n "$tecla" ]]; then for ((i = 0; i < 40; i++)); do monitor "sendkey $tecla"; sleep .5; done; fi
  for ((i = 0; i < ESPERA; i += 6)); do
    sleep 5
    captura "$nombre"
    if python3 "$AQUI/hud_visible.py" "$OUT/$nombre.png" 2>/dev/null; then
      nota "- ✅ $texto: sale la interfaz gráfica"
      kill "$QEMU"; wait "$QEMU" 2>/dev/null; QEMU=""
      return
    fi
  done
  nota "- ❌ $texto: la interfaz gráfica no sale en $ESPERA s (captura: $nombre.png)"
  FALLOS=$((FALLOS + 1))
  kill "$QEMU"; wait "$QEMU" 2>/dev/null; QEMU=""
}

echo "# Arranque gráfico de la ISO" > "$INFORME"
[[ ${KVM[0]} == -enable-kvm ]] || nota "- ⚠️ sin KVM: máquina virtual emulada"
nota ""
arranque bios "BIOS" ""
OVMF="$(ls /usr/share/OVMF/OVMF_CODE_4M.fd /usr/share/OVMF/OVMF_CODE.fd 2>/dev/null | head -1)"
if [[ -n "$OVMF" ]]; then
  UEFI=(-machine q35 -drive "if=pflash,format=raw,readonly=on,file=$OVMF" -drive "if=pflash,format=raw,file=$TMP/vars.fd")
  cp "${OVMF/CODE/VARS}" "$TMP/vars.fd"
  arranque uefi "UEFI" "" "${UEFI[@]}"
  arranque compatible "UEFI, modo compatible" m "${UEFI[@]}"
else
  nota "- ❌ falta ovmf: no se ha probado UEFI"; FALLOS=$((FALLOS + 1))
fi
exit $((FALLOS > 0))
