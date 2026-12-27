export XDG_RUNTIME_DIR=/tmp/r HOME=/tmp/h WLR_BACKENDS=headless WLR_LIBINPUT_NO_DEVICES=1 WLR_RENDERER=pixman
mkdir -p $XDG_RUNTIME_DIR $HOME /tmp/o; chmod 700 $XDG_RUNTIME_DIR; sway --version; dpkg -l libgtk-3-0t64 libgl1-mesa-dri | tail -2
EF=/opt/herrero/herrero
v() { # nombre espacio_oculto entorno orden_posterior
  rm -rf /tmp/r/*; printf 'default_border none\nfocus_on_window_activation none\noutput * mode --custom 1920x1080\n' > /tmp/c
  sway -c /tmp/c >/tmp/sw 2>&1 & sleep 3; export SWAYSOCK=$(ls /tmp/r/sway-ipc*); export WAYLAND_DISPLAY=$(cd /tmp/r; ls -d wayland-? | head -1)
  if [ "$2" = 1 ]; then swaymsg "workspace x; exec env LIBGL_ALWAYS_SOFTWARE=1 $3 $EF >/tmp/ef.$1 2>&1; workspace hud" >/dev/null
    for i in $(seq 200); do swaymsg -t get_tree | grep -q 'herrero' && break; sleep .1; done; swaymsg 'workspace x' >/dev/null
  else swaymsg "workspace x; exec env LIBGL_ALWAYS_SOFTWARE=1 $3 $EF >/tmp/ef.$1 2>&1" >/dev/null; fi
  sleep 12; [ -n "$4" ] && { eval "$4"; sleep 4; }
  grim /tmp/o/$1.png; echo "== $1"; swaymsg -t get_tree | jq -c '..|objects|select(.pid?)|{app_id,shell,rect,geometry}'; grep -v "^\[ *[0-9.]*\]" /tmp/ef.$1 | tail -4
  swaymsg exit >/dev/null 2>&1; sleep 1; pkill -9 herrero; unset WAYLAND_DISPLAY SWAYSOCK; sleep 1
}
v A_oculto 1 "" ""
v B_visible 0 "" ""
v C_x11 1 "GDK_BACKEND=x11" ""
v D_gaps 1 "" "swaymsg gaps inner current set 20; sleep 1; swaymsg gaps inner current set 0"
v E_full 1 "" "swaymsg fullscreen enable"
v F_flota 1 "" "swaymsg floating enable; sleep 1; swaymsg resize set 900 600; sleep 1; swaymsg floating disable"
v G_debug 1 "WAYLAND_DEBUG=1" ""
grep -E "configure|subsurface|xdg_|set_window_geometry|attach|commit" /tmp/ef.G_debug | cut -c1-120 | awk 'NR<90'
python3 - <<'P'
import glob,io,base64
from PIL import Image
f=sorted(glob.glob('/tmp/o/*.png')); h=Image.new('RGB',(4*485,2*275),(90,0,90))
for i,x in enumerate(f): h.paste(Image.open(x).convert('RGB').resize((480,270)),(i%4*485,i//4*275))
b=io.BytesIO(); h.save(b,'JPEG',quality=70); b=base64.b64encode(b.getvalue()).decode()
print(f)
for i in range(0,len(b),4000): print('@@B64 '+b[i:i+4000])
P
