# ISO de Ubuntu con la suite

`construir-iso.sh` parte de la ISO oficial **Ubuntu Server** (26.04 LTS, sin escritorio) y genera otra en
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

Y estos otros, en el kiosko y en el panel (`chroot/mas-proyectos.sh`):

| Proyecto | Qué es | En la consola |
| --- | --- | --- |
| **Diálogo** | dos agentes de IA que conversan | `dialogo` |
| **Científico** | agente experto en ciencia | `cientifico` |
| **Jarvis** | asistente personal sin internet | `jarvis` |
| **MEKARI · Oficina IA** | oficina de una pyme, en modo simulación | `mekari-oficina` |
| **Cerebro local** | asistente con memoria | `cerebro tui` |
| **Studio IA Local** (repositorio Prueba) | varios agentes con Ollama | `studio-ia` |
| **Facturas IA** | lee facturas y saca el Excel y GnuCash | `facturas` |
| **Veta**, **Visor de Catálogo**, **Visita 3D** | apps web | |
| **Artista** | genera imágenes en el equipo | `artista` |
| **Johnny 5** | chat con un robot | `johnny5` |
| **Agente de bolsa**, **Suite de oficina**, **Web Book Archiver** | apps de escritorio | |
| **Grabador M5StickC** | graba el M5StickC Plus2 por USB | `esp-flasher --cli` |

Van también **Ollama**, para los modelos locales de todos ellos, y el firmware de nexusled y Flipper Zero
([docs/FIRMWARE.md](docs/FIRMWARE.md)).

## Cómo se usa

- **Al arrancar** (live o instalada) se abre la interfaz gráfica, el **kiosko**. Si la gráfica falla prueba sola otros
  modos, y el arranque tiene una entrada *modo compatible* para las más difíciles. En la instalada hay que entrar antes
  con tu usuario.
- **Inicio normal** (segunda entrada del arranque): un escritorio ligero para preparar el equipo una vez (wifi, avatares,
  modelos de IA, claves, qué sale en el kiosko…). Los cambios se guardan en el propio USB y valen para las demás entradas.
  Guía: [docs/PREPARAR.md](docs/PREPARAR.md).
- **Menú de la suite** (`suite`), al salir del kiosko o con la entrada *modo texto* del arranque: cada proyecto con su TUI,
  el panel de la red local, la wifi, la documentación, salir a la consola y apagar. Con `SUITE_SIN_MENU=1` no se abre solo.
- **Kiosko gráfico**: los mismos proyectos a pantalla completa en la pantalla del equipo, sin escritorio y con lo
  mínimo en marcha. Su HUD se personaliza desde la pantalla (*Personalizar*: lista o mosaico, tema, colores, tamaño, qué
  proyectos salen y en qué orden…). También se abre desde el menú (`suite-kiosko`). Se maneja con
  teclado, ratón, pantalla táctil o mando, y cada proyecto se abre en modo gráfico o de texto. Super+Escape vuelve
  al HUD. Guía: [docs/KIOSKO.md](docs/KIOSKO.md).
- **Panel de la red local (HUD)**: desde cualquier equipo de la misma red, `http://IP-del-equipo/` (la IP sale en
  el menú). Cada app se arranca, se para y se abre desde allí, en una pestaña del propio panel o aparte. Las apps
  web se publican tal cual (puertos 8101–8110 y 8121–8125) y las gráficas se ven en el navegador con noVNC (8111–8120), cada
  una en su pantalla virtual. Se le puede poner contraseña desde el menú → Panel → Contraseña (`suite-hud contraseña`).
- **Las TUI y las GUI comparten el servidor y los datos** de cada app: lo que se hace en una se ve en la otra.
- **Wifi**: firmware para casi cualquier tarjeta (Intel, Realtek, MediaTek, Atheros, Broadcom —con el controlador
  `wl` para las que lo necesitan—, Marvell, TI…), NetworkManager y el asistente del menú (`suite-wifi`).
  Guía completa: [docs/WIFI.md](docs/WIFI.md) (también en el menú → Documentación).
- **Al instalar** («Instalar Ubuntu con la suite en el disco» en el arranque) se abre el instalador de Ubuntu Server con **Ubuntu con la suite** ya
  elegido: copia al disco el mismo sistema que se ve en la sesión live. En el primer arranque del sistema instalado,
  el servicio `suite-primer-arranque` termina la configuración para el usuario creado: grupos (`video`, `render`,
  `audio`, `netdev`), controlador NVIDIA (el que recomienda Ubuntu) y paquete CUDA de Herrero si hay gráfica NVIDIA,
  modelos de IA de Herrero y `/opt/suite/oficina` a su nombre. Necesita internet; lo que no pueda hacer se reintenta
  en el siguiente arranque. Registro: `/var/log/suite-primer-arranque.log`.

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

El workflow **ISO de Ubuntu con la suite** (pestaña *Actions* → *Run workflow*, desde `main`) la construye,
la prueba en una máquina virtual y la publica en la release
[`iso-ubuntu`](https://github.com/JosebaMuro/suite-iso/releases/tag/iso-ubuntu) en partes de 1,9 GB (GitHub no
admite ficheros de más de 2 GB). Hay que unirlas:

```bash
cat ubuntu-26.04.1-suite-amd64.iso.parte* > ubuntu-26.04.1-suite-amd64.iso
sha256sum -c ubuntu-26.04.1-suite-amd64.iso.sha256
```

En Windows: `copy /b fichero.parte0+fichero.parte1+fichero.parte2 fichero.iso` (todas las partes, en orden).
Después se graba en un USB con balenaEtcher, Rufus en modo imagen DD o `dd`. Con Ventoy arranca, pero no guarda los cambios.

Las ISO anteriores siguen en sus releases: la de Debian live en
[`iso-debian`](https://github.com/JosebaMuro/suite-iso/releases/tag/iso-debian) y la de Ubuntu MATE, con escritorio, en
[`iso-ubuntu-mate`](https://github.com/JosebaMuro/suite-iso/releases/tag/iso-ubuntu-mate).

## Construirla en tu equipo

En Debian o Ubuntu x86-64, con ≈60 GB libres y conexión:

```bash
sudo apt install xorriso squashfs-tools curl unzip python3-pip cmake ninja-build g++ libvulkan-dev glslc spirv-headers
sudo ./construir-iso.sh
```

Para Visita 3D y Johnny 5 hace falta además Node.js 22 o posterior con npm. Los proyectos sin otra descarga pública
están en `paquetes/`; se rehacen con `herramientas/paquetes.sh`.

Descarga la ISO oficial de Ubuntu Server (comprueba su SHA256) y la última versión publicada de cada
proyecto para Linux (Herrero, Director de rol, `infinito-linux-x64` de 9000 tokens, `juegos-linux.tar.gz` y los
`.run` de Oficina y LangGraph Chat), baja el código de Programador y de Rol-master (rama `main`), compila el
`llama-server` de Programador y el motor de `director-tui` (descarga Dart si no está) y deja
`ubuntu-V-suite-amd64.iso` en la carpeta actual.

| Opción | Qué hace |
| --- | --- |
| `--iso FICHERO` | usar una ISO de Ubuntu Server ya descargada |
| `--version V` | otra versión de Ubuntu (p. ej. `26.04.1`) |
| `--herrero TAR`, `--director TAR`, `--infinito BIN`, `--juegos TAR`, `--oficina RUN`, `--langgraph RUN` | usar paquetes ya descargados o compilados por ti |
| `--director-src CARPETA`, `--programador CARPETA` | usar un código de Rol-master o de Programador ya descargado en vez de la rama `main` |
| `--programador-llama CARPETA` | usar un `llama-server` de Programador ya compilado (`installer/build_llama.sh`) |
| `--sin-director`, `--sin-infinito`, `--sin-juegos`, `--sin-oficina`, `--sin-langgraph`, `--sin-programador` | sin ese proyecto |
| `--sin-mas-proyectos`, o `--sin-X` con cada uno (`--sin-cerebro`, `--sin-artista`, `--sin-ollama`…) | sin los de la segunda tabla |
| `--paquetes CARPETA` | usar los paquetes de esa carpeta en vez de los de `paquetes/` |
| `--sin-nvidia`, `--sin-modelos` | que el primer arranque no instale el controlador NVIDIA/CUDA o no descargue modelos |
| `--rapido` | comprime menos: construye bastante antes, la ISO ocupa algo más |
| `--salida`, `--trabajo` | dónde dejar la ISO y la carpeta de trabajo |

Cómo funciona: la ISO de Ubuntu Server trae el sistema en capas squashfs (`casper/`) que se montan una sobre otra. El
script no toca ninguna y añade dos. La primera, `…ubuntu-server.suite`, la llena entrando con `chroot` (con red) y
ejecutando `chroot/personalizar.sh`: instala con apt el firmware wifi, NetworkManager, las bibliotecas de las apps
gráficas y lo del panel (nginx, Xvfb, x11vnc, noVNC), los proyectos en `/opt/suite`, las TUI, el panel y el menú, y
comprueba que a ningún programa le falta una biblioteca. La segunda, `…suite.live`, lleva lo que solo hace falta en la
sesión live (`chroot/live.sh`: usuario, consola sin contraseña, zona horaria). Después pone la primera como opción del
instalador (`install-sources.yaml`), añade las entradas de la suite al menú de GRUB, actualiza `md5sum.txt` y rehace
la ISO con `xorriso` reutilizando el arranque original (BIOS y UEFI, con Secure Boot).

`pruebas/probar-iso.sh ISO CARPETA` arranca la ISO en QEMU, espera al panel, arranca cada app desde él, comprueba
que se ve por su puerto, abre las TUI y el kiosko desde el menú y deja capturas e informe (lo hace el workflow en cada cambio).
`pruebas/probar-grafico.sh ISO CARPETA` la arranca como un equipo de verdad, por BIOS y por UEFI, y comprueba que sale sola la
interfaz gráfica.
`pruebas/probar-normal.sh ISO CARPETA` la arranca desde un USB virtual, cambia algo en el «Inicio normal» y comprueba que sigue ahí
al apagar y volver a encender.
`pruebas/probar-instalacion.sh ISO CARPETA` la instala sin preguntas en un disco virtual, arranca el sistema instalado y
comprueba que el panel y las apps funcionan también ahí.

## Contenido del repositorio

| | |
| --- | --- |
| `construir-iso.sh` | construye la ISO |
| `chroot/` | lo que se ejecuta dentro del sistema de la ISO (`personalizar.sh`), lo propio de la sesión live (`live.sh`), el servicio del primer arranque y el menú al iniciar sesión |
| `tui/` | el menú de la suite (`suite`), el asistente de wifi (`suite-wifi`) y las TUI nuevas (`suite_tui/`) |
| `hud/` | el panel de la red local: lista de apps (`apps.json`), servidor (`hud.py`), lanzador, servicios y web |
| `kiosko/` | el kiosko: HUD (`hud.c`), gestor (`kiosko.py`), ventana web, ajustes, fichas e instalador para otros Linux |
| `escritorio/` | el «Inicio normal»: el escritorio, «Preparar el equipo» (`preparar.py`) y los accesos de cada proyecto |
| `apps/` | la web de Facturas IA y el servidor de las apps que solo son ficheros |
| `paquetes/`, `herramientas/` | los proyectos sin otra descarga pública, y cómo se preparan |
| `director-tui/` | motor de `director-tui`: la lógica de Rol-master compilada con Dart sin Flutter |
| `docs/` | documentación que va en la ISO (`PREPARAR.md`, `WIFI.md`, `KIOSKO.md`, `FIRMWARE.md`) |
| `pruebas/` | pruebas de la ISO en una máquina virtual: sesión live e instalación en disco |
| `.github/workflows/iso.yml` | construye y prueba la ISO en cada cambio, y la publica a mano desde *Actions* |
