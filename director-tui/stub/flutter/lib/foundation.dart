// Sustituto de package:flutter/foundation.dart: solo lo que usa la logica de Director de rol.
library;

import 'dart:io';

export 'dart:typed_data';

const bool kIsWeb = false;
const bool kDebugMode = false;
const bool kReleaseMode = true;
const bool kProfileMode = false;

bool debugSilencio = false;

void debugPrint(String? message, {int? wrapWidth}) {
  if (!debugSilencio && message != null) stderr.writeln(message);
}

typedef VoidCallback = void Function();

abstract class Listenable {
  void addListener(VoidCallback listener);
  void removeListener(VoidCallback listener);
}

class ChangeNotifier implements Listenable {
  final List<VoidCallback> _oyentes = [];

  bool get hasListeners => _oyentes.isNotEmpty;

  @override
  void addListener(VoidCallback listener) => _oyentes.add(listener);

  @override
  void removeListener(VoidCallback listener) => _oyentes.remove(listener);

  void notifyListeners() {
    for (final l in List.of(_oyentes)) {
      l();
    }
  }

  void dispose() => _oyentes.clear();
}

class ValueNotifier<T> extends ChangeNotifier {
  ValueNotifier(this._valor);
  T _valor;
  T get value => _valor;
  set value(T v) {
    if (v == _valor) return;
    _valor = v;
    notifyListeners();
  }
}

class _Protegido {
  const _Protegido();
}

const protected = _Protegido();
const mustCallSuper = _Protegido();
const visibleForTesting = _Protegido();
