"""¿Se ve el HUD del kiosko en esta captura? Se reconoce por su título en color ámbar, arriba a la izquierda."""
import sys

from PIL import Image

im = Image.open(sys.argv[1]).convert("RGB")
w, h = im.size
zona = (im.getpixel((x, y)) for y in range(h // 9) for x in range(w // 5))
sys.exit(sum(abs(r - 0xe8) + abs(g - 0xa3) + abs(b - 0x3d) < 60 for r, g, b in zona) < 30)
