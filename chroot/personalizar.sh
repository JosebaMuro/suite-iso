#!/usr/bin/env bash
# Se ejecuta DENTRO del chroot del sistema de la ISO de Ubuntu Server (la capa de la suite); lo
# llama construir-iso.sh, con red. Deja un Ubuntu en modo texto con:
#   · firmware para casi cualquier tarjeta wifi, NetworkManager (nmtui) y los paquetes de los proyectos
#   · los proyectos de la suite en /opt/suite, con sus órdenes en /usr/local/bin
#   · las TUI de todos los proyectos y el menú «suite», que se abre al entrar en la consola
#   · el panel único (HUD) que publica las GUI en la red local: http://IP-del-equipo/
#   · el kiosko (suite-kiosko): los proyectos a pantalla completa en el propio equipo, sin escritorio
# Lo que se pone aquí está en la sesión live y en el sistema instalado (el instalador copia este sistema).
#
#   /tmp/suite-iso/proyectos/herrero.tar.gz   Efesto-linux-x64.tar.gz
#   /tmp/suite-iso/proyectos/director.tar.gz  DirectorDeRol-linux-x64.tar.gz (opcional) y director-tui.tar.gz (su motor)
#   /tmp/suite-iso/proyectos/infinito         infinito-linux-x64, 9000 tokens con FreeLLMAPI (opcional)
#   /tmp/suite-iso/proyectos/juegos.tar.gz    juegos-linux.tar.gz (opcional)
#   /tmp/suite-iso/proyectos/oficina.run      Nexus-Office-V-linux-x86_64.run (opcional)
#   /tmp/suite-iso/proyectos/langgraph.run    LangGraph-Chat_V_amd64.run (opcional)
#   /tmp/suite-iso/proyectos/programador/     CodeForge ya preparado por construir-iso.sh (opcional)
#   /tmp/suite-iso/proyectos/…                los demás proyectos: ver chroot/mas-proyectos.sh (todos opcionales)
#   /tmp/suite-iso/tui/ hud/ kiosko/ escritorio/ apps/ docs/ chroot/    lo de este repositorio
#   /tmp/suite-iso/instalar-ubuntu.sh, suite-iso.conf
set -euo pipefail
export LC_ALL=C.UTF-8 DEBIAN_FRONTEND=noninteractive NEEDRESTART_SUSPEND=1
export PATH=/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin   # construir-iso.sh entra sin /usr/local/bin
IN=/tmp/suite-iso
SUITE=/opt/suite

paso() { echo -e "\e[1;36m  [chroot] $*\e[0m"; }
falla() { echo "  [chroot] Error: $*" >&2; exit 1; }

# ------------------------------------------------------------------ paquetes
paso "Paquetes de Ubuntu (firmware wifi, red, panel de la LAN y lo que necesitan los proyectos)"
# que apt no arranque servicios dentro del chroot
printf '#!/bin/sh\nexit 101\n' > /usr/sbin/policy-rc.d
chmod 755 /usr/sbin/policy-rc.d
# el repositorio del CD solo existe cuando se instala desde él: se aparta mientras tanto
[[ -f /etc/apt/sources.list.d/cdrom.sources ]] && mv /etc/apt/sources.list.d/cdrom.sources /root/cdrom.sources
instalados() { dpkg-query -W -f '${db:Status-Abbrev}${Package}\n' | sed -n 's/^ii //p' | sort; }
apt-get update -qq
kver="$(ls /lib/modules | sort -V | tail -1)"
paquetes=(
  # wifi: linux-firmware trae casi todos los fabricantes (Intel, Realtek, MediaTek, Atheros, Broadcom,
  # Marvell, TI…); aparte van los que Ubuntu tiene en su propio paquete
  linux-firmware firmware-ath9k-htc firmware-carl9170 atmel-firmware firmware-sof-signed bluez-firmware
  wireless-regdb wpasupplicant iw rfkill network-manager usb-modeswitch modemmanager
  # consola y TUI
  locales console-setup kbd gpm whiptail dialog less nano htop
  python3 python3-venv python3-pip python3-textual python3-httpx python3-websockets python3-yaml
  python3-pygame python3-numpy python3-pil
  poppler-utils xdg-user-dirs
  curl wget jq unzip zip xz-utils pciutils usbutils sudo git ubuntu-drivers-common ca-certificates openssl
  # sonido (voces de Director, música, juegos) y multimedia (vídeos de los avatares)
  alsa-utils pipewire-audio wireplumber mpv ffmpeg
  # lo que necesitan las apps gráficas (Flutter, Tauri, pygame) aunque se vean por el panel
  libgtk-3-0t64 libsecret-1-0 libgstreamer1.0-0 gstreamer1.0-plugins-base gstreamer1.0-plugins-good
  gstreamer1.0-alsa gstreamer1.0-pipewire gstreamer1.0-libav libwebkit2gtk-4.1-0 libayatana-appindicator3-1
  libgl1-mesa-dri libegl1 libgles2 libglu1-mesa mesa-vulkan-drivers libvulkan1 libsdl2-2.0-0
  fonts-dejavu fonts-noto-core fonts-noto-color-emoji dbus-x11 at-spi2-core xdg-utils zenity dosbox
  # panel de la LAN: servidor gráfico virtual por app, VNC en el navegador (noVNC) y nginx
  xvfb xauth x11vnc novnc websockify openbox x11-xserver-utils xdotool nginx-light
  # kiosko: compositor mínimo, terminal para el modo texto, teclado en pantalla, brillo y ventana web (WebKitGTK)
  sway swaybg xwayland foot wvkbd brightnessctl python3-gi gir1.2-gtk-3.0 gir1.2-webkit2-4.1
  # «Inicio normal»: un escritorio Xfce con lo justo para preparar el equipo
  xserver-xorg-core xserver-xorg-input-libinput xserver-xorg-legacy xinit xfce4-session xfwm4 xfce4-panel
  xfdesktop4 xfce4-settings xfce4-terminal xfce4-notifyd xfce4-power-manager xfce4-pulseaudio-plugin thunar
  thunar-volman gvfs gvfs-backends network-manager-applet nm-connection-editor mate-polkit mousepad
  pavucontrol epiphany-browser ristretto xarchiver elementary-xfce-icon-theme greybird-gtk-theme
  # lo que piden los demás proyectos (mas-proyectos.sh)
  tesseract-ocr tesseract-ocr-spa espeak-ng libnss3 libxss1 libxtst6 libxft2 libasound2t64 zstd
)
apt-get install -y -qq --no-install-recommends "${paquetes[@]}" >/dev/null
# Broadcom BCM43xx (controlador wl): se compila para el núcleo de la ISO (sus cabeceras ya vienen); si
# falla, se sigue sin él
if apt-get install -y -qq --no-install-recommends broadcom-sta-dkms >/dev/null 2>&1 \
    && ls /lib/modules/"$kver"/updates/dkms/wl.ko* >/dev/null 2>&1; then
  echo "  controlador Broadcom wl compilado para $kver"
  # wl y los controladores libres de Broadcom no conviven: wl solo para las tarjetas que no tienen otro
  rm -f /etc/modprobe.d/broadcom-sta-dkms.conf
else
  echo "  aviso: no se pudo compilar broadcom-sta (se sigue sin el controlador wl)" >&2
  apt-get purge -y -qq broadcom-sta-dkms >/dev/null 2>&1 || true
  apt-get autoremove -y -qq >/dev/null || true
fi
# la clave con la que dkms firma los módulos la crea cada equipo: no se reparte una en la ISO
rm -rf /var/lib/shim-signed/mok /var/lib/dkms/mok.*
# el sistema no arranca servicios gráficos ni nginx por su cuenta: los lleva el panel
systemctl disable nginx.service >/dev/null 2>&1 || true
rm -f /etc/nginx/sites-enabled/default

paso "Idioma español"
locale-gen es_ES.UTF-8 >/dev/null
update-locale LANG=es_ES.UTF-8 >/dev/null 2>&1 || true

paso "Red: NetworkManager gestiona cable y wifi (nmtui)"
# Ubuntu Server lleva la red con systemd-networkd; netplan se la pasa entera a NetworkManager, también
# la que configure el instalador
cat > /etc/netplan/00-suite.yaml <<'NP'
# Suite: NetworkManager gestiona todas las redes (suite-wifi, nmtui)
network:
  version: 2
  renderer: NetworkManager
NP
chmod 600 /etc/netplan/00-suite.yaml
systemctl disable systemd-networkd.service systemd-networkd.socket systemd-networkd-wait-online.service \
  >/dev/null 2>&1 || true
mkdir -p /etc/NetworkManager/conf.d
cat > /etc/NetworkManager/conf.d/10-suite.conf <<'NM'
[device]
wifi.scan-rand-mac-address=no
NM
# por defecto Ubuntu Server deja el cable fuera de NetworkManager: un fichero vacío con este nombre lo anula
: > /etc/NetworkManager/conf.d/10-globally-managed-devices.conf
systemctl enable NetworkManager.service >/dev/null 2>&1 || true

# ------------------------------------------------------------------ proyectos
instalar_bundle() { # instalar_bundle ID TAR
  local id="$1" tar="$2" tmp top
  tmp="$(mktemp -d)"
  tar -xzf "$tar" -C "$tmp"
  top="$(find "$tmp" -mindepth 1 -maxdepth 1 -type d | head -1)"
  [[ -n "$top" ]] || falla "el paquete $tar está vacío"
  rm -rf "${SUITE:?}/$id"
  mkdir -p "$SUITE"
  mv "$top" "$SUITE/$id"
  rm -rf "$tmp"
  chown -R root:root "$SUITE/$id"
  chmod -R a+rX "$SUITE/$id"
}
mkdir -p "$SUITE"

if [[ -f $IN/proyectos/herrero.tar.gz ]]; then
  paso "Herrero en $SUITE/herrero"
  instalar_bundle herrero "$IN/proyectos/herrero.tar.gz"
  [[ -x $SUITE/herrero/herrero-tui ]] || falla "el paquete de Herrero no trae herrero-tui"
  ln -sfn "$SUITE/herrero" /opt/herrero
  ln -sf "$SUITE/herrero/herrero-tui" /usr/local/bin/herrero-tui
  [[ -x $SUITE/herrero/herrero ]] && ln -sf "$SUITE/herrero/herrero" /usr/local/bin/herrero
fi

if [[ -f $IN/proyectos/director.tar.gz ]]; then
  paso "Director de rol en $SUITE/director"
  instalar_bundle director "$IN/proyectos/director.tar.gz"
  exe="$(find "$SUITE/director" -maxdepth 1 -type f -executable ! -name '*.so*' | head -1)"
  [[ -n "$exe" ]] || falla "el paquete de Director de rol no trae ejecutable"
  ln -sf "$exe" /usr/local/bin/director-de-rol
fi

if [[ -f $IN/proyectos/infinito ]]; then
  # 9000 tokens: un solo binario con Node.js y FreeLLMAPI pegados al final; la primera vez que
  # cada usuario lo abre los descomprime, sin internet, en su ~/.infinito. El mismo binario es el
  # editor de avatares (infinito avatares)
  paso "9000 tokens (Infinito), FreeLLMAPI y el editor de avatares en $SUITE/infinito"
  rm -rf "${SUITE:?}/infinito"
  mkdir -p "$SUITE/infinito"
  install -m 0755 "$IN/proyectos/infinito" "$SUITE/infinito/infinito"
  "$SUITE/infinito/infinito" version
  ln -sf "$SUITE/infinito/infinito" /usr/local/bin/infinito
  cat > /usr/local/bin/freellmapi <<'WRAP'
#!/bin/sh
# FreeLLMAPI de la suite (lo trae 9000 tokens · Infinito): API compatible con OpenAI en
# http://localhost:3001/v1. Su panel está en el HUD de la red local; en la consola, freellmapi-tui.
exec /usr/local/bin/infinito serve "$@"
WRAP
  printf '#!/bin/sh\n# Editor de avatares de 9000 tokens (Infinito Avatares) en http://127.0.0.1:8687\nexec /usr/local/bin/infinito avatares --no-open "$@"\n' \
    > /usr/local/bin/infinito-avatares
  chmod 755 /usr/local/bin/freellmapi /usr/local/bin/infinito-avatares
fi

if [[ -f $IN/proyectos/juegos.tar.gz ]]; then
  paso "Juegos Reunidos en $SUITE/juegos"
  instalar_bundle juegos "$IN/proyectos/juegos.tar.gz"
  # pygame, numpy y Pillow son los de Ubuntu: pygame no publica paquetes para su versión de Python
  python3 -m venv --system-site-packages "$SUITE/juegos/venv"
  "$SUITE/juegos/venv/bin/pip" install -q --disable-pip-version-check --no-warn-script-location "$SUITE/juegos"
  "$SUITE/juegos/venv/bin/python" -c 'import pygame, numpy, PIL, juegos_linux' >/dev/null
  find "$SUITE/juegos/venv" -name __pycache__ -prune -exec rm -rf {} +
  chmod -R a+rX "$SUITE/juegos"
  for b in juegos juegos-tui juegos-x11; do
    printf '#!/bin/sh\nJUEGOS_DATOS=%s/juegos/datos exec %s/juegos/venv/bin/%s "$@"\n' "$SUITE" "$SUITE" "$b" \
      > "/usr/local/bin/$b"
    chmod 755 "/usr/local/bin/$b"
  done
fi

if [[ -f $IN/proyectos/oficina.run ]]; then
  # Oficina (Agente IA, antes Nexus-Office): el .run trae Python, dependencias y motores de IA para
  # cualquier gráfica; se instala sin red y sin limpiar, para que sirva en cualquier equipo. Los
  # datos van en la carpeta de cada usuario (NEXUS_DATA_DIR)
  paso "Oficina (Agente IA / Nexus-Office) en $SUITE/oficina"
  rm -rf "${SUITE:?}/oficina"
  mkdir -p "$SUITE/oficina"
  linea="$(awk '/^__NEXUS_ARCHIVE__$/{print NR + 1; exit 0}' "$IN/proyectos/oficina.run")"
  [[ -n "$linea" ]] || falla "el instalador de Oficina no tiene el formato esperado"
  tail -n +"$linea" "$IN/proyectos/oficina.run" | tar -xz -C "$SUITE/oficina" --strip-components=1
  ( cd "$SUITE/oficina" && HOME=/root NEXUS_DATA_DIR=/tmp/suite-iso/nexus-datos \
      bash ./install.sh --offline --skip-extras --modelos=no --no-clean </dev/null )
  rm -rf "$SUITE/oficina/data" "$SUITE/oficina/.cache/hardware-report.json" \
    /root/.local/share/applications/nexus-office.desktop
  [[ -x $SUITE/oficina/venv/bin/python3 ]] || falla "Oficina no se instaló"
  chown -R root:root "$SUITE/oficina"
  chmod -R a+rX "$SUITE/oficina"
  cat > /usr/local/bin/oficina <<'WRAP'
#!/bin/sh
# Oficina (Agente IA / Nexus-Office) de la suite. Sin argumentos arranca su servidor en
# http://127.0.0.1:8775 (en la red local, por el HUD); con argumentos son los de «python -m nexus»
# (chat, terminal, bolsa, modelos, motores…). En la consola: oficina-tui.
# Los datos y los modelos de cada usuario van en ~/.local/share/nexus-office.
export NEXUS_DATA_DIR="${NEXUS_DATA_DIR:-$HOME/.local/share/nexus-office}"
export PYTHONFAULTHANDLER=1   # si se cierra de golpe, el registro dice dónde
cd /opt/suite/oficina || exit 1   # como su start.sh: el paquete nexus está en esa carpeta
[ $# -eq 0 ] && set -- run
exec ./venv/bin/python3 -m nexus "$@"
WRAP
  chmod 755 /usr/local/bin/oficina
fi

if [[ -f $IN/proyectos/langgraph.run ]]; then
  # LangGraph Chat: el .run trae un AppImage (Tauri, con el servidor del agente ya empaquetado).
  # Se descomprime aquí; la configuración y los datos van en ~/.config/LangGraphChat de cada usuario
  paso "LangGraph Chat en $SUITE/langgraph-chat"
  rm -rf "${SUITE:?}/langgraph-chat"
  tmp="$(mktemp -d)"
  linea="$(awk '/^__PAYLOAD_BELOW__$/{print NR + 1; exit 0}' "$IN/proyectos/langgraph.run")"
  [[ -n "$linea" ]] || falla "el instalador de LangGraph Chat no tiene el formato esperado"
  tail -n +"$linea" "$IN/proyectos/langgraph.run" | tar -xz -C "$tmp"
  chmod +x "$tmp/LangGraphChat.AppImage"
  ( cd "$tmp" && ./LangGraphChat.AppImage --appimage-extract >/dev/null )
  mv "$tmp/squashfs-root" "$SUITE/langgraph-chat"
  rm -rf "$tmp"
  chown -R root:root "$SUITE/langgraph-chat"
  chmod -R a+rX "$SUITE/langgraph-chat"
  [[ -x $SUITE/langgraph-chat/AppRun ]] || falla "LangGraph Chat no trae AppRun"
  # AppRun busca sus ganchos junto a sí mismo ($0): un envoltorio, no un enlace simbólico
  rm -f /usr/local/bin/langgraph-chat
  printf '#!/bin/sh\nexec "%s/langgraph-chat/AppRun" "$@"\n' "$SUITE" > /usr/local/bin/langgraph-chat
  chmod 755 /usr/local/bin/langgraph-chat
  srv="$(find "$SUITE/langgraph-chat" -type f -name lgchat-server -perm -u+x | head -1)"
  [[ -n "$srv" ]] || falla "LangGraph Chat no trae el servidor del agente (lgchat-server)"
  # servidor del agente sin la ventana (lo usan langgraph-tui y la app); escucha en 127.0.0.1:2024
  printf '#!/bin/sh\nexec "%s" "$@"\n' "$srv" > /usr/local/bin/lgchat-server
  chmod 755 /usr/local/bin/lgchat-server
  LD_LIBRARY_PATH="$SUITE/langgraph-chat/usr/lib" ldd "$SUITE/langgraph-chat/usr/bin/langgraph-chat" \
    | grep 'not found' && falla "faltan bibliotecas para LangGraph Chat"
fi

if [[ -d $IN/proyectos/programador ]]; then
  # Programador (CodeForge): el programa, su Python y llama-server quedan compartidos en
  # /opt/suite/programador; cada usuario tiene su carpeta ~/CodeForge (configuración, modelos, datos y
  # workspace) con enlaces al resto, que crea el lanzador la primera vez
  paso "Programador (CodeForge) en $SUITE/programador"
  rm -rf "${SUITE:?}/programador"
  cp -a "$IN/proyectos/programador" "$SUITE/programador"
  chown -R root:root "$SUITE/programador"
  chmod -R a+rX "$SUITE/programador"
  LD_LIBRARY_PATH="$SUITE/programador/bin" ldd "$SUITE/programador/bin/llama-server" \
    | grep 'not found' && falla "faltan bibliotecas para el llama-server de Programador"
  "$SUITE/programador/bin/llama-server" --version >/dev/null 2>&1 \
    || falla "el llama-server de Programador no arranca"
  PYTHONPATH="$SUITE/programador" "$SUITE/programador/python/bin/python3" -c 'import codeforge, yaml, requests, psutil, PIL'
  cat > /usr/local/bin/programador <<'WRAP'
#!/bin/sh
# Programador (CodeForge) de la suite. Sin argumentos arranca la WebUI (http://127.0.0.1:7860; en la
# red local, por el HUD); con argumentos son los de codeforge (run "tarea", chat, doctor, setup
# --model…). En la consola: programador-tui. Los datos de cada usuario van en ~/CodeForge.
B=/opt/suite/programador
H="${CODEFORGE_HOME:-$HOME/CodeForge}"
if [ ! -e "$H/codeforge.sh" ]; then
  mkdir -p "$H/data" "$H/workspace" "$H/models" || exit 1
  for f in "$B"/*; do
    n="$(basename "$f")"
    case "$n" in config.yaml|data|workspace|models) ;; *) ln -sfn "$f" "$H/$n" ;; esac
  done
  [ -e "$H/config.yaml" ] || cp "$B/config.yaml" "$H/config.yaml"
fi
cd "$H" || exit 1
[ $# -gt 0 ] && exec ./codeforge.sh "$@"
exec ./codeforge.sh webui
WRAP
  chmod 755 /usr/local/bin/programador
fi

bash "$IN/chroot/mas-proyectos.sh"

paso "Comprobar las bibliotecas de los ejecutables"
falta=0
# solo los bundles de Flutter: Infinito es estático y Oficina y Juegos traen su propio Python
bundles=()
for d in "$SUITE/herrero" "$SUITE/director"; do [[ -d $d ]] && bundles+=("$d"); done
if [[ ${#bundles[@]} -gt 0 ]]; then
  while read -r b; do
    if LD_LIBRARY_PATH="$(dirname "$b")/lib:$(dirname "$b")" ldd "$b" 2>/dev/null | grep 'not found'; then
      echo "  ^ en $b" >&2; falta=1
    fi
  done < <(find "${bundles[@]}" -maxdepth 2 -type f \( -name '*.so*' -o -perm -u+x \) ! -name 'libdartjni.so' \
             -exec sh -c 'head -c4 "$1" | grep -q ELF' _ {} \; -print)
fi
# (libdartjni.so pide libjvm.so: es de Android y en Linux no se carga)
[[ $falta == 0 ]] || falla "faltan bibliotecas en la ISO para los bundles"

# ------------------------------------------------------------------ TUI, menú y panel
paso "TUI de la suite en $SUITE/tui"
rm -rf "${SUITE:?}/tui"
cp -r "$IN/tui" "$SUITE/tui"
find "$SUITE/tui" -name __pycache__ -prune -exec rm -rf {} +
for t in freellmapi-tui oficina-tui langgraph-tui programador-tui; do
  printf '#!/bin/sh\nexport PYTHONPATH=%s/tui${PYTHONPATH:+:$PYTHONPATH}\nexec python3 -m suite_tui.%s "$@"\n' \
    "$SUITE" "${t%-tui}" > "/usr/local/bin/$t"
  chmod 755 "/usr/local/bin/$t"
done
PYTHONPATH="$SUITE/tui" python3 -c 'import suite_tui.freellmapi, suite_tui.oficina, suite_tui.langgraph, suite_tui.programador' \
  || falla "las TUI de la suite no se pueden importar"
install -m 0755 "$SUITE/tui/suite" /usr/local/bin/suite
install -m 0755 "$SUITE/tui/suite-wifi" /usr/local/bin/suite-wifi

if [[ -f $IN/proyectos/director-tui.tar.gz ]]; then
  # motor de director-tui: la logica de Director de rol (sin Flutter) compilada con Dart; usa los mismos
  # datos y ajustes que la app grafica
  paso "TUI de Director de rol (director-tui)"
  rm -rf "${SUITE:?}/director-tui"
  mkdir -p "$SUITE/director-tui"
  tar -xzf "$IN/proyectos/director-tui.tar.gz" -C "$SUITE/director-tui"
  # las bibliotecas vienen duplicadas (libx.so y libx.so.0): una queda como enlace
  for f in "$SUITE"/director-tui/lib/*.so.0; do
    [[ -f $f ]] || continue
    b="${f%.0}"
    if cmp -s "$f" "$b"; then ln -sf "$(basename "$f")" "$b"; fi
  done
  [[ -x $SUITE/director-tui/bin/director_api ]] || falla "director-tui no trae su motor"
  if LD_LIBRARY_PATH="$SUITE/director-tui/lib" ldd "$SUITE/director-tui/bin/director_api" | grep -q 'not found'; then
    falla "al motor de director-tui le faltan bibliotecas"
  fi
  cat > /usr/local/bin/director-tui <<FIN
#!/bin/sh
# Director de rol en modo texto: misma logica y mismos datos que la app grafica
export DIRECTOR_API="$SUITE/director-tui/bin/director_api"
export DIRECTOR_GUI="$SUITE/director"
export DIRECTOR_FREELLMAPI="\${DIRECTOR_FREELLMAPI:-$SUITE/director/freellmapi}"
export DIRECTOR_RECURSOS="$SUITE/director/data/flutter_assets"
export PYTHONPATH=$SUITE/tui\${PYTHONPATH:+:\$PYTHONPATH}
exec python3 -m suite_tui.director "\$@"
FIN
  chmod 0755 /usr/local/bin/director-tui
  PYTHONPATH="$SUITE/tui" python3 -c 'import suite_tui.director' || falla "la TUI de Director de rol no carga"
fi

paso "Panel de la red local (HUD) en $SUITE/hud"
rm -rf "${SUITE:?}/hud"
cp -r "$IN/hud" "$SUITE/hud"
chmod 755 "$SUITE/hud/lanzar" "$SUITE/hud/hud.py" "$SUITE/hud/suite-hud" "$SUITE/hud/suite-diagnostico.sh"
ln -sf "$SUITE/hud/suite-hud" /usr/local/bin/suite-hud
python3 "$SUITE/hud/hud.py" --nginx > /etc/nginx/conf.d/suite-hud.conf
mkdir -p /etc/suite
nginx -t -q || falla "la configuración de nginx del panel no es válida"
install -m 0644 "$SUITE/hud/suite-hud.service" /etc/systemd/system/suite-hud.service
install -m 0644 "$SUITE/hud/suite-app@.service" /etc/systemd/system/suite-app@.service
install -m 0644 "$SUITE/hud/suite-diagnostico.service" /etc/systemd/system/suite-diagnostico.service
mkdir -p /etc/systemd/system/multi-user.target.wants
for u in suite-hud suite-diagnostico; do
  ln -sf "/etc/systemd/system/$u.service" "/etc/systemd/system/multi-user.target.wants/$u.service"
done
# si nginx cae, que vuelva
mkdir -p /etc/systemd/system/nginx.service.d
printf '[Service]\nRestart=on-failure\nRestartSec=3\n' > /etc/systemd/system/nginx.service.d/suite.conf

paso "Kiosko en $SUITE/kiosko"
rm -rf "${SUITE:?}/kiosko"
cp -r "$IN/kiosko" "$SUITE/kiosko"
# el HUD se compila aquí, con las bibliotecas de este Ubuntu; después se quita lo que solo hacía falta para eso
antes="$(instalados)"
apt-get install -y -qq --no-install-recommends gcc libc6-dev pkgconf libsdl2-dev libwayland-dev >/dev/null
bash "$SUITE/kiosko/instalar.sh" --solo-compilar || falla "no se pudo compilar el HUD del kiosko"
mapfile -t nuevos < <(comm -13 <(echo "$antes") <(instalados))
if [[ ${#nuevos[@]} -gt 0 ]]; then
  apt-mark auto "${nuevos[@]}" >/dev/null
  apt-get autoremove -y -qq --purge >/dev/null
fi
bash "$SUITE/kiosko/instalar.sh" --sin-paquetes --sin-compilar || falla "el kiosko no se instaló"
ldd "$SUITE/kiosko/suite-kiosko-hud" | grep 'not found' && falla "faltan bibliotecas para el HUD del kiosko"
for t in sway foot Xwayland; do command -v "$t" >/dev/null || falla "falta $t para el kiosko"; done
/usr/bin/python3 -c 'import gi; gi.require_version("WebKit2", "4.1"); from gi.repository import WebKit2' \
  || falla "la ventana web del kiosko no carga"
/usr/local/bin/suite-kiosko lista
# la interfaz gráfica es lo que se abre al entrar, en live y en el sistema instalado
touch /etc/suite/kiosko-al-arrancar

paso "Escritorio del «Inicio normal» en $SUITE/escritorio"
rm -rf "${SUITE:?}/escritorio"
cp -r "$IN/escritorio" "$SUITE/escritorio"
chmod 755 "$SUITE"/escritorio/{suite-escritorio,suite-abrir,preparar.py}
ln -sf "$SUITE/escritorio/suite-escritorio" "$SUITE/escritorio/suite-abrir" /usr/local/bin/
ln -sf "$SUITE/escritorio/preparar.py" /usr/local/bin/suite-preparar
mkdir -p /etc/suite/escritorio
cp -r "$SUITE/escritorio/config/." /etc/suite/escritorio/
python3 "$SUITE/escritorio/accesos.py"
gtk-update-icon-cache -q -f /usr/share/icons/hicolor 2>/dev/null || true
PYTHONPATH="$SUITE/kiosko" python3 -m py_compile "$SUITE/escritorio/preparar.py" || falla "el asistente no compila"
for t in startx xfce4-session suite-abrir; do command -v "$t" >/dev/null || falla "falta $t para el escritorio"; done

paso "Documentación en $SUITE/docs"
rm -rf "${SUITE:?}/docs"
cp -r "$IN/docs" "$SUITE/docs"

paso "Consola: el menú de la suite se abre al entrar en tty1"
install -m 0644 "$IN/chroot/suite-menu.sh" /etc/profile.d/zz-suite-menu.sh
cat > /etc/motd <<'MOTD'

  Suite · Ubuntu en modo texto
  ─────────────────────────────
  suite            menú con las TUI de todos los proyectos, la red y el panel
  suite-wifi       conectarse a una wifi (o nmtui)
  suite-escritorio un escritorio para preparar el equipo (wifi, avatares, modelos, claves)
  suite-kiosko     los proyectos a pantalla completa en este equipo (kiosko gráfico)
  suite-hud        estado del panel de la red local (las GUI en http://IP-de-este-equipo/)
  Documentación:   /opt/suite/docs   (wifi: /opt/suite/docs/WIFI.md)

MOTD
# ratón en la consola para las TUI
systemctl enable gpm.service >/dev/null 2>&1 || true

paso "Instalador de la suite y configuración del primer arranque"
install -m 0755 "$IN/instalar-ubuntu.sh" "$SUITE/instalar-ubuntu.sh"
mkdir -p "$SUITE/iso"
install -m 0755 "$IN/chroot/primer-arranque.sh" "$SUITE/iso/primer-arranque.sh"
install -m 0644 "$IN/suite-iso.conf" /etc/suite-iso.conf
install -m 0644 "$IN/chroot/suite-primer-arranque.service" /etc/systemd/system/suite-primer-arranque.service
mkdir -p /etc/systemd/system/multi-user.target.wants
ln -sf /etc/systemd/system/suite-primer-arranque.service \
  /etc/systemd/system/multi-user.target.wants/suite-primer-arranque.service

paso "Limpieza"
apt-get clean
[[ -f /root/cdrom.sources ]] && mv /root/cdrom.sources /etc/apt/sources.list.d/cdrom.sources
# el initrd lo genera el instalador en cada equipo; el de la sesión live es el de la ISO
rm -f /boot/initrd.img-*
rm -rf /var/lib/apt/lists/* /var/cache/apt/*.bin /root/.cache /tmp/suite-iso/nexus-datos
rm -f /usr/sbin/policy-rc.d
