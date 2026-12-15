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
