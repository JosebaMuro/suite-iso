export XDG_RUNTIME_DIR=/tmp/r HOME=/tmp/h WLR_BACKENDS=headless WLR_LIBINPUT_NO_DEVICES=1 WLR_RENDERER=pixman
mkdir -p $XDG_RUNTIME_DIR $HOME /tmp/o; chmod 700 $XDG_RUNTIME_DIR; sway --version; dpkg -l libgtk-3-0t64 libgl1-mesa-dri | tail -2
EF=/opt/herrero/herrero
v() { # nombre espacio_oculto entorno orden_posterior
  rm -rf /tmp/r/*; printf "$5\ndefault_border none\nfocus_on_window_activation none\noutput * mode --custom 1920x1080\n" > /tmp/c
  sway -c /tmp/c >/tmp/sw 2>&1 & sleep 3; export SWAYSOCK=$(ls /tmp/r/sway-ipc*); export WAYLAND_DISPLAY=$(cd /tmp/r; ls -d wayland-? | head -1)
  if [ "$2" = 1 ]; then swaymsg "workspace x; exec env LIBGL_ALWAYS_SOFTWARE=1 $3 $EF >/tmp/ef.$1 2>&1; workspace hud" >/dev/null
    for i in $(seq 200); do swaymsg -t get_tree | grep -q 'herrero' && break; sleep .1; done; swaymsg 'workspace x' >/dev/null
  else swaymsg "workspace x; exec env LIBGL_ALWAYS_SOFTWARE=1 $3 $EF >/tmp/ef.$1 2>&1" >/dev/null; fi
  sleep ${T:-7}; [ -n "$4" ] && { eval "$4"; sleep 4; }
  grim /tmp/o/$1.png; echo "== $1"; swaymsg -t get_tree | jq -c '..|objects|select(.pid?)|{app_id,shell,rect,geometry}'; grep -v "^\[ *[0-9.]*\]" /tmp/ef.$1 | tail -4
  python3 -c "
from PIL import Image
im=Image.open('/tmp/o/$1.png').convert('L').crop((0,0,1920,50)).point(lambda v:255*(v>90)); print('RESULTADO $1', im.getbbox())"
  swaymsg exit >/dev/null 2>&1; sleep 1; pkill -9 herrero; unset WAYLAND_DISPLAY SWAYSOCK; sleep 1
}
F='for_window [app_id=\"es.herrero.herrero\"] floating enable'
v 0calienta 0 "" ""
for n in 1 2 3; do
v A_oculto$n 1 "" ""
v B_visible$n 0 "" ""
v H_flota2s$n 1 "" "swaymsg [app_id=es.herrero.herrero] floating disable" "$F"
v J_software$n 1 "FLUTTER_LINUX_RENDERER=software" ""
done
v H0_flotante 1 "" "" "$F"
T=20 v K_x11 1 "GDK_BACKEND=x11" ""
T=3 v L_clic 1 "" "swaymsg 'seat - cursor move 5 5'; swaymsg workspace otro; sleep 1; swaymsg workspace x"
python3 - <<'P'
import glob,io,base64
from PIL import Image
f=[x for x in sorted(glob.glob('/tmp/o/*.png')) if x[-5] in '01esco2']; f=f[:12]; h=Image.new('RGB',(4*485,3*275),(90,0,90))
for i,x in enumerate(f): h.paste(Image.open(x).convert('RGB').resize((480,270)),(i%4*485,i//4*275))
b=io.BytesIO(); h.save(b,'JPEG',quality=60); b=base64.b64encode(b.getvalue()).decode()
print('FOTOS',f)
for i in range(0,len(b),4000): print('@@B64 '+b[i:i+4000])
P
