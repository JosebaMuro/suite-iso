#!/usr/bin/env bash
# Instala el kiosko en un Linux que ya tienes (en la ISO de la suite ya viene puesto).
#   sudo kiosko/instalar.sh            instala los paquetes, compila el HUD y crea los accesos
#   sudo kiosko/instalar.sh --quitar   lo quita (deja tus ajustes en /etc/suite)
# Debian 13, Ubuntu 24.04 o posterior, Pop!_OS, Mint, Fedora y Arch. Después se abre con «suite-kiosko» o
# eligiendo «Kiosko de la suite» en la pantalla de inicio de sesión.
# Internas: --solo-compilar, --sin-compilar, --sin-paquetes
set -euo pipefail
AQUI="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"
DEST=/opt/suite/kiosko
PAQUETES=1 COMPILAR=1 ACCESOS=1
SESION=/usr/share/wayland-sessions/suite-kiosko.desktop
[[ -w /usr/share || ! -d /usr/share ]] || SESION=/usr/local/share/wayland-sessions/suite-kiosko.desktop
for a in "$@"; do
  case "$a" in
    --solo-compilar) PAQUETES=0 ACCESOS=0 ;;
    --sin-compilar) COMPILAR=0 ;;
    --sin-paquetes) PAQUETES=0 ;;
    --quitar)
      [[ $EUID -eq 0 ]] || { echo "Hace falta sudo." >&2; exit 1; }
      rm -rf "$DEST"; rm -f /usr/local/bin/suite-kiosko /etc/suite/kiosko-al-arrancar /usr/{,local/}share/wayland-sessions/suite-kiosko.desktop
      echo "Kiosko quitado. Tus ajustes siguen en /etc/suite."; exit 0 ;;
    *) sed -n '2,8p' "$0" | sed 's/^# \{0,1\}//'; exit 2 ;;
  esac
done

if [[ $PAQUETES == 1 ]]; then
  [[ $EUID -eq 0 ]] || { echo "Hace falta sudo." >&2; exit 1; }
  if [[ -e /run/ostree-booted ]]; then
    faltan=(); for p in sway swaybg foot; do command -v "$p" >/dev/null || faltan+=("$p"); done
    pkg-config --exists sdl2 wayland-client 2>/dev/null || faltan+=(gcc pkgconf SDL2-devel wayland-devel)
    if [[ ${#faltan[@]} -gt 0 ]]; then
      echo "Este sistema (Bazzite, Silverblue…) no se puede modificar en marcha. Ejecuta esto, reinicia y vuelve a lanzar el instalador:"
      echo "  rpm-ostree install ${faltan[*]}"
      exit 1
    fi
  elif command -v apt-get >/dev/null; then
    apt-get update -qq
    DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends sway swaybg xwayland foot wvkbd brightnessctl \
      python3-gi gir1.2-gtk-3.0 gir1.2-webkit2-4.1 gcc libc6-dev pkg-config libsdl2-dev libwayland-dev
  elif command -v dnf >/dev/null; then
    dnf install -y sway swaybg xorg-x11-server-Xwayland foot brightnessctl python3-gobject webkit2gtk4.1 gcc pkgconf SDL2-devel wayland-devel
  elif command -v pacman >/dev/null; then
    pacman -S --needed --noconfirm sway swaybg xorg-xwayland foot brightnessctl python-gobject webkit2gtk-4.1 gcc pkgconf sdl2 wayland
  else
    echo "Instala a mano sway, foot, Xwayland y las cabeceras de SDL2 y Wayland, y repite con --sin-paquetes." >&2; exit 1
  fi
fi

if [[ $COMPILAR == 1 ]]; then
  # shellcheck disable=SC2046
  cc -O2 "$AQUI/hud.c" -o "$AQUI/suite-kiosko-hud" $(pkg-config --cflags --libs sdl2 wayland-client) -lm
  cc -shared -fPIC -O2 "$AQUI/tamano.c" -o "$AQUI/suite-kiosko-tamano.so" -ldl
  strip "$AQUI/suite-kiosko-hud" 2>/dev/null || true
fi

if [[ $ACCESOS == 1 ]]; then
  [[ $EUID -eq 0 ]] || { echo "Hace falta sudo." >&2; exit 1; }
  if [[ $AQUI != "$DEST" ]]; then
    rm -rf "$DEST"; mkdir -p "${DEST%/*}"; cp -r "$AQUI" "$DEST"; chown -R root:root "$DEST"
    # el catálogo del panel, si no está ya el de la ISO
    [[ -f /opt/suite/hud/apps.json || ! -f $AQUI/../hud/apps.json ]] || install -D -m 0644 "$AQUI/../hud/apps.json" /opt/suite/hud/apps.json
  fi
  chmod 755 "$DEST"/{suite-kiosko,suite-kiosko-hud,kiosko.py,navegador.py,instalar.sh}
  mkdir -p /etc/suite/kiosko.d /usr/local/bin "${SESION%/*}"
  [[ -f /etc/suite/kiosko.conf ]] || install -m 0644 "$DEST/kiosko.conf" /etc/suite/kiosko.conf
  ln -sf "$DEST/suite-kiosko" /usr/local/bin/suite-kiosko
  printf '[Desktop Entry]\nType=Application\nName=Kiosko de la suite\nComment=Los proyectos a pantalla completa, sin escritorio\nExec=/usr/local/bin/suite-kiosko\nDesktopNames=sway\n' > "$SESION"
  echo "Kiosko instalado: suite-kiosko"
fi
