#!/usr/bin/env bash
# Instala la ISO en un disco virtual (QEMU) con las respuestas del instalador ya puestas, arranca el
# sistema instalado y comprueba que trae la suite: interfaz gráfica al entrar, panel y apps.
# Uso: pruebas/probar-instalacion.sh ISO CARPETA_DE_RESULTADOS
# Necesita lo mismo que probar-iso.sh, y openssl. Sin KVM tarda horas.
set -uo pipefail
AQUI="$(cd "$(dirname "$0")" && pwd)"
ISO="$(realpath "${1:?falta la ISO}")"
OUT="$(mkdir -p "${2:?falta la carpeta de resultados}" && cd "$2" && pwd)"
TMP="$(mktemp -d -p "${RUNNER_TEMP:-/tmp}")"
MON="$TMP/monitor"
INFORME="$OUT/informe.md"
FALLOS=0
CLAVE=suite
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
escribir() {  # minúsculas, y después Intro
  local i
  for ((i = 0; i < ${#1}; i++)); do monitor "sendkey ${1:i:1}"; sleep 0.3; done
  monitor "sendkey ret"
}

echo "# Instalación de la ISO en QEMU" > "$INFORME"
nota ""

mkdir "$TMP/semilla"
: > "$TMP/semilla/meta-data"
cat > "$TMP/semilla/user-data" <<FIN
#cloud-config
autoinstall:
  version: 1
  locale: es_ES.UTF-8
  keyboard: {layout: es}
  timezone: Europe/Madrid
  source: {id: suite, search_drivers: false}
  storage: {layout: {name: direct}}
  identity:
    hostname: equipo
    username: prueba
    password: "$(openssl passwd -6 "$CLAVE")"
  updates: security
  late-commands:
    # en la prueba no se descargan los modelos de IA
    - sed -i 's/^WITH_MODELS=.*/WITH_MODELS=0/' /target/etc/suite-iso.conf
  shutdown: poweroff
FIN
xorriso -as mkisofs -quiet -V CIDATA -J -r -o "$TMP/semilla.iso" "$TMP/semilla" 2>/dev/null
xorriso -osirrox on -indev "$ISO" -extract /casper/vmlinuz "$TMP/vmlinuz" -extract /casper/initrd "$TMP/initrd" \
  >/dev/null 2>&1 || { mal "no se pudo sacar el núcleo de la ISO"; exit 1; }
truncate -s 80G "$TMP/disco.img"
# sin KVM todo va entre 5 y 50 veces más lento, y el procesador por defecto de QEMU no le vale a numpy
if [[ -w /dev/kvm ]]; then KVM=(-enable-kvm -cpu host); else KVM=(-cpu max); nota "- ⚠️ sin KVM: máquina virtual emulada"; fi
COMUN=("${KVM[@]}" -m 8192 -smp 4 -drive "file=$TMP/disco.img,format=raw,if=virtio,cache=unsafe,discard=unmap"
       -device virtio-net-pci,netdev=n0 -vga std -display none -monitor "unix:$MON,server,nowait")

nota "## Instalador"
qemu-system-x86_64 "${COMUN[@]}" -netdev user,id=n0 \
  -drive "file=$ISO,format=raw,if=virtio,readonly=on" \
  -drive "file=$TMP/semilla.iso,format=raw,if=virtio,readonly=on" \
  -kernel "$TMP/vmlinuz" -initrd "$TMP/initrd" -append "autoinstall console=tty0 console=ttyS0,115200" \
  -serial "file:$OUT/instalador.log" -no-reboot &
QEMU=$!
for ((i = 0; i < 4500; i += 10)); do
  kill -0 "$QEMU" 2>/dev/null || break
  sleep 10
  # cuándo acaba cada fase, para saber en qué se va el tiempo
  fase="$(grep -aoE 'start: +subiquity/Install/install/[^:]*' "$OUT/instalador.log" 2>/dev/null | tail -1 | sed 's/.*install\///')"
  [[ "$fase" == "${ultima:-}" ]] || { ultima="$fase"; echo "    $((i / 60)) min: $fase" | tee -a "$INFORME"; }
  (( i % 300 == 290 )) && captura "instalador-$((i / 300))"
done
if kill -0 "$QEMU" 2>/dev/null; then
  captura instalador-final
  mal "el instalador no termina en 75 minutos"
  tail -60 "$OUT/instalador.log"
  exit 1
fi
wait "$QEMU"; QEMU=""
bien "el instalador termina y apaga el equipo ($((i / 60)) min, $(du -h "$TMP/disco.img" | cut -f1) en el disco)"

nota ""
nota "## Sistema instalado"
FWD="hostfwd=tcp:127.0.0.1:18080-:80"
for p in $(jq -r ".apps[].puerto_lan" "$AQUI/../hud/apps.json"); do FWD+=",hostfwd=tcp:127.0.0.1:1$p-:$p"; done
qemu-system-x86_64 "${COMUN[@]}" -netdev "user,id=n0,$FWD" -serial "file:$OUT/instalado.log" &
QEMU=$!
ok=0
for ((i = 0; i < 480; i += 5)); do
  curl -fsS -m 5 -o /dev/null http://127.0.0.1:18080/ 2>/dev/null && { ok=1; break; }
  sleep 5
done
if [[ $ok == 1 ]]; then
  bien "arranca desde el disco y el panel responde en el puerto 80"
else
  captura instalado-sin-panel
  mal "el sistema instalado no responde en el puerto 80 tras 8 minutos"
  exit 1
fi
curl -fsS -m 10 http://127.0.0.1:18080/api/sistema > "$OUT/sistema.json" 2>/dev/null || true
python3 - "$OUT/sistema.json" <<'PY' && bien "el panel sabe que no es una sesión live" || mal "el panel cree que es una sesión live"
import json, sys
sys.exit(json.load(open(sys.argv[1])).get("live") is not False)
PY
# una app web y una gráfica, con el usuario que creó el instalador
for par in "$(curl -fsS -m 10 http://127.0.0.1:18080/api/apps | python3 -c "
import json, sys
a = json.load(sys.stdin)
for t in ('web', 'x'):
    x = next(x for x in a if x['tipo'] == t)
    print(x['id'], x['puerto'], '/vnc.html' if t == 'x' else '/')")"; do
  while read -r id puerto ruta; do
    curl -fsS -m 300 -o /dev/null -X POST "http://127.0.0.1:18080/api/apps/$id/arrancar"
    r=1
    for _ in $(seq 48); do curl -fsS -m 5 -o /dev/null "http://127.0.0.1:1$puerto$ruta" 2>/dev/null && { r=0; break; }; sleep 5; done
    if [[ $r == 0 ]]; then bien "$id arranca y se ve por el puerto $puerto"; else mal "$id no responde en el puerto $puerto"; fi
  done <<<"$par"
done
captura instalado-acceso
escribir prueba; sleep 3; escribir "$CLAVE"
ok=0
for _ in $(seq 20); do
  sleep 4; captura instalado-kiosko
  python3 "$AQUI/hud_visible.py" "$OUT/instalado-kiosko.png" 2>/dev/null && { ok=1; break; }
done
if [[ $ok == 1 ]]; then bien "al entrar con el usuario creado sale la interfaz gráfica"; else mal "al entrar con el usuario creado no sale la interfaz gráfica"; fi

nota ""
if [[ $FALLOS -eq 0 ]]; then nota "**Todo correcto.**"; else nota "**$FALLOS fallos.**"; fi
monitor system_powerdown
sleep 10
exit $((FALLOS > 0))
