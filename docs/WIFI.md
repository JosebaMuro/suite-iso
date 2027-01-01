# Configurar la wifi

La ISO trae el firmware de casi todas las tarjetas wifi (Intel, Realtek, MediaTek/Ralink, Atheros/Qualcomm,
Broadcom, Marvell, TI, ZyDAS, Atmel…), el controlador `wl` de Broadcom y **NetworkManager**, que gestiona el
cable y la wifi. El cable se conecta solo; la wifi hay que elegirla una vez y después se recuerda (en el
sistema instalado; en la sesión live se olvida al apagar, como todo).

## Lo más rápido: el menú

1. En el menú de la suite (se abre al arrancar, o escribe `suite`) elige **Red y wifi**.
   También se abre directamente con `suite-wifi`.
2. **Conectar a una wifi**: sale la lista de redes con su señal; elige la tuya y escribe la contraseña.
3. Arriba se ve el estado: cuando la tarjeta (`wlan0`, `wlp2s0`…) pone `connected`, ya hay internet.
   La dirección IP que sale es la del panel de las GUI: `http://ESA-IP/` desde otro equipo de la red.

## Con nmtui (pantalla completa de red)

```bash
sudo nmtui
```

- **Activate a connection** → elige la red → contraseña → **OK**.
- **Edit a connection** → para IP fija, DNS, redes ocultas o empresariales (WPA2-Enterprise: usuario y
  certificado).
- Se maneja con las flechas, Tab e Intro; Esc vuelve atrás.

## Con nmcli (una orden)

```bash
nmcli device wifi list                                  # redes que se ven
sudo nmcli device wifi connect "MiRed" password "clave" # conectarse
sudo nmcli device wifi connect "MiRed" password "clave" hidden yes   # red oculta
nmcli connection show                                   # redes guardadas
sudo nmcli connection delete "MiRed"                    # olvidar una red
nmcli device                                            # estado de cada tarjeta
```

IP fija (cambia los valores por los de tu red):

```bash
sudo nmcli connection modify "MiRed" ipv4.method manual ipv4.addresses 192.168.1.50/24 \
  ipv4.gateway 192.168.1.1 ipv4.dns "1.1.1.1 8.8.8.8"
sudo nmcli connection up "MiRed"
```

## Si no aparece ninguna red

1. **La wifi está bloqueada** (tecla de avión o interruptor): `rfkill list`. Si pone `Soft blocked: yes`:
   `sudo rfkill unblock all && sudo nmcli radio wifi on`. Si pone `Hard blocked: yes`, es el interruptor o
   la tecla Fn del portátil (o la BIOS).
   En el menú: **Red y wifi → Desbloquear la wifi**.
2. **¿Se ve la tarjeta?** `ip -br link` debe mostrar una interfaz que empieza por `wl`. Si no:
   - PCI (portátiles): `lspci -nnk | grep -iA3 network` muestra la tarjeta y la línea
     `Kernel driver in use`.
   - USB: `lsusb`.
   - Mensajes del núcleo: `sudo dmesg | grep -iE 'firmware|wlan|wifi|iwl|rtw|rtl|mt7|ath|brcm|b43|wl'`.
     Un `failed to load firmware` indica el fichero que falta.
3. **Broadcom antiguas** (BCM4311, 4312, 4313, 4321, 4322, 43224, 43225, 43227, 43228, 4331, 4360, 4352):
   usan el controlador `wl`, que ya viene compilado. Si la tarjeta no aparece, carga ese y quita los libres:
   ```bash
   sudo modprobe -r b44 b43 b43legacy ssb brcmsmac bcma
   sudo modprobe wl
   ```
   Para que quede así en el sistema instalado:
   `echo -e "blacklist b43\nblacklist bcma\nblacklist ssb\nblacklist brcmsmac" | sudo tee /etc/modprobe.d/wl.conf`.
4. **Llaves USB Realtek recientes** (RTL8811CU, 8821CU, 8812BU, 8822BU, 8814AU, 8852…): el núcleo de
   Ubuntu 26.04 trae controladores `rtw88`/`rtw89` para casi todas. Si la tuya no sale, a veces basta con
   desenchufarla y volverla a enchufar, o `sudo usb_modeswitch` cuando aparece como «CD-ROM» (modo
   instalación de Windows).
5. Reinicia la red: `sudo systemctl restart NetworkManager`.

## Sin wifi: otras formas de tener internet

- **Cable de red**: se conecta solo.
- **Móvil por USB** (anclaje USB / «USB tethering» en Android, «Punto de acceso personal» en iPhone):
  aparece como una red por cable (`usb0`, `enx…`) y se conecta sola.
- **Módem USB 4G**: `ModemManager` lo reconoce; se configura en `sudo nmtui` → *Edit a connection* →
  *Add* → *Mobile Broadband*.

## Para comprobar que hay internet

```bash
ping -c3 archive.ubuntu.com
nmcli general status
```

Si `ping 1.1.1.1` funciona pero `ping archive.ubuntu.com` no, son los DNS: ponlos a mano con
`sudo nmcli connection modify "MiRed" ipv4.dns "1.1.1.1 8.8.8.8" && sudo nmcli connection up "MiRed"`.
