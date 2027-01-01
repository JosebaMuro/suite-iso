#!/usr/bin/env bash
# Arranca la ISO en una máquina virtual (QEMU) y comprueba que la suite funciona:
#   · la sesión live llega al menú de la suite en la consola (captura de pantalla)
#   · el panel de la red local (HUD) responde y arranca cada app (web y gráficas por noVNC)
#   · las TUI se abren desde el menú (capturas)
#   · el kiosko abre cada proyecto a pantalla completa, vuelve al HUD con Super+Escape y se personaliza
# Arranca en modo texto; el arranque gráfico, que es el normal, lo comprueba probar-grafico.sh.
# Uso: pruebas/probar-iso.sh ISO CARPETA_DE_RESULTADOS
# Necesita: qemu-system-x86_64, xorriso, socat, curl y python3 con Pillow (para pasar las capturas a PNG).
set -uo pipefail
AQUI="$(cd "$(dirname "$0")" && pwd)"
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
xorriso -osirrox on -indev "$ISO" -extract /casper/vmlinuz "$TMP/vmlinuz" -extract /casper/initrd "$TMP/initrd" \
  >/dev/null 2>&1 || { mal "no se pudo sacar el núcleo de la ISO"; exit 1; }
# sin KVM todo va entre 5 y 50 veces más lento, y el procesador por defecto de QEMU no le vale a numpy
if [[ -w /dev/kvm ]]; then KVM=(-enable-kvm -cpu host); else KVM=(-cpu max); nota "- ⚠️ sin KVM: máquina virtual emulada"; fi
FWD="hostfwd=tcp:127.0.0.1:18080-:80"
for p in $(jq -r ".apps[].puerto_lan" "$AQUI/../hud/apps.json"); do FWD+=",hostfwd=tcp:127.0.0.1:1$p-:$p"; done
qemu-system-x86_64 "${KVM[@]}" -m 8192 -smp 4 -cdrom "$ISO" \
  -kernel "$TMP/vmlinuz" -initrd "$TMP/initrd" \
  -append "layerfs-path=ubuntu-server-minimal.ubuntu-server.suite.live.squashfs username=suite hostname=suite console-setup/layoutcode=es suite.texto suite.prueba console=ttyS0,115200 console=tty0" \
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

CON_TUI="infinito avatares freellmapi oficina programador herrero director langgraph"
comprobar_web() {  # comprobar_web ID URL: que el panel pueda enseñarla en una pestaña
  if curl -sS -m 10 -D - -o /dev/null "$2" | grep -qiE "^x-frame-options|frame-ancestors 'none'"; then mal "$1: no deja que el panel la muestre"; fi
}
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
    [[ $tipo == web ]] && comprobar_web "$id" "$url"
  else
    mal "$id ($tipo): arranca pero no responde en el puerto $puerto"
    curl -fsS -m 10 "http://127.0.0.1:18080/api/registro/$id" > "$OUT/registro-$id.json" 2>/dev/null
  fi
  # las que no tienen TUI que probar después se paran ya: todas a la vez no caben en la memoria
  [[ " $CON_TUI " == *" $id "* ]] || curl -fsS -m 60 -o /dev/null -X POST "http://127.0.0.1:18080/api/apps/$id/parar"
done
# que no falte ninguna de las que tiene que traer la ISO
python3 - "$AQUI/../hud/apps.json" "$OUT/apps.json" <<'PY' && bien "están todos los proyectos" || mal "faltan proyectos en la ISO"
import json, sys
todas, hay = (json.load(open(f)) for f in sys.argv[1:])
faltan = {a["id"] for a in todas["apps"]} - {a["id"] for a in hay}
print("faltan:", *sorted(faltan)) if faltan else None
sys.exit(bool(faltan))
PY
curl -fsS -m 10 http://127.0.0.1:18080/api/apps > "$OUT/apps-arrancadas.json" 2>/dev/null || true

nota ""
nota "## TUI desde el menú de la consola"
# orden del menú: kiosko escritorio herrero director infinito avatares freellmapi juegos oficina langgraph programador
abrir() {  # abrir POSICION NOMBRE ESPERA SALIDA...
  local pos=$1 nombre=$2 espera=$3; shift 3
  tecla home
  for ((i = 0; i < pos; i++)); do tecla down; done
  tecla ret
  sleep "$espera"
  captura "tui-$nombre"
  tecla "$@"
  sleep 5
  captura "tui-$nombre-salida"   # de vuelta en el menú
}
abrir 2 herrero 25 ctrl-c
abrir 3 director 25 ctrl-q
abrir 6 freellmapi 25 ctrl-q
abrir 8 oficina 60 ctrl-q
abrir 9 langgraph 30 ctrl-q
abrir 10 programador 30 ctrl-q
abrir 4 infinito 20 ctrl-c
captura 02-menu-final
nota "- capturas de cada TUI en los artefactos (tui-*.png)"

nota ""
nota "## Kiosko"
es_hud() { python3 "$AQUI/hud_visible.py" "$OUT/$1.png"; }  # es_hud CAPTURA
visible() { grep -a 'kiosko-visible:' "$OUT/serie.log" | tail -1 | tr -d '\r' | awk '{print $2}'; }
esperar_visible() {  # esperar_visible ID|hud|cerrado SEGUNDOS: lo que el propio kiosko dice tener en pantalla
  local i
  for ((i = 0; i < $2; i += 2)); do sleep 2; [[ "$(visible)" == "$1" ]] && return 0; done
  return 1
}
colores() {  # colores CAPTURA: colores distintos, para distinguir una app pintada de una pantalla vacía
  python3 -c "from PIL import Image; print(len(Image.open('$OUT/$1.png').convert('RGB').getcolors(1 << 24)))"
}
colores_de() { python3 -c "from PIL import Image; print(Image.open('$OUT/$1.png').convert('RGB').getpixel((3, 3)))"; }   # color del fondo
esperar_pantalla() {  # esperar_pantalla hud|app CAPTURA SEGUNDOS
  local i
  for ((i = 0; i < $3; i += 3)); do
    sleep 3
    captura "$2" >/dev/null
    if es_hud "$2"; then [[ $1 == hud ]] && return 0; else [[ $1 == app ]] && return 0; fi
  done
  return 1
}
# se empieza con todo parado, como quien enciende el equipo para usar el kiosko
ids="$(python3 -c "import json;print(' '.join(a['id'] for a in json.load(open('$OUT/apps.json'))))" 2>/dev/null)"
for id in $ids; do curl -fsS -m 60 -o /dev/null -X POST "http://127.0.0.1:18080/api/apps/$id/parar"; done
sleep 15
tecla home ret
if esperar_pantalla hud kiosko-00-hud 60; then
  bien "el kiosko se abre desde el menú"
  n=0
  for id in $ids; do
    tecla home
    for ((i = 0; i < n; i++)); do tecla down; done
    n=$((n + 1))
    # la primera captura puede ser del propio HUD con «Abriendo…»: se espera a que deje la pantalla
    tecla ret
    if esperar_visible "$id" 200; then
      sleep 20; captura "kiosko-$id"
      c="$(colores "kiosko-$id")"
      [[ ${c:-0} -ge 12 ]] || mal "kiosko: $id se abre pero no pinta nada ($c colores)"
      # Director de rol tiene fondo pardo: una franja negra abajo es que no ha cogido el tamaño de la pantalla
      if [[ $id == director ]] && ! python3 -c "
import sys
from PIL import Image
im = Image.open('$OUT/kiosko-$id.png').convert('RGB')
sys.exit(all(sum(im.getpixel((x, im.height - 6))) < 6 for x in range(im.width // 4, im.width, 40)))"; then
        mal "kiosko: $id no ocupa toda la pantalla"
      fi
      tecla meta_l-esc
      if esperar_visible hud 30 && esperar_pantalla hud "kiosko-$id-vuelta" 30; then
        bien "kiosko: $id se abre a pantalla completa ($c colores) y Super+Escape vuelve al HUD"
      else
        mal "kiosko: $id se abre, pero no vuelve al HUD"
      fi
    else
      captura "kiosko-$id"
      mal "kiosko: $id no llega a abrir su ventana (en pantalla: $(visible))"
      tecla meta_l-esc; sleep 5
    fi
    tecla delete; sleep 12        # cerrarlo, para que el siguiente empiece con la memoria libre
  done
  # «Personalizar»: se cambia la distribución y el tema, y tiene que verse y quedar guardado
  antes="$(colores_de kiosko-00-hud)"
  tecla end down ret; sleep 3; captura kiosko-90-personalizar
  tecla home right; sleep 2; tecla down right; sleep 2; tecla esc; sleep 3; captura kiosko-91-personalizado
  if [[ "$(colores_de kiosko-91-personalizado)" != "$antes" ]]; then bien "kiosko: el HUD se personaliza desde la pantalla"; else mal "kiosko: «Personalizar» no cambia el HUD"; fi
  captura kiosko-98-final
  # Salir: del último proyecto se baja a las acciones del sistema y se confirma con una segunda pulsación
  tecla end down
  for _ in 1 2 3 4 5; do tecla right; done
  tecla ret ret
  sleep 15
  captura kiosko-99-salida
  if ! esperar_visible cerrado 20; then mal "el kiosko no se cierra"; else bien "al salir se vuelve al menú de la consola"; fi
else
  mal "el kiosko no llega a mostrar el HUD"
fi
nota ""
nota "Memoria en el kiosko (MB: proyecto y su servidor):"
nota ""
python3 - "$OUT/serie.log" <<'PY' | tee -a "$INFORME"
import re, sys
t = open(sys.argv[1], errors="replace").read()
d = {}
for m in re.finditer(r'"([\w-]+)": \{\s*"modo": "(\w+)",\s*"pausada": \w+,\s*"ram_mb": (\d+)', t):
    d[m[1]] = max(d.get(m[1], 0), int(m[3]))
for k, v in d.items():
    print(f"- {k}: {v}")
PY

# una vista general de las capturas del kiosko, también en el registro (en base64) para verla sin bajar los artefactos
python3 - "$OUT" <<'PY' || true
import base64, glob, io, sys
from PIL import Image
f = [x for x in sorted(glob.glob(sys.argv[1] + "/kiosko-*.png")) if "vuelta" not in x]
h = Image.new("RGB", (3 * 520, -(-len(f) // 3) * 325))
for i, x in enumerate(f):
    h.paste(Image.open(x).convert("RGB").resize((512, 320), Image.LANCZOS), (i % 3 * 520, i // 3 * 325))
h.save(sys.argv[1] + "/kiosko-general.jpg", quality=72)
print("@@IMG " + " ".join(x.rsplit("/", 1)[1] for x in f))
b = base64.b64encode(open(sys.argv[1] + "/kiosko-general.jpg", "rb").read()).decode()
for i in range(0, len(b), 4000):
    print("@@B64 " + b[i:i + 4000])
PY
nota ""
if [[ $FALLOS -eq 0 ]]; then nota "**Todo correcto.**"; else nota "**$FALLOS fallos.**"; fi
if [[ $FALLOS -gt 0 ]]; then
  echo "----- diagnóstico del sistema (puerto serie) -----"
  grep -a -A60 "===== kiosko" "$OUT/serie.log" | tail -150
  grep -a -A400 "diagnóstico de la suite" "$OUT/serie.log" | tail -250 || tail -100 "$OUT/serie.log"
fi
monitor "system_powerdown"
sleep 10
exit $((FALLOS > 0))
