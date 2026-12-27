# Kiosko: los proyectos a pantalla completa, sin escritorio

El kiosko abre los proyectos de la suite en la pantalla del propio equipo gastando lo mínimo. No hay
escritorio: un compositor pequeño (sway), el HUD para elegir proyecto y el proyecto que estés usando.

## Abrirlo

- **En la ISO**: la segunda entrada del arranque, «Suite · Debian live (kiosko gráfico)», o el primer punto del
  menú de la suite.
- **Desde la consola**: `suite-kiosko`. Si ya estás en un escritorio, se abre dentro de una ventana, útil para
  probarlo.
- **Siempre al entrar en la consola**: `sudo suite-kiosko arranque si` (y `no` para volver al menú).

## Manejarlo

| | Teclado | Mando | Ratón o táctil |
| --- | --- | --- | --- |
| Elegir | Flechas | Cruceta o palanca izquierda | Tocar un proyecto |
| Abrir o volver a él | Intro | A | Con el ratón, un clic; con el dedo, un segundo toque |
| Gráfico o texto | Tab | Y | Botón «Modo…» |
| Cerrar un proyecto | Supr | X | Botón «Cerrar» |
| **Volver al HUD** | **Super+Escape** (o Ctrl+Alt+Retroceso) | **Botón central** | |
| Cerrar el que ves | Super+Q | | |

Las teclas de volumen y brillo también funcionan. Ctrl+Alt+F2 lleva a otra consola. Solo con pantalla táctil,
sin teclado ni mando, no hay gesto para volver desde un proyecto: hay que cerrarlo desde él mismo.

Al volver al HUD, el proyecto queda **en pausa**: conserva todo como estaba y no usa CPU, aunque sí su memoria.
En los proyectos web se pausa la ventana, no su servidor, así que Oficina o Programador siguen con la tarea que
tengan entre manos. En los demás (Herrero, Director de rol…) un cálculo también se detiene; si no lo
quieres, pon `al_volver = seguir`.

**Modo texto** abre la TUI del proyecto en una terminal, casi siempre con mucha menos memoria.

## Qué ahorra

- El HUD no usa navegador ni gráfica. Se cierra al abrir un proyecto y vuelve a salir al regresar.
- Los servidores web se arrancan al abrir su proyecto y se paran al cerrarlo, si los arrancó el kiosko.
- Las apps gráficas van directas a la pantalla, sin la pantalla virtual y el VNC del panel.
- La regla de abajo enseña la memoria usada, la de los proyectos abiertos (en color) y, rayada, la que usó el
  proyecto elegido la última vez.

El panel de la red local sigue funcionando. Si una app gráfica estaba abierta en el panel, al abrirla en el kiosko
se cierra allí, porque las dos usarían los mismos datos.

## Ajustes

En `/etc/suite/kiosko.conf` (para todos) o `~/.config/suite-kiosko/kiosko.conf` (los tuyos, que mandan). Después:
`suite-kiosko recargar`.

| Ajuste | Qué hace |
| --- | --- |
| `al_volver` | `pausar`, `seguir` o `cerrar` el proyecto al volver al HUD |
| `una_a_la_vez` | `si`: al abrir uno se cierran los demás |
| `navegador` | `auto` (WebKitGTK), `chromium`, `firefox`… |
| `app_inicial` | Proyecto que se abre al entrar |
| `apps_del_sistema` | `si`: añade los programas instalados, también los de Flatpak |
| `ocultar`, `orden` | Ids que no salen, e ids que van primero |
| `letra`, `terminal_letra` | Tamaño del HUD y del modo texto |
| `escala`, `rotar`, `teclado` | Pantalla y distribución del teclado (al reabrir el kiosko) |
| `espera` | Segundos que se espera a un servidor web |
| `[tema]` | Colores: `fondo`, `panel`, `linea`, `texto`, `tenue`, `acento`, `aviso` |

## Añadir un proyecto

Un fichero `.json` en `/etc/suite/kiosko.d/` o `~/.config/suite-kiosko/apps.d/`:

```json
{"id": "notas", "nombre": "Mis notas", "desc": "Lo que quieras contar", "orden": "/opt/notas/notas --nuevo"}
```

```json
{"id": "jarvis", "nombre": "JARVIS", "puerto_local": 5173, "orden": "/opt/jarvis/servidor.sh", "tui": "/opt/jarvis/consola.sh"}
```

| Campo | |
| --- | --- |
| `id` | Letras, números, `-` y `_`. Si ya existe, la ficha cambia solo los campos que trae |
| `orden` | Lo que se ejecuta. En una app web, su servidor |
| `puerto_local`, `ruta` | App web en este equipo: se espera a que conteste y se abre `http://127.0.0.1:PUERTO` + `ruta` |
| `url` | Una web cualquiera, sin servidor propio |
| `tui` | Su versión de consola |
| `requiere` | Ruta, patrón (`~/Apps/X-*.AppImage`) u orden que tiene que existir para que salga; `{requiere}` en `orden` se cambia por lo encontrado |
| `modo` | `gui` o `tui` por defecto |
| `al_volver` | Como el ajuste general, solo para este proyecto |
| `mantener_servidor` | `true`: su servidor no se para al cerrarlo |
| `oculta` | `true`: no sale |

El kiosko ya trae fichas de Prueba, Diálogo, Johnny 5, Científico y Artista, que salen si están instalados.

## En otro Linux

`sudo kiosko/instalar.sh` lo instala en Debian 13, Ubuntu 24.04, Pop!_OS, Fedora o Arch, y añade «Kiosko de la
suite» a la pantalla de inicio de sesión. En Bazzite indica antes los paquetes que hay que añadir con
`rpm-ostree`. `--quitar` lo desinstala.

## Si algo va mal

- `suite-kiosko registro` enseña los mensajes del kiosko, y `suite-kiosko registro herrero` los de un proyecto.
- `suite-kiosko estado` dice qué hay abierto y cuánta memoria ocupa. `suite-kiosko abrir ID`, `cerrar ID` e
  `inicio` lo manejan por SSH, con el mismo usuario.
- Sin gráfica compatible, el arranque del kiosko avisa y sigue el menú de texto.
