#!/usr/bin/env bash
# Solo con «suite.prueba» en la línea del núcleo (la prueba en máquina virtual): vuelca el
# estado del panel y de nginx al puerto serie para ver desde fuera por qué algo no arranca.
for vuelta in 1 2 3 4 5 6; do
  sleep 60
  {  # se abre el puerto serie en cada vuelta: la consola de acceso (getty) lo cuelga al arrancar
  echo "===== diagnóstico de la suite ($vuelta) $(date -Is)"
  systemctl --no-pager --failed
  systemctl --no-pager status suite-hud.service nginx.service | head -60
  journalctl -b --no-pager -u suite-hud -u nginx -n 60
  ss -ltnp | head -40
  curl -sS -m 5 -o /dev/null -w 'panel local: %{http_code}\n' http://127.0.0.1/
  curl -sS -m 5 -o /dev/null -w 'api local: %{http_code}\n' http://127.0.0.1/api/apps
  ip -brief addr
  } >/dev/ttyS0 2>&1
done
# después, el kiosko: qué hay abierto, cuánto ocupa y sus mensajes
u="$(getent passwd | awk -F: '$3>=1000 && $3<60000 && $7 !~ /(nologin|false)$/ {print $1; exit}')"
h="$(getent passwd "$u" | cut -d: -f6)"
for n in $(seq 2400); do
  sleep 3
  # la prueba sigue por aquí qué hay en pantalla de verdad
  v="$(runuser -u "$u" -- env XDG_RUNTIME_DIR="/run/user/$(id -u "$u")" suite-kiosko estado 2>/dev/null | jq -r '.visible' 2>/dev/null)"
  echo "kiosko-visible: ${v:-cerrado}" >/dev/ttyS0
  [[ $((n % 5)) == 0 ]] && pgrep -x sway >/dev/null || continue
  {
  echo "===== kiosko $(date -Is)"
  runuser -u "$u" -- env XDG_RUNTIME_DIR="/run/user/$(id -u "$u")" suite-kiosko estado
  ps -o rss=,comm= -C sway,Xwayland,suite-kiosko-hu,suite-kiosko-hud; pgrep -af 'kiosko.py _sesion' | head -1
  free -m | sed -n 2p
  dmesg | grep -aiE 'invalid opcode|segfault|killed process' | tail -5
  for f in "$h"/.local/state/suite-kiosko/*.log; do echo "--- $f"; tail -n 12 "$f"; done
  } >/dev/ttyS0 2>&1
done
