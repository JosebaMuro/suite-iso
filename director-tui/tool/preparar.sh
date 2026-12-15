#!/usr/bin/env bash
# Copia en lib/rol/ la logica de Director de rol (sin la interfaz Flutter) desde su codigo fuente.
# Uso: tool/preparar.sh <carpeta de Rol-master>
set -euo pipefail
SRC="${1:?carpeta de Rol-master}"
AQUI="$(cd "$(dirname "$0")/.." && pwd)"
rm -rf "$AQUI/lib/rol"
mkdir -p "$AQUI/lib/rol"
cd "$SRC/lib"
# la interfaz, la voz, la musica, las imagenes y el PDF son de Flutter: siguen en la GUI del panel de la red local
find . -name '*.dart' \
  ! -path './ui/*' ! -path './voice/*' ! -path './music/*' ! -path './images/*' ! -path './export/*' \
  ! -name main.dart ! -name app_services.dart ! -name map_renderer.dart \
  ! -name base_library.dart ! -name freellmapi_android.dart ! -name bundled_models.dart \
  -exec cp --parents {} "$AQUI/lib/rol/" \;
# mapas: dibujo con package:image en vez de dart:ui
cp "$AQUI/tool/map_renderer.dart" "$AQUI/lib/rol/maps/map_renderer.dart"
# documentos: los PDF se leen con pdftotext (poppler-utils) en vez de Syncfusion (que es de Flutter)
perl -0pi -e "s|import 'package:syncfusion_flutter_pdf/pdf.dart';\n||; s|static String _pdf\(Uint8List bytes\) \{.*?\n  \}\n|static String _pdf(Uint8List bytes) {\n    final tmp = Directory.systemTemp.createTempSync('pdf');\n    try {\n      final f = File('\\\${tmp.path}/doc.pdf')..writeAsBytesSync(bytes);\n      final r = Process.runSync('pdftotext', ['-layout', f.path, '-']);\n      if (r.exitCode != 0) throw StateError('pdftotext: \\\${r.stderr}');\n      return r.stdout as String;\n    } finally {\n      tmp.deleteSync(recursive: true);\n    }\n  }\n|s" "$AQUI/lib/rol/docs/doc_extractor.dart"
grep -q pdftotext "$AQUI/lib/rol/docs/doc_extractor.dart" || { echo "no se pudo adaptar doc_extractor.dart" >&2; exit 1; }
git -C "$SRC" rev-parse --short HEAD > "$AQUI/lib/rol/VERSION" 2>/dev/null || date +%F > "$AQUI/lib/rol/VERSION"
echo "logica copiada: $(find "$AQUI/lib/rol" -name '*.dart' | wc -l) ficheros"
