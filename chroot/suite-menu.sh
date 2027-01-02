# /etc/profile.d/zz-suite-menu.sh: al entrar en la primera consola (tty1) se abre el menú de la suite.
# Con «suite.normal» (Inicio normal) se abre antes el escritorio para preparar el equipo.
# Al salir del menú queda la consola normal; «suite» lo vuelve a abrir. SUITE_SIN_MENU=1 lo evita.
# Antes se abre el kiosko gráfico si está /etc/suite/kiosko-al-arrancar (viene puesto; se cambia con
# «suite-kiosko arranque si|no») o «suite.kiosko» en la línea de arranque; «suite.texto» lo evita. Al salir de él (o si la gráfica no va) sigue el menú.
if [ -z "${SUITE_SIN_MENU:-}" ] && [ -z "${SUITE_MENU_ABIERTO:-}" ] && [ "$(tty 2>/dev/null)" = /dev/tty1 ] \
   && [ -x /usr/local/bin/suite ] && [ "$(id -u)" != 0 ]; then
  export SUITE_MENU_ABIERTO=1
  if [ -x /usr/local/bin/suite-escritorio ] && grep -qw 'suite.normal' /proc/cmdline; then
    /usr/local/bin/suite-escritorio || { echo; printf 'Pulsa Intro para abrir el menú de la suite… '; read -r _; }
  elif [ -x /usr/local/bin/suite-kiosko ] \
     && ! grep -qw 'suite.texto' /proc/cmdline \
     && { grep -qw 'suite.kiosko' /proc/cmdline || [ -e /etc/suite/kiosko-al-arrancar ]; }; then
    /usr/local/bin/suite-kiosko || { echo; printf 'Pulsa Intro para abrir el menú de la suite… '; read -r _; }
  fi
  /usr/local/bin/suite
fi
