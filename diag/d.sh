apt-get install -y -qq --no-install-recommends gcc libc6-dev pkgconf libsdl2-dev libwayland-dev swaybg xdotool wtype >/dev/null
bash kiosko/instalar.sh --solo-compilar; ln -s /opt/herrero/herrero /usr/local/bin/herrero
export XDG_RUNTIME_DIR=/tmp/r HOME=/tmp/h WLR_BACKENDS=headless WLR_LIBINPUT_NO_DEVICES=1 WLR_RENDERER=pixman SUITE_KIOSKO_ROOT=1
mkdir -p /tmp/r /tmp/h; chmod 700 /tmp/r; K=kiosko/suite-kiosko
$K & sleep 4; export SWAYSOCK=$(ls /tmp/r/sway-ipc*) W=$(cd /tmp/r; ls -d wayland-? | head -1)
for t in 1920x1080 1280x800; do swaymsg -- output HEADLESS-1 mode --custom $t >/dev/null; sleep 1
for n in 1 2 3 4 5 6 7 8 9 10 11 12; do $K abrir herrero; sleep 9; WAYLAND_DISPLAY=$W grim /tmp/$t.png; cp /tmp/$t.png /tmp/f-$t-$n.png; $K estado | jq -c .; tail -2 /tmp/h/.local/state/suite-kiosko/herrero.log; ps ax -o pid,ppid,stat,args | grep [h]errero | cut -c1-90
python3 -c "
from PIL import Image
im=Image.open('/tmp/$t.png').convert('L'); w,h=im.size
print('RESULTADO $t $n ancho', im.crop((0,0,w,50)).point(lambda v:255*(v>90)).getbbox(), 'abajo', im.crop((0,h-90,w,h)).point(lambda v:255*(v>25)).getbbox())"
$K inicio >/dev/null; sleep 1; $K abrir herrero; sleep 2; WAYLAND_DISPLAY=$W wtype -s 500 -k Tab -s 100 -k Tab -s 100 "Nave de prueba" ; sleep 1.5; WAYLAND_DISPLAY=$W grim /tmp/v.png
python3 -c "
from PIL import Image, ImageChops
a=Image.open('/tmp/$t.png').convert('L'); b=Image.open('/tmp/v.png').convert('L')
print('RESPONDE $t $n', ImageChops.difference(a,b).point(lambda v:255*(v>30)).getbbox())"
$K cerrar herrero; for i in $(seq 40); do $K estado | grep -q "\"abiertas\": {}" && break; sleep .5; done; sleep 1; done; done; $K estado; tail -5 /tmp/h/.local/state/suite-kiosko/kiosko.log

python3 - <<'P'
import glob,io,base64
from PIL import Image
f=sorted(glob.glob('/tmp/f-1920*.png'))+sorted(glob.glob('/tmp/f-1280*.png'))[:3]; h=Image.new('RGB',(3*645,3*365),(90,0,90))
for i,x in enumerate(f): h.paste(Image.open(x).convert('RGB').resize((640,360)),(i%3*645,i//3*365))
b=io.BytesIO(); h.save(b,'JPEG',quality=70); b=base64.b64encode(b.getvalue()).decode()
for i in range(0,len(b),4000): print('@@B64 '+b[i:i+4000])
P
