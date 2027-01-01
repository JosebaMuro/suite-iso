# Inicio normal: preparar el equipo

En el arranque del USB, la segunda entrada, **Inicio normal** (tecla `n`), abre un escritorio ligero con la ventana
**Preparar el equipo**. Desde ahí se deja todo listo una vez y después se usa el kiosko.

| Apartado | Qué se hace |
| --- | --- |
| Red y wifi | Conectarse a una wifi, también oculta, y editar las redes guardadas |
| Avatares | El editor de avatares de 9000 tokens, y los de Artista y Director de rol |
| Modelos de IA | Descargar y borrar los de Ollama, con lo que ocupa cada uno, y abrir los proyectos que tienen los suyos |
| Claves de IA | FreeLLMAPI y los proyectos que piden claves propias |
| Proyectos | Cuáles salen en el kiosko, cuál se abre al encender y si se abre uno cada vez |
| Pantalla y hora | Tamaño y giro en el kiosko, teclado, zona horaria y sonido |
| Contraseña | La del panel de la red local |

**Abrir el kiosko** cierra el escritorio y entra en el kiosko. La misma ventana está en el kiosko, botón **Configurar**, y
en el menú de la consola, **Escritorio**. El menú del escritorio tiene además todos los proyectos, un navegador, el
gestor de archivos y una terminal.

## Dónde se guarda

En el propio USB. La primera vez que arranca, el sistema crea una partición (`writable`) en el sitio que queda libre, y
ahí va todo lo que cambies: wifi, avatares, modelos, claves, trabajos y ajustes. Vale para todas las entradas del
arranque menos **sin los cambios guardados**, que arranca como de fábrica y no borra nada.

- Hace falta grabar la ISO tal cual: balenaEtcher, `dd` o Rufus en «modo imagen DD». **Con Ventoy no se guarda nada.**
  La ventana avisa arriba si los cambios no se están guardando.
- Con un USB de 32 GB quedan unos 20 GB. Los modelos de IA ocupan entre 1 y 7 GB cada uno.
- **No va cifrado**: quien tenga el USB puede leer las contraseñas de la wifi y las claves que guardes.
- Apaga desde el menú, sin tirar del USB, para no perder lo último.
- Grabar otra ISO encima borra los cambios.

En el sistema instalado en el disco no hace falta nada de esto: todo se guarda siempre.
