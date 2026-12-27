apt-get install -y -qq --no-install-recommends gcc libc6-dev pkgconf libsdl2-dev libwayland-dev >/dev/null
bash kiosko/instalar.sh --solo-compilar; ln -s /opt/herrero/herrero /usr/local/bin/herrero
export XDG_RUNTIME_DIR=/tmp/r HOME=/tmp/h WLR_BACKENDS=headless WLR_LIBINPUT_NO_DEVICES=1 WLR_RENDERER=pixman SUITE_KIOSKO_ROOT=1
mkdir -p /tmp/r /tmp/h; chmod 700 /tmp/r; K=kiosko/suite-kiosko
$K & sleep 4; export SWAYSOCK=$(ls /tmp/r/sway-ipc*) W=$(cd /tmp/r; ls -d wayland-? | head -1)
for t in 1920x1080 1280x800; do swaymsg -- output HEADLESS-1 mode --custom $t >/dev/null; sleep 1
for n in 1 2 3 4 5 6; do $K abrir herrero; sleep 9; WAYLAND_DISPLAY=$W grim /tmp/$t.png
python3 -c "
from PIL import Image
im=Image.open('/tmp/$t.png').convert('L'); w,h=im.size
print('RESULTADO $t $n ancho', im.crop((0,0,w,50)).point(lambda v:255*(v>90)).getbbox(), 'abajo', im.crop((0,h-90,w,h)).point(lambda v:255*(v>25)).getbbox())"
$K cerrar herrero; for i in $(seq 40); do $K estado | grep -q "\"abiertas\": {}" && break; sleep .5; done; sleep 1; done; done; $K estado; tail -5 /tmp/h/.local/state/suite-kiosko/kiosko.log
