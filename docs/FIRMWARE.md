# Proyectos para otros aparatos

Estos dos no se ejecutan en el PC, sino en una placa o un aparato. Su código está en `/opt/suite/firmware`.

- **nexusled** (`firmware/nexusled`): firmware de luces LED para ESP32. Se compila y se graba con PlatformIO o Arduino
  (`nexusled.ino`; en `firmware.zip` hay además un emulador para el PC y sus pruebas).
- **Flipper Zero** (`firmware/flipperzero`): aplicaciones y configuración para el Flipper Zero y su placa ESP32. Las
  instrucciones están en su `README.md`.

El **Grabador M5StickC** sí es un programa: está en el kiosko y en el panel, y en la consola es `esp-flasher --cli`. Graba el
firmware en un M5StickC Plus2 conectado por USB.
