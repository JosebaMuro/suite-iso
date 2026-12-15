#!/usr/bin/env bash
# Arranca la ISO en una máquina virtual (QEMU) y comprueba que la suite funciona:
#   · la sesión live llega al menú de la suite en la consola (captura de pantalla)
#   · el panel de la red local (HUD) responde y arranca cada app (web y gráficas por noVNC)
#   · las TUI se abren desde el menú (capturas)
# Uso: pruebas/probar-iso.sh ISO CARPETA_DE_RESULTADOS
# Necesita: qemu-system-x86_64, xorriso, socat, curl y python3 con Pillow (para pasar las capturas a PNG).
set -uo pipefail
ISO="$(realpath "${1:?falta la ISO}")"
OUT="$(mkdir -p "${2:?falta la carpeta de resultados}" && cd "$2" && pwd)"
TMP="$(mktemp -d)"
MON="$TMP/monitor"
INFORME="$OUT/informe.md"
FALLOS=0

nota() { echo "$*" | tee -a "$INFORME"; }
bien() { nota "- ✅ $*"; }
mal() { nota "- ❌ $*"; FALLOS=$((FALLOS + 1)); }
monitor() { echo "$*" | socat - "unix-connect:$MON" >/dev/null 2>&1; }
captura() {  # captura NOMBRE
  monitor "screendump $TMP/$1.ppm"
  sleep 1
  python3 -c "from PIL import Image; Image.open('$TMP/$1.ppm').save('$OUT/$1.png')" 2>/dev/null \
    && echo "    captura: $1.png"
}
tecla() { for k in "$@"; do monitor "sendkey $k"; sleep 0.4; done; }
escribir() {  # escribir TEXTO (solo letras, números, espacio, guion y punto)
  local t="$1" i c
  for ((i = 0; i < ${#t}; i++)); do
    c="${t:i:1}"
    case "$c" in
      " ") tecla spc ;; "-") tecla minus ;; ".") tecla dot ;; "/") tecla slash ;;
      *) tecla "$c" ;;
    esac
  done
}
esperar_url() {  # esperar_url URL SEGUNDOS
  local i
  for ((i = 0; i < $2; i += 5)); do
    curl -fsS -m 5 -o /dev/null "$1" 2>/dev/null && return 0
    sleep 5
  done
  return 1
}

echo "# Prueba de la ISO en QEMU" > "$INFORME"
nota ""
nota "ISO: $(basename "$ISO") ($(du -h "$ISO" | cut -f1))"
nota ""

# arranque directo del sistema live (sin el menú de GRUB): núcleo e initrd de la propia ISO
xorriso -osirrox on -indev "$ISO" -extract /live/vmlinuz "$TMP/vmlinuz" -extract /live/initrd.img "$TMP/initrd" \
  >/dev/null 2>&1 || { mal "no se pudo sacar el núcleo de la ISO"; exit 1; }
KVM=(); [[ -w /dev/kvm ]] && KVM=(-enable-kvm -cpu host)
FWD="hostfwd=tcp:127.0.0.1:18080-:80"
for p in 8101 8102 8103 8104 8105 8111 8112 8113 8114; do FWD+=",hostfwd=tcp:127.0.0.1:1$p-:$p"; done
qemu-system-x86_64 "${KVM[@]}" -m 8192 -smp 4 -cdrom "$ISO" \
  -kernel "$TMP/vmlinuz" -initrd "$TMP/initrd" \
  -append "boot=live components suite.prueba console=tty0 console=ttyS0,115200 locales=es_ES.UTF-8 keyboard-layouts=es timezone=Europe/Madrid" \
  -netdev "user,id=n0,$FWD" -device virtio-net-pci,netdev=n0 \
  -vga std -display none -monitor "unix:$MON,server,nowait" -serial "file:$OUT/serie.log" &
QEMU=$!
trap 'kill $QEMU 2>/dev/null; rm -rf "$TMP"' EXIT

nota "## Arranque"
if esperar_url http://127.0.0.1:18080/ 600; then
  bien "el sistema live arranca y el panel de la red local responde en el puerto 80"
else
  mal "el panel de la red local no responde tras 10 minutos"
fi
sleep 20
captura 01-menu

nota ""
nota "## Panel de la red local (HUD)"
curl -fsS -m 10 http://127.0.0.1:18080/api/apps > "$OUT/apps.json" 2>/dev/null \
  && bien "API del panel: $(python3 -c "import json;print(len(json.load(open('$OUT/apps.json'))))" ) apps" \
  || mal "la API del panel no responde"
curl -fsS -m 10 http://127.0.0.1:18080/api/sistema > "$OUT/sistema.json" 2>/dev/null || true
for id in $(python3 -c "import json;print(' '.join(a['id'] for a in json.load(open('$OUT/apps.json'))))" 2>/dev/null); do
  info="$(python3 -c "import json;a=[x for x in json.load(open('$OUT/apps.json')) if x['id']=='$id'][0];print(a.get('tipo'), a.get('puerto'), True)")"
  read -r tipo puerto instalada <<<"$info"
  r="$(curl -fsS -m 300 -X POST "http://127.0.0.1:18080/api/apps/$id/arrancar" 2>&1)"
  if [[ $? -ne 0 ]]; then
    mal "$id: no arranca ($r)"
    curl -fsS -m 10 "http://127.0.0.1:18080/api/registro/$id" > "$OUT/registro-$id.json" 2>/dev/null
    continue
  fi
  url="http://127.0.0.1:1$puerto/"
  [[ $tipo == x ]] && url="http://127.0.0.1:1$puerto/vnc.html"
  if esperar_url "$url" 240; then
    bien "$id ($tipo): arranca y se ve por el puerto $puerto"
  else
    mal "$id ($tipo): arranca pero no responde en el puerto $puerto"
    curl -fsS -m 10 "http://127.0.0.1:18080/api/registro/$id" > "$OUT/registro-$id.json" 2>/dev/null
  fi
done
curl -fsS -m 10 http://127.0.0.1:18080/api/apps > "$OUT/apps-arrancadas.json" 2>/dev/null || true

nota ""
nota "## TUI desde el menú de la consola"
# orden del menú: herrero director infinito avatares freellmapi juegos oficina langgraph programador
abrir() {  # abrir POSICION NOMBRE ESPERA SALIDA...
  local pos=$1 nombre=$2 espera=$3; shift 3
  tecla home
  for ((i = 0; i < pos; i++)); do tecla down; done
  tecla ret
  sleep "$espera"
  captura "tui-$nombre"
  tecla "$@"
  sleep 4
  tecla ret   # «Pulsa Intro para volver» si la TUI lo pide
  sleep 2
}
abrir 0 herrero 25 ctrl-c
abrir 1 director 25 ctrl-q
abrir 4 freellmapi 25 ctrl-q
abrir 6 oficina 60 ctrl-q
abrir 7 langgraph 30 ctrl-q
abrir 8 programador 30 ctrl-q
abrir 2 infinito 20 ctrl-c
captura 02-menu-final
nota "- capturas de cada TUI en los artefactos (tui-*.png)"

nota ""
if [[ $FALLOS -eq 0 ]]; then nota "**Todo correcto.**"; else nota "**$FALLOS fallos.**"; fi
if [[ $FALLOS -gt 0 ]]; then
  echo "----- diagnóstico del sistema (puerto serie) -----"
  grep -a -A400 "diagnóstico de la suite" "$OUT/serie.log" | tail -250 || tail -100 "$OUT/serie.log"
fi
monitor "system_powerdown"
sleep 10
exit $((FALLOS > 0))
