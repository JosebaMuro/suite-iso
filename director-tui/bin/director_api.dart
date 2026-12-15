// Servidor local de Director de rol para la TUI en modo texto (director-tui).
//
// Usa la misma logica y los mismos datos que la app grafica (misma base de datos, ajustes, mapas,
// documentos y registros), sin Flutter: campañas, partida con el director (en directo), dados,
// fichas, PNJ, tramas, relojes, recuerdos fijados, mapas, documentacion, registros, secuelas,
// paquetes de historia y ajustes del motor de IA (FreeLLMAPI o modelo local con llama.cpp).
//
// Escucha solo en 127.0.0.1 (puerto DIRECTOR_API_PORT, 8696 por defecto).
import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:flutter/foundation.dart' show debugSilencio;
import 'package:path/path.dart' as p;

import 'package:director_api/rol/ai/ai_engine.dart';
import 'package:director_api/rol/ai/campaign_builder.dart';
import 'package:director_api/rol/ai/director.dart';
import 'package:director_api/rol/ai/freellmapi/freellmapi_local.dart';
import 'package:director_api/rol/ai/llama_service.dart';
import 'package:director_api/rol/ai/memory/graph.dart';
import 'package:director_api/rol/ai/memory/rag.dart';
import 'package:director_api/rol/ai/sequel_builder.dart';
import 'package:director_api/rol/ai/story_mix.dart';
import 'package:director_api/rol/core/db.dart';
import 'package:director_api/rol/core/models.dart';
import 'package:director_api/rol/core/portable.dart';
import 'package:director_api/rol/core/settings.dart';
import 'package:director_api/rol/core/story_package.dart';
import 'package:director_api/rol/docs/doc_library.dart';
import 'package:director_api/rol/game/dice.dart';
import 'package:director_api/rol/logs/log_service.dart';
import 'package:director_api/rol/maps/dungeon_generator.dart';
import 'package:director_api/rol/maps/map_renderer.dart';
import 'package:director_api/rol/maps/map_service.dart';

const version = '1.0.0';

late final DataRoot raiz;
late final JsonPrefs prefs;
late final AppSettings ajustes;
late final AppDatabase db;
late final LlamaService local;
late final AiEngine llm;
late final RagMemory rag;
late final KnowledgeGraph grafo;
late final MapService mapas;
late final LogService registros;
late final DocLibrary documentos;
final directores = <int, Director>{};
final sesiones = <int, GameSession>{};
final ocupadas = <int>{};

// ---------------------------------------------------------------- carpeta de datos (la misma que la GUI)
String carpetaDocumentos() {
  final home = Platform.environment['HOME'] ?? '/root';
  try {
    final r = Process.runSync('xdg-user-dir', ['DOCUMENTS']);
    final d = (r.stdout as String).trim();
    if (r.exitCode == 0 && d.isNotEmpty && d != home) return d;
  } catch (_) {}
  return p.join(home, 'Documents');
}

DataRoot localizarDatos() {
  final forzada = Platform.environment['DIRECTOR_DATOS'];
  if (forzada != null && forzada.isNotEmpty) return DataRoot(forzada);
  // como la app: carpeta portable "datos" junto al programa grafico si se puede escribir
  final gui = Platform.environment['DIRECTOR_GUI'] ?? '/opt/suite/director';
  final portable = p.join(gui, 'datos');
  if (Directory(gui).existsSync()) {
    try {
      Directory(portable).createSync(recursive: true);
      final f = File(p.join(portable, '.escritura'))..writeAsStringSync('ok');
      f.deleteSync();
      return DataRoot(portable);
    } catch (_) {}
  }
  return DataRoot(p.join(carpetaDocumentos(), 'DirectorDeRol'));
}

// ---------------------------------------------------------------- voces de los PNJ (como la app, sin el TTS)
int _hash(String s) {
  var h = 0x811c9dc5;
  for (final c in s.codeUnits) {
    h ^= c;
    h = (h * 0x01000193) & 0x7fffffff;
  }
  return h;
}

VoiceProfile asignarVoz(int campaignId, String name, String hint) {
  final h = _hash('$campaignId:$name');
  final hn = AppDatabase.normalize(hint);
  final female = hn.contains('mujer') || hn.contains('femen') || hn.contains('anciana') || hn.contains('nina') ||
      hn.contains('chica') || hn.contains('dama');
  final male = !female && (hn.contains('hombre') || hn.contains('mascul') || hn.contains('anciano') || hn.contains('nino'));
  final child = hn.contains('nino') || hn.contains('nina') || hn.contains('infantil');
  final old = hn.contains('anciano') || hn.contains('anciana') || hn.contains('viej');
  final deep = hn.contains('grave') || hn.contains('ronc') || hn.contains('villano') || hn.contains('profund');
  var pitch = female ? 1.2 : (male ? 0.85 : 1.0);
  var rate = 0.5;
  if (child) pitch += 0.35;
  if (old) {
    pitch -= 0.1;
    rate -= 0.08;
  }
  if (deep) pitch -= 0.15;
  pitch += ((h % 17) - 8) / 100.0;
  rate += ((h ~/ 17 % 9) - 4) / 100.0;
  final pack = prefs.getString('defaultNeuralPack') ?? '';
  if (prefs.getString('defaultVoiceEngine') == 'neural' && pack.isNotEmpty) {
    return VoiceProfile(
      engine: 'neural',
      neuralPack: pack,
      speakerId: 0,
      speed: (1.0 + ((h % 11) - 5) / 50.0) * (old ? 0.9 : 1.0),
      pitch: pitch.clamp(0.5, 2.0),
      rate: rate.clamp(0.2, 0.9),
    );
  }
  return VoiceProfile(engine: 'system', pitch: pitch.clamp(0.5, 2.0), rate: rate.clamp(0.2, 0.9));
}

// ---------------------------------------------------------------- servicios
DirectorConfig get configDirector => DirectorConfig(
      temperature: ajustes.temperature,
      maxTokens: ajustes.maxTokens,
      thinking: ajustes.thinking,
      thinkingBudget: ajustes.thinkingBudget,
      contextSize: ajustes.contextSize,
      worldEvery: ajustes.worldEvery,
    );

Director director(int id) {
  final d = directores.putIfAbsent(
      id,
      () => Director(
            db: db,
            llm: llm,
            rag: rag,
            graph: grafo,
            config: configDirector,
            voiceAssigner: asignarVoz,
          ));
  d.config = configDirector;
  return d;
}

CampaignBuilder constructor() =>
    CampaignBuilder(db: db, llm: llm, rag: rag, graph: grafo, voiceAssigner: asignarVoz);

Future<void> iniciar() async {
  raiz = localizarDatos();
  prefs = JsonPrefs(raiz.settingsFile);
  ajustes = AppSettings(prefs);
  db = AppDatabase.open(raiz.database, root: raiz);
  local = LlamaService(ajustes, raiz);
  final fl = EmbeddedFreeLlmApi.instance;
  fl.dataDir = () async => p.join(raiz.root, 'freellmapi');
  llm = AiEngine(ajustes, local, embedded: fl);
  rag = RagMemory(db, llm);
  grafo = KnowledgeGraph(db);
  mapas = MapService(db, llm, raiz.maps);
  registros = LogService(db, raiz.logs, exportsDir: raiz.exports);
  documentos = DocLibrary(db, rag, llm, raiz);
  await llm.init();
  if (ajustes.llmProvider == 'local' || ajustes.freeLlmFallbackLocal) {
    if (ajustes.chatModel.isNotEmpty) unawaited(local.loadChatModel().catchError((_) {}));
    if (ajustes.embedModel.isNotEmpty) unawaited(local.loadEmbedModel().catchError((_) {}));
  }
}

// ---------------------------------------------------------------- JSON de los modelos
String? fecha(DateTime? d) => d?.toIso8601String();

Map<String, dynamic> jCampana(Campaign c, {bool completa = false}) => {
      'id': c.id,
      'title': c.title,
      'theme': c.theme,
      'tone': c.tone,
      'setting': c.setting,
      'premise': c.premise,
      'location': c.location,
      'currentAct': c.currentAct,
      'acts': c.acts.length,
      'createdAt': fecha(c.createdAt),
      'updatedAt': fecha(c.updatedAt),
      'messages': db.messageCount(c.id!),
      if (completa) 'memory': c.memory,
      if (completa) 'bible': c.bible,
    };

Map<String, dynamic> jMensaje(ChatMessage m) => {
      'id': m.id,
      'sessionId': m.sessionId,
      'role': m.role.name,
      'speaker': m.speaker,
      'content': m.content,
      'thinking': m.thinking,
      'ts': fecha(m.ts),
    };

Map<String, dynamic> jSesion(GameSession s) => {
      'id': s.id,
      'number': s.number,
      'startedAt': fecha(s.startedAt),
      'endedAt': fecha(s.endedAt),
      'summary': s.summary,
    };

Map<String, dynamic> jPnj(Npc n) => {
      'id': n.id,
      'name': n.name,
      'description': n.description,
      'goal': n.goal,
      'attitude': n.attitude,
      'knows': n.knows,
      'lastSeen': n.lastSeen,
      'voiceHint': n.voiceHint,
      'voice': n.voice.toJson(),
    };

Map<String, dynamic> jFicha(CharacterState c) => {'id': c.id, 'name': c.name, ...c.toJson()};

Map<String, dynamic> jTrama(PlotThread t) =>
    {'id': t.id, 'kind': t.kind, 'text': t.text, 'open': t.open, 'session': t.session, 'createdAt': fecha(t.createdAt)};

Map<String, dynamic> jReloj(WorldClock c) => {
      'id': c.id,
      'name': c.name,
      'owner': c.owner,
      'segments': c.segments,
      'filled': c.filled,
      'consequence': c.consequence,
      'active': c.active,
      'stance': c.stance,
    };

Map<String, dynamic> jRecuerdo(PinnedMemory m) => {'id': m.id, 'text': m.text, 'createdAt': fecha(m.createdAt)};

Map<String, dynamic> jMapa(MapRecord m) => {
      'id': m.id,
      'campaignId': m.campaignId,
      'title': m.title,
      'kind': m.kind,
      'seed': m.seed,
      'imagePath': m.imagePath,
      'key': _json(m.keyJson),
      'createdAt': fecha(m.createdAt),
    };

Map<String, dynamic> jDocumento(DocumentRecord d) => {
      'id': d.id,
      'campaignId': d.campaignId,
      'title': d.title,
      'path': d.path,
      'kind': d.kind,
      'chars': d.chars,
      'chunks': d.chunks,
      'pendingEmbeddings': d.pendingEmbeddings,
      'addedAt': fecha(d.addedAt),
    };

Object? _json(String s) {
  try {
    return jsonDecode(s);
  } catch (_) {
    return s;
  }
}

Map<String, dynamic> estado() => {
      'version': version,
      'logica': _versionLogica(),
      'datos': raiz.root,
      'motor': llm.label,
      'listo': llm.isReady,
      'proveedor': ajustes.llmProvider,
      'freellmapi': {
        'integrado': ajustes.freeLlmEmbedded,
        'incluido': llm.bundled,
        'url': ajustes.freeLlmUrl,
        'modelo': ajustes.freeLlmModel,
        'preparado': llm.freeLlmReady,
        'ultimoError': llm.lastError,
      },
      'local': {
        'listo': local.isReady,
        'modelo': local.loadedModel,
        'mensaje': local.message,
        'progreso': local.progress,
        'backend': local.backendName,
        'vision': local.vision,
        'embeddings': local.canEmbed,
      },
      'campanas': db.campaigns().length,
      'ocupadas': ocupadas.toList(),
    };

String _versionLogica() {
  try {
    return File(p.join(p.dirname(Platform.script.toFilePath()), 'VERSION')).readAsStringSync().trim();
  } catch (_) {
    return '';
  }
}

// ---------------------------------------------------------------- utilidades HTTP
class Fallo implements Exception {
  Fallo(this.codigo, this.mensaje);
  final int codigo;
  final String mensaje;
}

Future<Map<String, dynamic>> cuerpo(HttpRequest r) async {
  final t = await utf8.decoder.bind(r).join();
  if (t.trim().isEmpty) return {};
  final v = jsonDecode(t);
  if (v is! Map) throw Fallo(400, 'el cuerpo debe ser un objeto JSON');
  return v.cast<String, dynamic>();
}

Future<void> responder(HttpRequest r, Object? datos, [int codigo = 200]) async {
  r.response
    ..statusCode = codigo
    ..headers.contentType = ContentType.json
    ..write(jsonEncode(datos));
  await r.response.close();
}

/// Respuesta en directo (text/event-stream): cada evento es una linea `data: {json}`.
class Directo {
  Directo(this.r) {
    r.response
      ..statusCode = 200
      ..headers.set('content-type', 'text/event-stream; charset=utf-8')
      ..headers.set('cache-control', 'no-cache')
      ..bufferOutput = false;
  }
  final HttpRequest r;
  Future<void> _cola = Future.value();

  // las escrituras van en cola: escribir mientras otra se vuelca lanza un error y se perderia el evento
  void enviar(Map<String, dynamic> e) {
    final linea = 'data: ${jsonEncode(e)}\n\n';
    _cola = _cola.then((_) async {
      r.response.write(linea);
      await r.response.flush();
    }).catchError((_) {});
  }

  Future<void> cerrar() async {
    await _cola;
    try {
      await r.response.close();
    } catch (_) {}
  }
}

Campaign campana(int id) => db.campaign(id) ?? (throw Fallo(404, 'no existe la campaña $id'));

int entero(Object? v, [int d = 0]) => v is num ? v.toInt() : int.tryParse('$v') ?? d;

List<CampaignPlayer> jugadores(Object? lista) {
  final r = <CampaignPlayer>[];
  for (final j in (lista as List? ?? const [])) {
    final m = (j as Map).cast<String, dynamic>();
    final nombre = '${m['player'] ?? m['playerName'] ?? ''}'.trim();
    if (nombre.isEmpty) continue;
    final pl = db.upsertPlayer(nombre);
    r.add(CampaignPlayer(
      playerId: pl.id!,
      playerName: pl.name,
      characterName: '${m['character'] ?? m['characterName'] ?? ''}'.trim(),
      characterSheet: '${m['sheet'] ?? m['characterSheet'] ?? ''}'.trim(),
    ));
  }
  return r;
}

GameSession sesionAbierta(Campaign c) {
  final abierta = sesiones[c.id!];
  if (abierta != null && abierta.endedAt == null) return abierta;
  final d = director(c.id!);
  final last = db.lastSession(c.id!);
  final s = (last != null && last.endedAt == null) ? last : d.startSession(c);
  d.prepare(c);
  sesiones[c.id!] = s;
  return s;
}

/// Lo que hace la app tras cada respuesta del director (sin voz ni musica).
Future<Map<String, dynamic>> despues(Campaign c, GameSession s, DirectorDone e) async {
  final extra = <String, dynamic>{
    'message': jMensaje(e.message),
    'notes': e.notes,
    'rolls': e.parsed.rolls,
    'music': e.parsed.musicSuggestion,
  };
  final m = e.parsed.mapRequest;
  if (m != null) {
    try {
      final rec = await mapas.create(kind: m.kind, title: m.title, campaign: db.campaign(c.id!));
      extra['map'] = jMapa(rec);
    } catch (err) {
      extra['mapError'] = '$err';
    }
  }
  try {
    await registros.writeSession(db.campaign(c.id!)!, s);
  } catch (_) {}
  return extra;
}

Future<void> turno(HttpRequest r, Campaign c, Stream<DirectorEvent> eventos) async {
  if (!ocupadas.add(c.id!)) throw Fallo(409, 'el director ya está respondiendo en esta campaña');
  final s = sesionAbierta(c);
  final out = Directo(r);
  try {
    await for (final e in eventos) {
      switch (e) {
        case DirectorThinking(:final thinking):
          out.enviar({'type': 'thinking', 'text': thinking});
        case DirectorPartial(:final text):
          out.enviar({'type': 'partial', 'text': text});
        case DirectorDone():
          out.enviar({'type': 'done', ...await despues(c, s, e)});
      }
    }
  } catch (err) {
    out.enviar({'type': 'error', 'message': '$err'});
  } finally {
    ocupadas.remove(c.id!);
    await out.cerrar();
  }
}

Future<void> conPasos(HttpRequest r, Future<Object?> Function(void Function(String) paso) trabajo) async {
  final out = Directo(r);
  try {
    final res = await trabajo((t) => out.enviar({'type': 'step', 'text': t}));
    out.enviar({'type': 'done', 'result': res});
  } catch (err) {
    out.enviar({'type': 'error', 'message': '$err'});
  } finally {
    await out.cerrar();
  }
}

Future<void> texto(HttpRequest r, Stream<String> trozos) async {
  final out = Directo(r);
  try {
    await for (final t in trozos) {
      out.enviar({'type': 'chunk', 'text': t});
    }
    out.enviar({'type': 'done'});
  } catch (err) {
    out.enviar({'type': 'error', 'message': '$err'});
  } finally {
    await out.cerrar();
  }
}

List<String> modelosLocales() {
  final d = Directory(raiz.models);
  if (!d.existsSync()) return [];
  return [
    for (final f in d.listSync(recursive: true).whereType<File>())
      if (f.path.toLowerCase().endsWith('.gguf')) f.path
  ]..sort();
}

// ---------------------------------------------------------------- rutas
Future<void> atender(HttpRequest r) async {
  final seg = r.uri.pathSegments;
  final m = r.method;
  final q = r.uri.queryParameters;
  String ruta(int i) => i < seg.length ? seg[i] : '';
  if (ruta(0) != 'api') throw Fallo(404, 'ruta desconocida');
  final a = ruta(1);

  // estado y ajustes
  if (a == 'estado' && m == 'GET') return responder(r, estado());
  if (a == 'ajustes' && m == 'GET') {
    return responder(r, jsonDecode(File(raiz.settingsFile).existsSync() ? File(raiz.settingsFile).readAsStringSync() : '{}'));
  }
  if (a == 'ajustes' && (m == 'PUT' || m == 'POST')) {
    final b = await cuerpo(r);
    for (final e in b.entries) {
      if (e.value != null) prefs.set(e.key, e.value as Object);
    }
    directores.clear();
    return responder(r, {'ok': true, 'estado': estado()});
  }
  if (a == 'motor') {
    final acc = ruta(2);
    if (acc == 'modelos') return responder(r, {'modelos': modelosLocales(), 'carpeta': raiz.models});
    if (acc == 'cargar' && m == 'POST') {
      final b = await cuerpo(r);
      if (b['modelo'] is String && (b['modelo'] as String).isNotEmpty) ajustes.chatModel = b['modelo'] as String;
      await local.loadChatModel();
      return responder(r, estado());
    }
    if (acc == 'descargar' && m == 'POST') {
      await local.shutdown();
      return responder(r, estado());
    }
    if (acc == 'iniciar' && m == 'POST') {
      await llm.init();
      return responder(r, estado());
    }
  }

  // jugadores
  if (a == 'jugadores' && m == 'GET') {
    return responder(r, [for (final x in db.players()) {'id': x.id, 'name': x.name, 'notes': x.notes}]);
  }

  // dados
  if (a == 'dados' && m == 'POST') {
    final b = await cuerpo(r);
    final expr = '${b['expr'] ?? 'd20'}';
    final res = Dice().roll(expr);
    if (res == null) throw Fallo(400, 'expresión de dados no válida (p. ej. d20, 2d6+3)');
    return responder(r, {'expr': expr, 'text': res.toString(), 'total': res.total, 'dice': res.rolls});
  }

  // mapas sueltos
  if (a == 'mapas' && m == 'GET' && ruta(2).isEmpty) {
    final cid = q['campana'] == null ? null : entero(q['campana']);
    return responder(r, [for (final x in db.maps(campaignId: cid)) jMapa(x)]);
  }
  if (a == 'mapas' && m == 'POST' && ruta(2).isEmpty) {
    final b = await cuerpo(r);
    final cid = b['campana'] == null ? null : entero(b['campana']);
    final rec = await mapas.create(
      kind: '${b['tipo'] ?? 'mazmorra'}',
      title: '${b['titulo'] ?? 'Mapa'}',
      campaign: cid == null ? null : db.campaign(cid),
      seed: b['semilla'] == null ? null : entero(b['semilla']),
      describeWithAi: b['describir'] != false,
    );
    return responder(r, jMapa(rec));
  }
  if (a == 'mapas' && ruta(2).isNotEmpty) {
    final id = entero(ruta(2));
    final rec = db.maps().where((x) => x.id == id).firstOrNull ?? (throw Fallo(404, 'no existe el mapa'));
    if (m == 'DELETE') {
      db.deleteMap(id);
      return responder(r, {'ok': true});
    }
    final mapa = DungeonGenerator.generate(kind: rec.kind, seed: rec.seed);
    return responder(r, {...jMapa(rec), 'ascii': MapRenderer.ascii(mapa)});
  }

  // documentacion
  if (a == 'documentos') {
    if (m == 'GET' && ruta(2).isEmpty) {
      final cid = q['campana'] == null ? null : entero(q['campana']);
      return responder(r, {
        'documentos': [for (final d in db.documents(campaignId: cid)) jDocumento(d)],
        'trabajos': [for (final j in documentos.jobs) {'name': j.name, 'step': j.step, 'progress': j.progress, 'error': j.error}],
      });
    }
    if (m == 'POST' && ruta(2) == 'aprender') {
      final b = await cuerpo(r);
      final ruta_ = '${b['ruta'] ?? ''}';
      final cid = b['campana'] == null ? null : entero(b['campana']);
      return conPasos(r, (paso) async {
        if (Directory(ruta_).existsSync()) {
          paso('Leyendo la carpeta…');
          return {'documentos': await documentos.learnFolder(ruta_, campaignId: cid)};
        }
        if (!File(ruta_).existsSync()) throw Fallo(404, 'no existe $ruta_');
        paso('Leyendo $ruta_…');
        final d = await documentos.learn(ruta_, campaignId: cid, title: (b['titulo'] as String?));
        return d == null ? null : jDocumento(d);
      });
    }
    if (m == 'POST' && ruta(2) == 'preguntar') {
      final b = await cuerpo(r);
      final cid = b['campana'] == null ? null : entero(b['campana']);
      return texto(r, documentos.ask('${b['pregunta'] ?? ''}', campaignId: cid));
    }
    if (m == 'DELETE' && ruta(2).isNotEmpty) {
      final id = entero(ruta(2));
      final d = db.documents().where((x) => x.id == id).firstOrNull ?? (throw Fallo(404, 'no existe el documento'));
      documentos.remove(d);
      return responder(r, {'ok': true});
    }
  }

  // paquetes de historia
  if (a == 'paquetes' && m == 'POST' && ruta(2) == 'importar') {
    final b = await cuerpo(r);
    final fichero = '${b['ruta'] ?? ''}';
    if (!File(fichero).existsSync()) throw Fallo(404, 'no existe $fichero');
    final rep = await StoryPackage.importFile(db, fichero, root: raiz, settings: ajustes);
    return responder(r, {'campaign': jCampana(rep.campaign), 'documents': rep.documents, 'tracks': rep.tracks,
                         'images': rep.images, 'backgrounds': rep.backgrounds});
  }

  // campanas
  if (a == 'campanas') {
    if (ruta(2).isEmpty) {
      if (m == 'GET') return responder(r, [for (final c in db.campaigns()) jCampana(c)]);
      if (m == 'POST') {
        final b = await cuerpo(r);
        final pl = jugadores(b['jugadores']);
        if (pl.isEmpty) throw Fallo(400, 'añade al menos un jugador');
        final actos = entero(b['actos'], 3).clamp(1, 12);
        return conPasos(r, (paso) async {
          final c = await constructor().create(
            theme: '${b['tema'] ?? 'Fantasía medieval'}',
            tone: '${b['tono'] ?? 'Épico'}',
            acts: actos,
            ideas: '${b['ideas'] ?? ''}',
            players: pl,
            title: '${b['titulo'] ?? ''}',
            mix: StoryMix.roll(acts: actos),
            onStep: paso,
          );
          if (b['libro'] != false) await constructor().writeBook(c, onStep: paso);
          return jCampana(db.campaign(c.id!)!);
        });
      }
    }
    if (ruta(2) == 'importar' && m == 'POST') {
      final b = await cuerpo(r);
      final fichero = '${b['ruta'] ?? ''}';
      final biblia = (jsonDecode(await File(fichero).readAsString()) as Map).cast<String, dynamic>();
      final c = await constructor().import(biblia,
          theme: '${b['tema'] ?? ''}', tone: '${b['tono'] ?? ''}', players: jugadores(b['jugadores']),
          fallbackTitle: '${b['titulo'] ?? ''}');
      return responder(r, jCampana(c));
    }

    final c = campana(entero(ruta(2)));
    final id = c.id!;
    final acc = ruta(3);
    if (acc.isEmpty && m == 'GET') {
      return responder(r, {
        ...jCampana(c, completa: true),
        'players': [
          for (final x in db.campaignPlayers(id))
            {'playerId': x.playerId, 'player': x.playerName, 'character': x.characterName, 'sheet': x.characterSheet}
        ],
        'sessions': [for (final s in db.sessions(id)) jSesion(s)],
        'npcs': [for (final n in db.npcs(id)) jPnj(n)],
        'characters': [for (final x in db.charStates(id)) jFicha(x)],
        'threads': [for (final t in db.plotThreads(id)) jTrama(t)],
        'clocks': [for (final x in db.clocks(id)) jReloj(x)],
        'pins': [for (final x in db.pins(id)) jRecuerdo(x)],
        'maps': [for (final x in db.maps(campaignId: id)) jMapa(x)],
      });
    }
    if (acc.isEmpty && m == 'DELETE') {
      db.deleteCampaign(id);
      directores.remove(id);
      sesiones.remove(id);
      return responder(r, {'ok': true});
    }
    if (acc.isEmpty && (m == 'PUT' || m == 'PATCH')) {
      final b = await cuerpo(r);
      if (b['title'] is String) c.title = b['title'] as String;
      if (b['premise'] is String) c.premise = b['premise'] as String;
      if (b['location'] is String) c.location = b['location'] as String;
      if (b['memory'] is String) c.memory = b['memory'] as String;
      if (b['bible'] is Map) c.bible = (b['bible'] as Map).cast<String, dynamic>();
      db.updateCampaign(c);
      return responder(r, jCampana(c, completa: true));
    }
    switch (acc) {
      case 'sesion':
        final s = sesionAbierta(c);
        var msgs = db.messagesForSession(s.id!);
        final previos = msgs.isEmpty ? db.recentMessages(id, limit: 4) : <ChatMessage>[];
        return responder(r, {
          'session': jSesion(s),
          'messages': [for (final x in msgs) jMensaje(x)],
          'previous': [for (final x in previos) jMensaje(x)],
          'players': [
            for (final x in db.campaignPlayers(id)) x.characterName.isEmpty ? x.playerName : x.characterName
          ],
          'motor': llm.label,
          'listo': llm.isReady,
        });
      case 'turno':
        final b = await cuerpo(r);
        if (!llm.isReady) throw Fallo(409, 'Activa FreeLLMAPI o carga un modelo local en Ajustes');
        final s = sesionAbierta(c);
        return turno(
            r,
            c,
            director(id).playerTurn(
              campaign: c,
              session: s,
              speaker: '${b['quien'] ?? 'Jugador'}',
              text: '${b['texto'] ?? ''}',
              situations: db.situations().map((e) => e.name).toList(),
              images: [for (final i in (b['imagenes'] as List? ?? const [])) '$i'],
            ));
      case 'regenerar':
        if (!llm.isReady) throw Fallo(409, 'Activa FreeLLMAPI o carga un modelo local en Ajustes');
        final s = sesionAbierta(c);
        return turno(r, c,
            director(id).regenerate(campaign: c, session: s, situations: db.situations().map((e) => e.name).toList()));
      case 'tirada':
        // tirada que pide el director: [[tirada: Kael | Percepcion CD 15]]
        final b = await cuerpo(r);
        final req = RollRequest.parse('${b['peticion'] ?? ''}');
        final quien = req.who.isNotEmpty ? req.who : '${b['quien'] ?? ''}';
        final ficha = quien.isEmpty ? null : director(id).state.find(id, quien);
        final nombre = ficha?.name ?? (quien.isEmpty ? 'Jugador' : quien);
        final chk = SkillCheck.roll(req, who: nombre, modifier: ficha?.modFor(req.skill) ?? 0);
        return responder(r, {'text': chk.describe(), 'quien': nombre});
      case 'terminar':
        final s = sesionAbierta(c);
        final resumen = await director(id).endSession(c, s);
        try {
          await registros.writeSession(db.campaign(id)!, s);
        } catch (_) {}
        sesiones.remove(id);
        return responder(r, {'summary': resumen, 'session': s.number});
      case 'nota':
        final b = await cuerpo(r);
        final s = sesionAbierta(c);
        final msg = director(id).tableNote(c, s, ['${b['texto'] ?? ''}']);
        return responder(r, msg == null ? null : jMensaje(msg));
      case 'dias':
        final b = await cuerpo(r);
        final s = sesionAbierta(c);
        return responder(r, {'notes': director(id).skipTime(c, s, entero(b['dias'], 1).clamp(1, 3650))});
      case 'fijar':
        final b = await cuerpo(r);
        final t = '${b['texto'] ?? ''}'.trim();
        if (t.isEmpty) throw Fallo(400, 'texto vacío');
        return responder(r, jRecuerdo(db.addPin(PinnedMemory(campaignId: id, text: t))));
      case 'recuerdos':
        if (m == 'DELETE') {
          db.deletePin(entero(ruta(4)));
          return responder(r, {'ok': true});
        }
        return responder(r, [for (final x in db.pins(id)) jRecuerdo(x)]);
      case 'tramas':
        if (m == 'POST') {
          final b = await cuerpo(r);
          final t = db.addPlotThread(PlotThread(campaignId: id, kind: '${b['kind'] ?? 'pendiente'}', text: '${b['text'] ?? ''}'));
          return responder(r, t == null ? null : jTrama(t));
        }
        if (m == 'PUT') {
          final b = await cuerpo(r);
          final t = db.plotThreads(id).where((x) => x.id == entero(ruta(4))).firstOrNull ?? (throw Fallo(404, 'no existe'));
          if (b['open'] is bool) t.open = b['open'] as bool;
          if (b['text'] is String) t.text = b['text'] as String;
          db.updatePlotThread(t);
          return responder(r, jTrama(t));
        }
        if (m == 'DELETE') {
          db.deletePlotThread(entero(ruta(4)));
          return responder(r, {'ok': true});
        }
        return responder(r, [for (final t in db.plotThreads(id)) jTrama(t)]);
      case 'fichas':
        if (m == 'PUT') {
          final b = await cuerpo(r);
          final f = db.charStates(id).where((x) => x.id == entero(ruta(4))).firstOrNull ?? (throw Fallo(404, 'no existe'));
          if (b['hp'] != null) f.hp = entero(b['hp'], f.hp);
          if (b['maxHp'] != null) f.maxHp = entero(b['maxHp'], f.maxHp);
          if (b['gold'] != null) f.gold = entero(b['gold'], f.gold);
          if (b['notes'] is String) f.notes = b['notes'] as String;
          if (b['conditions'] is List) f.conditions = [for (final x in b['conditions'] as List) '$x'];
          return responder(r, jFicha(db.saveCharState(f)));
        }
        return responder(r, [for (final x in director(id).state.ensureCharacters(id)) jFicha(x)]);
      case 'pnj':
        if (m == 'DELETE') {
          db.deleteNpc(entero(ruta(4)));
          return responder(r, {'ok': true});
        }
        return responder(r, [for (final n in db.npcs(id)) jPnj(n)]);
      case 'relojes':
        return responder(r, [for (final x in db.clocks(id)) jReloj(x)]);
      case 'mensajes':
        final ses = q['sesion'] == null ? null : entero(q['sesion']);
        final lista = ses == null ? db.recentMessages(id, limit: entero(q['limite'], 200)) : db.messagesForSession(ses);
        return responder(r, [for (final x in lista) jMensaje(x)]);
      case 'grafo':
        return responder(r, {
          'entities': [
            for (final e in db.entities(id)) {'id': e.id, 'name': e.name, 'type': e.type, 'description': e.description}
          ],
          'relations': [
            for (final x in db.relations(id))
              {'id': x.id, 'source': x.sourceName, 'relation': x.relation, 'target': x.targetName, 'ended': x.ended}
          ],
        });
      case 'registros':
        final b = await cuerpo(r);
        return texto(r, director(id).askAboutLogs(c, '${b['pregunta'] ?? ''}'));
      case 'exportar':
        final b = await cuerpo(r);
        if (b['formato'] == 'texto') {
          return responder(r, {'ruta': await registros.exportCampaign(c)});
        }
        Directory(raiz.exports).createSync(recursive: true);
        final seguro = LogService.safe(c.title).replaceAll(' ', '_');
        final destino = '${b['ruta'] ?? p.join(raiz.exports, '$seguro.${StoryPackage.extension}')}';
        final bytes = await StoryPackage.exportToFile(db, id, destino, root: raiz, settings: ajustes);
        return responder(r, {'ruta': destino, 'bytes': bytes});
      case 'libro':
        return conPasos(r, (paso) async {
          await constructor().writeBook(c, onStep: paso);
          return jCampana(db.campaign(id)!, completa: true);
        });
      case 'secuela':
        final sb = SequelBuilder(db: db, llm: llm, rag: rag, graph: grafo, builder: constructor(), root: raiz);
        if (m == 'GET') {
          return responder(r, [
            for (final e in sb.candidates(id))
              {'name': e.name, 'kind': e.kind, 'description': e.description, 'fallen': e.fallen}
          ]);
        }
        final b = await cuerpo(r);
        return conPasos(r, (paso) async {
          final nueva = await sb.create(
            source: c,
            keep: {for (final k in (b['mantener'] as List? ?? const [])) '$k'},
            acts: entero(b['actos'], 3),
            ideas: '${b['ideas'] ?? ''}',
            title: '${b['titulo'] ?? ''}',
            onStep: paso,
          );
          return jCampana(nueva);
        });
    }
  }
  throw Fallo(404, 'ruta desconocida: $m ${r.uri.path}');
}

Future<void> main(List<String> args) async {
  debugSilencio = Platform.environment['DIRECTOR_DEPURAR'] == null;
  final puerto = int.tryParse(Platform.environment['DIRECTOR_API_PORT'] ?? '') ?? 8696;
  await iniciar();
  final srv = await HttpServer.bind(InternetAddress.loopbackIPv4, puerto);
  stdout.writeln('Director de rol (API para la TUI) en http://127.0.0.1:$puerto · datos en ${raiz.root}');
  ProcessSignal.sigterm.watch().listen((_) async {
    await llm.shutdown();
    db.close();
    exit(0);
  });
  await for (final r in srv) {
    unawaited(() async {
      try {
        await atender(r);
      } on Fallo catch (f) {
        await responder(r, {'error': f.mensaje}, f.codigo).catchError((_) {});
      } catch (e) {
        await responder(r, {'error': '$e'}, 500).catchError((_) {});
      }
    }());
  }
}
