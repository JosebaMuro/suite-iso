# ISO de Debian live con la suite

`construir-iso.sh` parte de la ISO oficial **Debian live standard** (Debian 13, sin escritorio) y genera otra en
**modo texto** con estos proyectos ya instalados, en su última versión publicada. Cada uno tiene su **TUI** en la
consola y su **GUI** se publica en la red local bajo **un único panel** (HUD) en `http://IP-del-equipo/`:

| Proyecto | TUI (consola) | GUI en el panel de la red local |
| --- | --- | --- |
| **Efesto** (antes Herrero) | `herrero-tui` | Efesto (app gráfica por noVNC) |
| **Director de rol** (Rol-master) | `director-tui` (nueva) | Director de rol (app gráfica por noVNC: voz, música, imágenes, PDF) |
| **9000 tokens** (Infinito) | `infinito tui` (con `/avatar` para los avatares) | 9000 tokens (su GUI web) |
| **Editor de avatares** de 9000 tokens | `/avatar` dentro de `infinito tui` | Editor de avatares (`infinito avatares`) |
| **FreeLLMAPI** (lo trae Infinito, API en `http://localhost:3001/v1`) | `freellmapi-tui` (nueva) | FreeLLMAPI (su panel web) |
| **Juegos Reunidos** | `juegos-tui` | Juegos Reunidos (pygame por noVNC) |
| **Oficina** (Agente IA / Nexus-Office) | `oficina-tui` (nueva) y su Terminal IA (`oficina terminal`) | Oficina (su interfaz web) |
| **LangGraph Chat** | `langgraph-tui` (nueva) | LangGraph Chat (app Tauri por noVNC) |
| **Programador** (CodeForge, [repositorio](https://github.com/JosebaMuro/Programador)) | `programador-tui` (nueva) y `programador run "tarea"` | Programador (su WebUI) |

## Cómo se usa

- **Al arrancar** (live o instalada) la consola abre el **menú de la suite** (`suite`): cada proyecto con su TUI,
  el panel de la red local, la wifi, la documentación, salir a la consola y apagar. Con `SUITE_SIN_MENU=1` no se abre solo.
- **Kiosko gráfico**: los mismos proyectos a pantalla completa en la pantalla del equipo, sin escritorio y con lo
  mínimo en marcha. Es la segunda entrada del arranque y el primer punto del menú (`suite-kiosko`). Se maneja con
  teclado, ratón, pantalla táctil o mando, y cada proyecto se abre en modo gráfico o de texto. Super+Escape vuelve
  al HUD. Guía: [docs/KIOSKO.md](docs/KIOSKO.md).
- **Panel de la red local (HUD)**: desde cualquier equipo de la misma red, `http://IP-del-equipo/` (la IP sale en
  el menú). Cada app se arranca, se para y se abre desde allí, en una pestaña del propio panel o aparte. Las apps
  web se publican tal cual (puertos 8101–8105) y las gráficas se ven en el navegador con noVNC (8111–8114), cada
  una en su pantalla virtual. Se le puede poner contraseña desde el menú → Panel → Contraseña (`suite-hud contraseña`).
- **Las TUI y las GUI comparten el servidor y los datos** de cada app: lo que se hace en una se ve en la otra.
- **Wifi**: firmware para casi cualquier tarjeta (Intel, Realtek, MediaTek, Atheros, Broadcom —con el controlador
  `wl` para las que lo necesitan—, Marvell, TI…), NetworkManager y el asistente del menú (`suite-wifi`).
  Guía completa: [docs/WIFI.md](docs/WIFI.md) (también en el menú → Documentación).
- **Al instalar** (opción *Install* del arranque) se copia al disco el sistema live tal cual. En el primer arranque
  del sistema instalado, el servicio `suite-primer-arranque` termina la configuración para el usuario creado:
  grupos (`video`, `render`, `audio`, `netdev`), controlador NVIDIA y paquete CUDA de Herrero si hay gráfica
  NVIDIA, modelos de IA de Herrero y `/opt/suite/oficina` a su nombre. Necesita internet; lo que no pueda hacer se
  reintenta en el siguiente arranque. Registro: `/var/log/suite-primer-arranque.log`.

Dónde queda todo: cada proyecto en `/opt/suite/<proyecto>`, las TUI nuevas en `/opt/suite/tui` (Python con
Textual), el motor de `director-tui` en `/opt/suite/director-tui`, el panel en `/opt/suite/hud` (nginx + servicios
`suite-hud` y `suite-app@ID`), la documentación en `/opt/suite/docs` y las órdenes en `/usr/local/bin`.

### Las TUI nuevas

Son clientes de la misma API que usa la GUI de cada app (si el servidor no está en marcha lo arrancan, por el panel
o como proceso propio), así que no se pierde ninguna función: lo que no tiene pantalla propia en la TUI está en su
pestaña **API**, que llama a cualquier ruta de la app.

- `freellmapi-tui`: estado y clave unificada, claves de los proveedores (añadir, activar, probar), modelos y su
  orden, ajustes, registros, chat de prueba y API.
- `oficina-tui`: chat con los agentes en directo (razonamiento, herramientas y aprobaciones), sesiones, agentes y
  perfiles de oficina, memoria y grafo, documentos (RAG), modelos, herramientas y propuestas, Herrero, Mundo,
  sistema, modo administrador con PIN, las órdenes de consola de Agente IA (Terminal IA, bolsa, mundo, motores…) y API.
- `langgraph-tui`: conversaciones con el agente en directo, configuración del modelo (con un botón para usar el
  FreeLLMAPI de la suite), servidor y API.
- `programador-tui`: tareas con el agente (plan, acciones, verificación y preguntas en directo), chat, workspace con
  editor, memoria, grafo, modelos, herramientas, configuración, diagnóstico y API.
- `director-tui`: campañas (crear con la IA, importar biblia o paquete `.rolpack`, exportar, libro, secuela), partida
  con el director en directo, tiradas que pide el director resueltas con la ficha, dados, pasar días, notas de
  mesa, recuerdos fijados, fin de sesión con resumen, PNJ, fichas, tramas, relojes, grafo, biblia, mapas (en texto
  y en PNG, los mismos que ve la app), documentación, preguntas sobre lo jugado y motor de IA (FreeLLMAPI de la
  suite, el integrado o un modelo local `.gguf` con llama.cpp). Su motor (`director-tui/`) es la lógica de
  Rol-master compilada con Dart sin Flutter: se copia de su rama `main` al construir la ISO y usa los mismos datos
  y ajustes que la app gráfica. La voz, la música, las imágenes y el PDF ilustrado siguen en la app gráfica.

## Descargar la ISO ya hecha

El workflow **ISO de Debian live con la suite** (pestaña *Actions* → *Run workflow*, desde `main`) la construye,
la prueba en una máquina virtual y la publica en la release
[`iso-debian`](https://github.com/JosebaMuro/suite-iso/releases/tag/iso-debian) en partes de 1,9 GB (GitHub no
admite ficheros de más de 2 GB). Hay que unirlas:

```bash
cat debian-live-13.*-suite-amd64.iso.parte* > debian-live-suite-amd64.iso
sha256sum -c debian-live-13.*-suite-amd64.iso.sha256
```

En Windows: `copy /b fichero.parte0+fichero.parte1+fichero.parte2 fichero.iso` (todas las partes, en orden).
Después se graba en un USB con balenaEtcher, Ventoy o `dd`.

La ISO anterior, con escritorio Ubuntu MATE, sigue en la release
[`iso-ubuntu-mate`](https://github.com/JosebaMuro/suite-iso/releases/tag/iso-ubuntu-mate).

## Construirla en tu equipo

En Debian o Ubuntu x86-64, con ≈40 GB libres y conexión:

```bash
sudo apt install xorriso squashfs-tools curl unzip python3-pip cmake ninja-build g++ libvulkan-dev glslc spirv-headers
sudo ./construir-iso.sh
```

Descarga la ISO oficial de Debian live standard (comprueba su SHA256) y la última versión publicada de cada
proyecto para Linux (Herrero, Director de rol, `infinito-linux-x64` de 9000 tokens, `juegos-linux.tar.gz` y los
`.run` de Oficina y LangGraph Chat), baja el código de Programador y de Rol-master (rama `main`), compila el
`llama-server` de Programador y el motor de `director-tui` (descarga Dart si no está) y deja
`debian-live-V-suite-amd64.iso` en la carpeta actual.

| Opción | Qué hace |
| --- | --- |
| `--iso FICHERO` | usar una ISO de Debian live standard ya descargada |
| `--version V` | otra versión de Debian live (p. ej. `13.8.0`) |
| `--herrero TAR`, `--director TAR`, `--infinito BIN`, `--juegos TAR`, `--oficina RUN`, `--langgraph RUN` | usar paquetes ya descargados o compilados por ti |
| `--director-src CARPETA`, `--programador CARPETA` | usar un código de Rol-master o de Programador ya descargado en vez de la rama `main` |
| `--programador-llama CARPETA` | usar un `llama-server` de Programador ya compilado (`installer/build_llama.sh`) |
| `--sin-director`, `--sin-infinito`, `--sin-juegos`, `--sin-oficina`, `--sin-langgraph`, `--sin-programador` | sin ese proyecto |
| `--sin-nvidia`, `--sin-modelos` | que el primer arranque no instale el controlador NVIDIA/CUDA o no descargue modelos |
| `--rapido` | comprime con zstd: construye bastante antes, la ISO ocupa algo más |
| `--salida`, `--trabajo` | dónde dejar la ISO y la carpeta de trabajo |

Cómo funciona: la ISO de Debian live trae todo el sistema en `live/filesystem.squashfs`. El script lo extrae,
entra con `chroot` (con red) y ejecuta `chroot/personalizar.sh`: instala con apt el firmware wifi, NetworkManager,
las bibliotecas de las apps gráficas y lo del panel (nginx, Xvfb, x11vnc, noVNC), los proyectos en `/opt/suite`,
las TUI, el panel y el menú, y comprueba que a ningún programa le falta una biblioteca. Después lo vuelve a
comprimir, actualiza `filesystem.packages` y las sumas (`md5sum.txt`, `sha256sum.txt`), pone el arranque en español
(teclado, idioma y zona horaria) y rehace la ISO con `xorriso` reutilizando el arranque original (BIOS y UEFI). El
instalador de Debian copia ese mismo sistema al disco.

`pruebas/probar-iso.sh ISO CARPETA` arranca la ISO en QEMU, espera al panel, arranca cada app desde él, comprueba
que se ve por su puerto, abre las TUI y el kiosko desde el menú y deja capturas e informe (lo hace el workflow en cada cambio).

## Contenido del repositorio

| | |
| --- | --- |
| `construir-iso.sh` | construye la ISO |
| `chroot/` | lo que se ejecuta dentro del sistema de la ISO (`personalizar.sh`), el servicio del primer arranque y el menú al iniciar sesión |
| `tui/` | el menú de la suite (`suite`), el asistente de wifi (`suite-wifi`) y las TUI nuevas (`suite_tui/`) |
| `hud/` | el panel de la red local: lista de apps (`apps.json`), servidor (`hud.py`), lanzador, servicios y web |
| `kiosko/` | el kiosko: HUD (`hud.c`), gestor (`kiosko.py`), ventana web, ajustes, fichas e instalador para otros Linux |
| `director-tui/` | motor de `director-tui`: la lógica de Rol-master compilada con Dart sin Flutter |
| `docs/` | documentación que va en la ISO (`WIFI.md`, `KIOSKO.md`) |
| `pruebas/` | prueba de la ISO en una máquina virtual |
| `.github/workflows/iso.yml` | construye y prueba la ISO en cada cambio, y la publica a mano desde *Actions* |
