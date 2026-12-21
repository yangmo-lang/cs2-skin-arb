import 'dart:convert';

import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart' show rootBundle;
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:wakelock_plus/wakelock_plus.dart';

import '../core/config.dart';
import '../core/names.dart';
import '../core/presets.dart';
import '../core/scanner.dart';
import '../core/sources.dart';
import 'http_factory.dart';

const sampleList = '''# CS2 飾品清單範例：一行一個名稱（中文或英文皆可，英文需與 Steam 市集名稱一致，含磨損括號）
# 以 # 開頭的行會被忽略
# --- 武器箱 ---
Chroma 2 Case
Fracture Case
Revolution Case
Recoil Case
Dreams & Nightmares Case
Kilowatt Case
Gallery Case
Snakebite Case
Prisma 2 Case
Clutch Case
# --- 步槍 / 狙擊 ---
AK-47 | Redline (Field-Tested)
AK-47 | Redline (Minimal Wear)
AK-47 | Asiimov (Field-Tested)
AK-47 | Bloodsport (Field-Tested)
AK-47 | Vulcan (Field-Tested)
AK-47 | Slate (Field-Tested)
AWP | Asiimov (Field-Tested)
AWP | Neo-Noir (Field-Tested)
AWP | Hyper Beast (Field-Tested)
AWP | Atheris (Field-Tested)
AWP | Chromatic Aberration (Field-Tested)
M4A4 | Neo-Noir (Field-Tested)
M4A4 | Asiimov (Field-Tested)
M4A4 | Buzz Kill (Field-Tested)
M4A1-S | Printstream (Field-Tested)
M4A1-S | Cyrex (Field-Tested)
M4A1-S | Hyper Beast (Field-Tested)
# --- 手槍 ---
USP-S | Kill Confirmed (Field-Tested)
USP-S | Neo-Noir (Field-Tested)
USP-S | Blood Tiger (Factory New)
Glock-18 | Water Elemental (Field-Tested)
Desert Eagle | Printstream (Field-Tested)
''';

enum SortKey { disc, save, volume }

class AppState extends ChangeNotifier {
  AppState({FlutterSecureStorage? secure}) : _secure = secure ?? const FlutterSecureStorage();
  final FlutterSecureStorage _secure;

  AppConfig config = AppConfig();
  String watchlist = '';
  NameDb db = NameDb.empty();
  Presets presets = Presets();
  bool loaded = false;

  // run state
  bool running = false;
  int done = 0;
  int total = 0;
  String current = '';
  List<ScanRow> rows = [];
  double? fx;
  String fxSource = '';
  final List<String> logs = [];
  String? notice; // one-shot message for a SnackBar
  CancelToken? _cancel;

  // filters
  bool onlyGood = false;
  String query = '';
  String platform = '全部';
  SortKey sort = SortKey.disc;

  Future<void> init() async {
    final p = await SharedPreferences.getInstance();
    String cookie = '';
    try {
      cookie = await _secure.read(key: 'buff_cookie') ?? '';
    } catch (_) {}
    final raw = p.getString('config');
    if (raw != null) {
      try {
        config = AppConfig.fromJson(jsonDecode(raw) as Map<String, dynamic>, cookie: cookie);
      } catch (_) {
        config = AppConfig(cookie: cookie);
      }
    } else {
      config = AppConfig(cookie: cookie);
    }
    watchlist = p.getString('watchlist') ?? '';
    try {
      final bytes = await rootBundle.load('assets/names_zh-TW.json.gz');
      db = await compute(_decodeDb, bytes.buffer.asUint8List());
    } catch (e) {
      logs.add('[名稱] 載入失敗：$e');
    }
    try {
      final bytes = await rootBundle.load('assets/presets.json.gz');
      presets = await compute(_decodePresets, bytes.buffer.asUint8List());
    } catch (e) {
      logs.add('[分類] 載入失敗：$e');
    }
    loaded = true;
    notifyListeners();
  }

  static Presets _decodePresets(Uint8List gz) => Presets.fromGzip(gz);

  static NameDb _decodeDb(Uint8List gz) => NameDb.fromGzip(gz);

  Future<void> saveConfig() async {
    final p = await SharedPreferences.getInstance();
    await p.setString('config', jsonEncode(config.toJson()));
    notifyListeners();
  }

  Future<void> saveCookie(String c) async {
    config.cookie = c.trim();
    try {
      if (config.cookie.isEmpty) {
        await _secure.delete(key: 'buff_cookie');
      } else {
        await _secure.write(key: 'buff_cookie', value: config.cookie);
      }
    } catch (e) {
      notice = '儲存 Cookie 失敗：$e';
    }
    notifyListeners();
  }

  /// 登入頁取得的 cookie：存進 secure storage，並切到 Buff 登入模式。
  Future<void> setLoginCookie(String c) async {
    await saveCookie(c);
  }

  Future<void> setWatchlist(String t) async {
    watchlist = t;
    final p = await SharedPreferences.getInstance();
    await p.setString('watchlist', t);
    notifyListeners();
  }

  /// Is this market_hash_name already in the list (comment lines don't count)?
  bool inWatchlist(String name) => parseNames(watchlist).contains(name.trim());

  /// Append names (deduped) to the list. Returns how many were actually added.
  Future<int> addToWatchlist(Iterable<String> names) async {
    final (text, added) = appendToText(watchlist, names);
    if (added > 0) await setWatchlist(text);
    return added;
  }

  void touch() => notifyListeners();

  // ---------- run ----------
  Future<void> start() async {
    if (running) return;
    final names = parseNames(watchlist);
    final loginMode = config.mode == 'buff' && config.cookie.trim().isNotEmpty;
    if (names.isEmpty && !loginMode) {
      notice = '清單是空的，請先到「清單」分頁輸入或載入範例';
      notifyListeners();
      return;
    }
    running = true;
    done = 0;
    total = 0;
    current = '準備中…';
    rows = [];
    logs.clear();
    _cancel = CancelToken();
    notifyListeners();
    try {
      await WakelockPlus.enable();
    } catch (_) {}
    final client = createHttpClient();
    try {
      final res = await runScan(
        config.copy(),
        names,
        db: db,
        client: client,
        cancel: _cancel!,
        log: (s) {
          logs.add(s);
          if (logs.length > 500) logs.removeAt(0);
        },
        progress: (d, t, text) {
          done = d;
          total = t;
          current = text;
          notifyListeners();
        },
        onRow: (r) {
          rows = [...rows, r];
          notifyListeners();
        },
      );
      rows = res.rows;
      fx = res.fx;
      fxSource = res.fxSource;
      if (res.rows.isEmpty) notice = '沒有可顯示的結果（請看設定的價格區間，或確認名稱）';
    } on Cancelled {
      sortRows(rows);
      notice = '已取消';
    } catch (e) {
      notice = '執行失敗：$e';
    } finally {
      client.close();
      running = false;
      _cancel = null;
      try {
        await WakelockPlus.disable();
      } catch (_) {}
      notifyListeners();
    }
  }

  void cancel() {
    _cancel?.cancel();
    current = '取消中…';
    notifyListeners();
  }

  // ---------- view ----------
  List<ScanRow> get visible {
    final q = query.trim().toLowerCase();
    final out = rows.where((r) {
      if (onlyGood && r.verdict != 'good') return false;
      if (platform != '全部' && r.best != platform) return false;
      if (q.isNotEmpty && !('${r.display} ${r.name}'.toLowerCase().contains(q))) return false;
      return true;
    }).toList();
    int cmpNullLast(double? a, double? b, {bool desc = false}) {
      if (a == null && b == null) return 0;
      if (a == null) return 1;
      if (b == null) return -1;
      return desc ? b.compareTo(a) : a.compareTo(b);
    }

    out.sort((a, b) {
      final c = switch (sort) {
        SortKey.disc => cmpNullLast(a.bestDisc, b.bestDisc),
        SortKey.save => cmpNullLast(a.savePct, b.savePct, desc: true),
        SortKey.volume => cmpNullLast(a.steamVolume?.toDouble(), b.steamVolume?.toDouble(), desc: true),
      };
      return c != 0 ? c : a.name.compareTo(b.name);
    });
    return out;
  }

  int get goodCount => rows.where((r) => r.verdict == 'good').length;
  double? get bestDisc {
    double? m;
    for (final r in rows) {
      if (r.bestDisc != null && (m == null || r.bestDisc! < m)) m = r.bestDisc;
    }
    return m;
  }
}
