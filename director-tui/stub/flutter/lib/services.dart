// Sustituto de package:flutter/services.dart: los recursos de la app se leen de la carpeta
// del programa grafico (DIRECTOR_RECURSOS o /opt/suite/director/data/flutter_assets).
library;

import 'dart:io';
import 'dart:typed_data';

String get carpetaRecursos =>
    Platform.environment['DIRECTOR_RECURSOS'] ?? '/opt/suite/director/data/flutter_assets';

class AssetBundle {
  Future<ByteData> load(String key) async {
    final b = await File('$carpetaRecursos/$key').readAsBytes();
    return ByteData.sublistView(b);
  }

  Future<String> loadString(String key, {bool cache = true}) => File('$carpetaRecursos/$key').readAsString();
}

final AssetBundle rootBundle = AssetBundle();

class AssetManifest {
  AssetManifest._(this._lista);
  final List<String> _lista;

  static Future<AssetManifest> loadFromAssetBundle(AssetBundle bundle) async {
    final raiz = Directory(carpetaRecursos);
    final lista = <String>[];
    if (raiz.existsSync()) {
      for (final f in raiz.listSync(recursive: true).whereType<File>()) {
        lista.add(f.path.substring(raiz.path.length + 1));
      }
    }
    return AssetManifest._(lista);
  }

  List<String> listAssets() => _lista;
}
