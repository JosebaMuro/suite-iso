# ISO de Ubuntu MATE con la suite

`construir-iso.sh` (antes en el repositorio Herrero) parte de la ISO oficial de **Ubuntu MATE 24.04.5 LTS** y genera otra igual
pero con estos proyectos ya instalados, en su última versión publicada:

| Proyecto | En el menú | Órdenes |
| --- | --- | --- |
| **Herrero** | Oficina → Herrero, Herrero (terminal) | `herrero`, `herrero-tui` |
| **Director de rol** (Rol-master) | Juegos → Director de rol | `director-de-rol` |
| **9000 tokens** (Infinito) | Internet → 9000 tokens, 9000 tokens (terminal) | `infinito gui`, `infinito tui` |
| **FreeLLMAPI** (lo trae Infinito) | Internet → FreeLLMAPI (abre su panel) | `freellmapi` (API en `http://localhost:3001/v1`) |
| **Juegos Reunidos** | Juegos → Juegos Reunidos, Juegos Reunidos (terminal) | `juegos`, `juegos-x11`, `juegos-tui` |
| **Oficina** (Agente IA / Nexus-Office) | Oficina → Oficina (Agente IA) | `oficina` (`http://127.0.0.1:8775`) |
| **LangGraph Chat** | Accesorios → LangGraph Chat | `langgraph-chat` (servidor del agente en `:2024`) |
| **Programador** (CodeForge, [repositorio](https://github.com/JosebaMuro/Programador)) | Programación → Programador (CodeForge) | `programador` (WebUI en `http://127.0.0.1:7860`), `programador run "tarea"` |

- **En la sesión live** («Probar Ubuntu MATE») ya están en el menú y funcionan sin instalar
  nada. Los modelos de IA se pueden descargar desde cada app (se pierden al apagar, como todo en
  live). 9000 tokens se descomprime solo, sin internet, la primera vez que se abre (en
  `~/.infinito`), Oficina guarda sus datos y modelos en `~/.local/share/nexus-office` y LangGraph
Chat su configuración en `~/.config/LangGraphChat` (de serie usa Ollama, que no viene en la ISO:
en sus ajustes se puede poner cualquier API compatible con OpenAI, como el FreeLLMAPI de la
suite en `http://localhost:3001/v1`). Programador crea `~/CodeForge` la primera vez (su
configuración, modelos, datos y workspace, con enlaces al programa compartido) y, si aún no hay
modelo, descarga el adecuado para el equipo antes de abrir la WebUI.
- **Al instalar** Ubuntu MATE desde esa ISO se copian al disco tal cual. En el primer arranque
  del sistema instalado, el servicio `suite-primer-arranque` termina la configuración para el
  usuario que se creó al instalar:
  - lo añade a los grupos `video` y `render`;
  - si hay gráfica NVIDIA y aún no tiene controlador, instala el recomendado
    (`ubuntu-drivers install`, el de escritorio) y, tras reiniciar, el paquete CUDA de Herrero;
  - descarga los modelos de IA de Herrero;
  - instala DOSBox y zenity, para los juegos de DOS y el diálogo de archivos de Juegos;
  - deja `/opt/suite/oficina` a nombre del usuario, para que Oficina pueda añadir los extras de
    su equipo (voz, NPU…) desde su pantalla *Sistema*.

  Va en segundo plano (no retrasa el escritorio) y necesita internet; lo que no pueda hacer se
  reintenta en el siguiente arranque. Registro: `/var/log/suite-primer-arranque.log`.

Dónde queda todo: cada proyecto en `/opt/suite/<proyecto>` (`herrero`, `director`, `infinito`,
`juegos`, con su venv de Python, `oficina`, con su propio Python y los motores de IA para
cualquier gráfica, `langgraph-chat`, el AppImage ya descomprimido, y `programador`, con su
Python portable y un `llama-server` compilado de su llama.cpp, portable y con Vulkan), las órdenes en `/usr/local/bin` y el instalador completo de la suite en
`/opt/suite/instalar-ubuntu.sh`, por si luego se quiere el modo terminal sin escritorio
(`sudo /opt/suite/instalar-ubuntu.sh`).

## Descargar la ISO ya hecha

El workflow **ISO de Ubuntu MATE con la suite** (pestaña *Actions* → *Run workflow*) la construye
y la publica en la release
[`iso-ubuntu-mate`](https://github.com/JosebaMuro/suite-iso/releases/tag/iso-ubuntu-mate) en
partes de 1,9 GB (GitHub no admite ficheros de más de 2 GB). Hay que unirlas:

```bash
cat ubuntu-mate-24.04.5-suite-amd64.iso.parte* > ubuntu-mate-24.04.5-suite-amd64.iso
sha256sum -c ubuntu-mate-24.04.5-suite-amd64.iso.sha256
```

En Windows: `copy /b fichero.parte0+fichero.parte1+fichero.parte2 fichero.iso` (todas las
partes, en orden). Después se graba en un USB con balenaEtcher, Ventoy o `dd`.

## Construirla en tu equipo

En Ubuntu o Debian x86-64, con ≈40 GB libres y conexión:

```bash
sudo apt install xorriso squashfs-tools curl python3-pip cmake ninja-build g++ libvulkan-dev glslc spirv-headers
sudo ./construir-iso.sh
```

Descarga la ISO oficial (comprueba su SHA256) y la última versión publicada de cada proyecto
para Linux (Herrero, Director de rol, `infinito-linux-x64` de 9000 tokens, `juegos-linux.tar.gz`
y los `.run` de Oficina y LangGraph Chat), baja el código de Programador (rama `main` de
[JosebaMuro/Programador](https://github.com/JosebaMuro/Programador)), compila su `llama-server` y deja `ubuntu-mate-24.04.5-suite-amd64.iso` en la carpeta actual.
Tarda entre 30 y 60 minutos, casi todo en comprimir el sistema live. La ISO ocupa ≈9 GB: hace
falta un USB de 16 GB.

| Opción | Qué hace |
| --- | --- |
| `--iso FICHERO` | usar una ISO de Ubuntu MATE ya descargada |
| `--version V` | otra versión de Ubuntu MATE (con `casper/minimal.squashfs` o `filesystem.squashfs`) |
| `--herrero TAR`, `--director TAR`, `--infinito BIN`, `--juegos TAR`, `--oficina RUN`, `--langgraph RUN` | usar paquetes ya descargados o compilados por ti |
| `--programador CARPETA` | usar un código de Programador ya descargado en vez de la rama `main` |
| `--programador-llama CARPETA` | usar un `llama-server` de Programador ya compilado (`installer/build_llama.sh`) |
| `--instalador FICHERO` | usar un `instalar-ubuntu.sh` de Herrero ya descargado |
| `--sin-director`, `--sin-infinito`, `--sin-juegos`, `--sin-oficina`, `--sin-langgraph`, `--sin-programador` | sin ese proyecto (Director ≈1 GB menos, Oficina ≈1,8 GB menos) |
| `--sin-nvidia`, `--sin-modelos` | que el primer arranque no instale el controlador NVIDIA/CUDA o no descargue modelos |
| `--rapido` | comprime con zstd: construye bastante antes, la ISO ocupa algo más |
| `--salida`, `--trabajo` | dónde dejar la ISO y la carpeta de trabajo |

Cómo funciona: Ubuntu MATE 24.04 trae el sistema por capas (`minimal.squashfs` es la base,
`minimal.standard` la instalación completa y `minimal.standard.live` lo que solo se usa en live).
El script extrae la capa base, entra con `chroot`, ejecuta `chroot/personalizar.sh` (`/opt/suite`,
accesos del menú, servicio del primer arranque y comprobación de que no falta ninguna biblioteca),
la vuelve a comprimir, actualiza tamaños (`install-sources.yaml`, `*.size`) y sumas (`SHA256SUMS`,
`md5sum.txt`) y rehace la ISO con `xorriso` reutilizando el arranque original (BIOS, UEFI y
Secure Boot). Al ir en la capa base, las aplicaciones están en la sesión live y en las dos
opciones del instalador (completa y mínima). No se instala nada con apt: todo lo que necesitan
los bundles de Flutter (GTK 3, GStreamer, libsecret) ya viene en Ubuntu MATE, Infinito es un
binario estático, Oficina trae su propio Python, LangGraph Chat sus bibliotecas (el AppImage se
descomprime porque Ubuntu 24.04 no trae libfuse2 para montarlo) y Juegos usa el Python de la ISO con sus
dependencias (pygame, numpy, pillow) bajadas antes como wheels e instaladas sin red. Programador
se prepara fuera del chroot (Python portable de python-build-standalone con sus dependencias y
`llama-server`) y solo se copia.

## Contenido del repositorio

| | |
| --- | --- |
| `construir-iso.sh` | construye la ISO |
| `chroot/` | lo que se ejecuta dentro del sistema de la ISO (`personalizar.sh`) y el servicio del primer arranque |
| `.github/workflows/iso.yml` | construye y publica la ISO (se lanza a mano desde *Actions*) |
