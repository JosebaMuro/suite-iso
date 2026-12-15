// Dibujo de mapas sin Flutter (para el servidor de la TUI): mismo aspecto basico que el de la app,
// hecho con package:image. Sustituye a lib/maps/map_renderer.dart de Director de rol.
import 'dart:typed_data';

import 'package:image/image.dart' as img;

import 'dungeon_generator.dart';

class MapRenderer {
  static const cell = 22;
  static const margin = 60;

  static img.ColorRgb8 _c(int argb) => img.ColorRgb8((argb >> 16) & 0xff, (argb >> 8) & 0xff, argb & 0xff);

  static final _parchment = _c(0xEBDDBF);
  static final _colores = <Tile, img.ColorRgb8>{
    Tile.wall: _c(0x3E3329),
    Tile.floor: _c(0xFBF5E6),
    Tile.corridor: _c(0xF1E7D0),
    Tile.door: _c(0x8B5A2B),
    Tile.water: _c(0x7FA7C9),
    Tile.stairsUp: _c(0xC9B27F),
    Tile.stairsDown: _c(0xA88E5C),
    Tile.pillar: _c(0x6B5B4B),
    Tile.grass: _c(0xB9C98F),
    Tile.road: _c(0xD9C7A0),
    Tile.plaza: _c(0xE6D7B5),
    Tile.building: _c(0x9C6B4E),
    Tile.townWall: _c(0x5A4C3E),
    Tile.gate: _c(0x8B5A2B),
    Tile.field: _c(0xD8CF8A),
    Tile.tree: _c(0x5E7D4A),
    Tile.bridge: _c(0xA07A50),
  };

  static Future<Uint8List> renderPng(DungeonMap m, String title) async {
    final w = m.width * cell + margin * 2;
    final h = m.height * cell + margin * 2;
    final im = img.Image(width: w, height: h);
    img.fill(im, color: _parchment);
    final tinta = _c(0x2B211A);
    for (var y = 0; y < m.height; y++) {
      for (var x = 0; x < m.width; x++) {
        final t = m.tiles[y][x];
        if (t == Tile.wall && !m.isTown) continue;
        final x0 = margin + x * cell, y0 = margin + y * cell;
        img.fillRect(im, x1: x0, y1: y0, x2: x0 + cell - 1, y2: y0 + cell - 1, color: _colores[t] ?? _parchment);
        if (t != Tile.wall) {
          img.drawRect(im, x1: x0, y1: y0, x2: x0 + cell - 1, y2: y0 + cell - 1, color: _c(0xE0D2B4));
        }
      }
    }
    for (final r in m.rooms) {
      final cx = margin + r.cx * cell, cy = margin + r.cy * cell;
      img.fillCircle(im, x: cx, y: cy, radius: 12, color: _c(0xFFF8E8));
      img.drawCircle(im, x: cx, y: cy, radius: 12, color: tinta);
      img.drawString(im, '${r.number}', font: img.arial14, x: cx - (r.number > 9 ? 8 : 4), y: cy - 7, color: tinta);
    }
    img.drawString(im, title, font: img.arial24, x: margin, y: 18, color: tinta);
    return img.encodePng(im);
  }

  /// Version en texto para la consola.
  static String ascii(DungeonMap m) {
    const simbolos = {
      Tile.wall: '█', Tile.floor: '·', Tile.corridor: '░', Tile.door: '+', Tile.water: '~', Tile.stairsUp: '<',
      Tile.stairsDown: '>', Tile.pillar: 'o', Tile.grass: ',', Tile.road: '=', Tile.plaza: '#', Tile.building: '▓',
      Tile.townWall: '█', Tile.gate: 'H', Tile.field: '"', Tile.tree: '♣', Tile.bridge: '‡',
    };
    final g = [
      for (final row in m.tiles)
        [for (final t in row) t == Tile.wall && !m.isTown ? ' ' : simbolos[t] ?? '?']
    ];
    for (final r in m.rooms) {
      final s = '${r.number}';
      for (var i = 0; i < s.length && r.cx + i < m.width; i++) {
        g[r.cy][r.cx + i] = s[i];
      }
    }
    return g.map((r) => r.join()).join('\n');
  }
}
