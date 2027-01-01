#!/usr/bin/env bash
# Prepara los paquetes de los proyectos que no tienen una descarga pública (repositorios privados y apps
# web hechas en conversaciones). construir-iso.sh los toma de la carpeta paquetes/.
#
#   herramientas/paquetes.sh CARPETA_DE_REPOSITORIOS CARPETA_WEB paquetes
#
# CARPETA_DE_REPOSITORIOS: clones de jarvis-offline, facturas-ia, nexusled y m5stickc-plus2-pentest-suite.
# CARPETA_WEB: veta/ y visor-catalogo/, cada una con su index.html (con sus bibliotecas dentro, sin CDN).
# En la de salida tiene que estar ya mekari.tar.gz: el MEKARI-Oficina-IA-linux-x64.tar.gz de su release.
#
# El repositorio y la ISO son públicos. Por eso no van android/ (ahí están las claves de firma), ni tests, ni docs.
set -euo pipefail
R="$(cd "${1:?falta la carpeta de repositorios}" && pwd)"
W="$(cd "${2:?falta la carpeta web}" && pwd)"
S="$(mkdir -p "${3:?falta la carpeta de salida}" && cd "$3" && pwd)"
FUERA=(--exclude=.git --exclude=.github --exclude=android --exclude=android-app --exclude=tests --exclude=docs --exclude=__pycache__
       --exclude='*.jks' --exclude='*.keystore' --exclude='.env' --exclude='*.pem')
paquete() { tar -czf "$S/$1.tar.gz" -C "$(dirname "$2")" "${FUERA[@]}" --transform "s,^$(basename "$2"),$1," "$(basename "$2")"; }
paquete jarvis "$R/jarvis-offline"
paquete facturas "$R/facturas-ia/pc"
paquete esp-flasher "$R/m5stickc-plus2-pentest-suite/flasher-desktop"
paquete firmware-nexusled "$R/nexusled"
paquete veta "$W/veta"
paquete visor-catalogo "$W/visor-catalogo"
[[ -f $S/mekari.tar.gz ]] || { echo "Falta $S/mekari.tar.gz (ver la cabecera)." >&2; exit 1; }
# nada de claves: si aparece algo, no se publica
for f in "$S"/*.tar.gz; do
  if tar -tzf "$f" | grep -iE '\.(jks|keystore|p12|pfx|env)$|(^|/)android/'; then echo "$f trae ficheros que no deben publicarse" >&2; exit 1; fi
  if tar -xzOf "$f" --exclude='*.so*' --exclude='*.bin' | grep -aqE 'sk-ant-[A-Za-z0-9_-]{20}|ghp_[A-Za-z0-9]{30}|AIza[A-Za-z0-9_-]{35}|-----BEGIN (RSA |EC |OPENSSH )?PRIVATE KEY-----$'; then
    echo "$f parece llevar una clave" >&2; exit 1
  fi
done
( cd "$S" && sha256sum ./*.tar.gz | sed 's, \./, ,' > SHA256SUMS && cat SHA256SUMS )
