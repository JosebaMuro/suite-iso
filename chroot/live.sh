#!/usr/bin/env bash
# Se ejecuta DENTRO del chroot de la capa de la sesión live, que va encima de la de la suite; lo llama
# construir-iso.sh, con red. Nada de esto llega al sistema instalado.
# El usuario («suite», sin contraseña y con sudo) lo crea casper al arrancar, con username= del menú.
set -euo pipefail
export LC_ALL=C.UTF-8 DEBIAN_FRONTEND=noninteractive NEEDRESTART_SUSPEND=1
U=suite

printf '#!/bin/sh\nexit 101\n' > /usr/sbin/policy-rc.d
chmod 755 /usr/sbin/policy-rc.d
mv /etc/apt/sources.list.d/cdrom.sources /root/cdrom.sources 2>/dev/null || true
apt-get update -qq
# user-setup: lo usa casper para crear el usuario
apt-get install -y -qq --no-install-recommends casper user-setup >/dev/null
apt-get clean
rm -rf /var/lib/apt/lists/* /var/cache/apt/*.bin /boot/initrd.img-* /usr/sbin/policy-rc.d
mv /root/cdrom.sources /etc/apt/sources.list.d/cdrom.sources 2>/dev/null || true

# marca de sesión live (la miran el panel y el servicio del primer arranque)
mkdir -p /etc/suite
touch /etc/suite/live
ln -sf /usr/share/zoneinfo/Europe/Madrid /etc/localtime
echo Europe/Madrid > /etc/timezone
# en live no hay nube que configurar, y revisar el USB entero al arrancar lo haría muy lento
touch /etc/cloud/cloud-init.disabled
systemctl mask casper-md5check.service >/dev/null 2>&1

# la primera consola entra sola con el usuario de la sesión
mkdir -p /etc/systemd/system/getty@tty1.service.d
cat > /etc/systemd/system/getty@tty1.service.d/suite-live.conf <<FIN
[Service]
ExecStart=
ExecStart=-/sbin/agetty --noclear --autologin $U %I \$TERM
FIN

# el panel lanza las apps fuera de la sesión de la consola: la gráfica y el sonido, por grupos
cat > /etc/systemd/system/suite-live.service <<FIN
[Unit]
Description=Suite · grupos del usuario de la sesión live
Before=getty@tty1.service suite-hud.service

[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=/usr/sbin/usermod -aG video,render,audio,netdev,dialout $U

[Install]
WantedBy=multi-user.target
FIN
systemctl enable suite-live.service >/dev/null 2>&1
