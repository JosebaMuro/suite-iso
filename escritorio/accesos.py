#!/usr/bin/env python3
"""Crea los accesos del menú del escritorio (con su icono) para los proyectos que hay instalados.

Lo llama chroot/personalizar.sh al construir la ISO. Los datos son los del panel: hud/apps.json.
"""
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

APPS = Path("/usr/share/applications")
ICONOS = Path("/usr/share/icons/hicolor/128x128/apps")
MENUS = Path("/etc/xdg/menus/applications-merged")
CARPETAS = Path("/usr/share/desktop-directories")
EMOJI = ImageFont.truetype("/usr/share/fonts/truetype/noto/NotoColorEmoji.ttf", 109)


def icono(nombre: str, emoji: str) -> None:
    im = Image.new("RGBA", (136, 128))
    ImageDraw.Draw(im).text((0, 0), emoji, font=EMOJI, embedded_color=True)
    im = im.crop(im.getbbox())
    lado = max(im.size)
    cuadro = Image.new("RGBA", (lado, lado))
    cuadro.paste(im, ((lado - im.width) // 2, (lado - im.height) // 2))
    cuadro.resize((128, 128), Image.LANCZOS).save(ICONOS / f"{nombre}.png")


def acceso(id_: str, nombre: str, desc: str, orden: str, emoji: str, categoria: str = "X-Suite") -> None:
    icono(f"suite-{id_}", emoji)
    (APPS / f"suite-{id_}.desktop").write_text(
        f"[Desktop Entry]\nType=Application\nName={nombre}\nComment={desc}\nExec={orden}\nIcon=suite-{id_}\n"
        f"Terminal=false\nCategories={categoria};\n", encoding="utf-8")


for d in (APPS, ICONOS, MENUS, CARPETAS):
    d.mkdir(parents=True, exist_ok=True)
for a in json.loads(Path("/opt/suite/hud/apps.json").read_text("utf-8"))["apps"]:
    if Path(a["requiere"]).exists():
        acceso(a["id"], a["nombre"], a["desc"], f"/usr/local/bin/suite-abrir {a['id']}", a["icono"])
acceso("preparar", "Preparar el equipo", "Wifi, avatares, modelos de IA, claves y proyectos del kiosko",
       "/usr/local/bin/suite-preparar", "⚙️", "X-Suite;Settings")
acceso("kiosko", "Abrir el kiosko", "Cierra el escritorio y abre los proyectos a pantalla completa",
       "/usr/local/bin/suite-escritorio kiosko", "🚀")
(CARPETAS / "suite.directory").write_text("[Desktop Entry]\nType=Directory\nName=Proyectos de la suite\nIcon=suite-kiosko\n", "utf-8")
(MENUS / "suite.menu").write_text("""<!DOCTYPE Menu PUBLIC "-//freedesktop//DTD Menu 1.0//EN" "http://www.freedesktop.org/standards/menu-spec/1.0/menu.dtd">
<Menu>
  <Name>Xfce</Name>
  <Menu>
    <Name>Suite</Name>
    <Directory>suite.directory</Directory>
    <Include><Category>X-Suite</Category></Include>
  </Menu>
</Menu>
""", "utf-8")
