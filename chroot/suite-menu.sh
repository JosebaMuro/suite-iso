# /etc/profile.d/zz-suite-menu.sh: al entrar en la primera consola (tty1) se abre el menú de la suite.
# Al salir del menú queda la consola normal; «suite» lo vuelve a abrir. SUITE_SIN_MENU=1 lo evita.
if [ -z "${SUITE_SIN_MENU:-}" ] && [ -z "${SUITE_MENU_ABIERTO:-}" ] && [ "$(tty 2>/dev/null)" = /dev/tty1 ] \
   && [ -x /usr/local/bin/suite ] && [ "$(id -u)" != 0 ]; then
  export SUITE_MENU_ABIERTO=1
  /usr/local/bin/suite
fi
