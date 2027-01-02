"""¿Se ve el HUD del kiosko en esta captura? Se reconoce por su título en color ámbar, arriba a la izquierda.

  hud_visible.py CAPTURA [COLOR]        otro color de acento, en hexadecimal
  hud_visible.py CAPTURA escritorio     ¿se ve «Preparar el equipo» en el escritorio? (por su botón azul)
"""
import sys

from PIL import Image

im = Image.open(sys.argv[1]).convert("RGB")
w, h = im.size
que = sys.argv[2] if len(sys.argv) > 2 else "e8a33d"
if que == "escritorio":
    sys.exit(sum(n for n, (r, g, b) in im.getcolors(1 << 24) if abs(r - 19) + abs(g - 84) + abs(b - 153) < 50) < 1000)
R, G, B = bytes.fromhex(que)
zona = (im.getpixel((x, y)) for y in range(h // 9) for x in range(w // 5))
sys.exit(sum(abs(r - R) + abs(g - G) + abs(b - B) < 60 for r, g, b in zona) < 30)
