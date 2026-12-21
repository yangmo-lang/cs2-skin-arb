/// HTTP data sources: Steam, CS.MONEY, Buff, FX. UI independent.
import 'dart:async';
import 'dart:convert';

import 'package:http/http.dart' as http;

import 'config.dart';
import 'fees.dart';

const browserUa = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
    '(KHTML, like Gecko) Chrome/124.0 Safari/537.36';
// Steam answers browser UAs on /market/ with 429 more easily; a neutral UA is steadier.
const steamUa = 'CS-Arb/1.0 (public price viewer)';
const buffAnonCap = 100; // anonymous: page_num * page_size <= 100
const cmCountCap = 60;
const wears = ['Factory New', 'Minimal Wear', 'Field-Tested', 'Well-Worn', 'Battle-Scarred'];

class Cancelled implements Exception {
  @override
  String toString() => 'Cancelled';
}

class RateLimited implements Exception {
  final String url;
  RateLimited(this.url);
  @override
  String toString() => 'RateLimited($url)';
}

class BuffAuthError implements Exception {
  final String msg;
  BuffAuthError(this.msg);
  @override
  String toString() => 'BuffAuthError($msg)';
}

class HttpStatusError implements Exception {
  final int code;
  final String url;
  HttpStatusError(this.code, this.url);
  @override
  String toString() => 'HTTP $code';
}

/// Cooperative cancellation; sleep() wakes up immediately when cancelled.
class CancelToken {
  bool _cancelled = false;
  final _waiters = <Completer<void>>[];
  bool get isCancelled => _cancelled;

  void cancel() {
    _cancelled = true;
    for (final c in _waiters.toList()) {
      if (!c.isCompleted) c.complete();
    }
  }

  void check() {
    if (_cancelled) throw Cancelled();
  }

  Future<void> sleep(double seconds) async {
    check();
    final c = Completer<void>();
    _waiters.add(c);
    final t = Timer(Duration(milliseconds: (seconds * 1000).round()), () {
      if (!c.isCompleted) c.complete();
    });
    await c.future;
    t.cancel();
    _waiters.remove(c);
    check();
  }
}

String enc(String s) => Uri.encodeComponent(s);

/// General GET: network error / 5xx are retried; 429 and other 4xx throw.
Future<String> httpGet(http.Client client, String url,
    {Map<String, String>? headers, int timeout = 30, int retries = 3}) async {
  final h = {'User-Agent': browserUa, 'Accept-Language': 'en-US,en;q=0.9'};
  if (headers != null) h.addAll(headers);
  var delay = 2.0;
  Object? last;
  for (var i = 0; i < retries; i++) {
    try {
      final r = await client.get(Uri.parse(url), headers: h).timeout(Duration(seconds: timeout));
      if (r.statusCode == 429) throw RateLimited(url);
      if (r.statusCode >= 500) {
        last = HttpStatusError(r.statusCode, url);
      } else if (r.statusCode >= 400) {
        throw HttpStatusError(r.statusCode, url);
      } else {
        return utf8.decode(r.bodyBytes, allowMalformed: true);
      }
    } on RateLimited {
      rethrow;
    } on HttpStatusError {
      rethrow;
    } catch (e) {
      last = e;
    }
    if (i < retries - 1) await Future.delayed(Duration(milliseconds: (delay * 1000).round()));
    delay *= 2;
  }
  throw last ?? Exception('request failed');
}

// ---------- FX ----------
class FxResult {
  final double rate;
  final String source;
  const FxResult(this.rate, this.source);
}

final _fxSources = <(String, String, double? Function(dynamic))>[
  (
    'open.er-api.com',
    'https://open.er-api.com/v6/latest/USD',
    (d) => d['result'] == 'success' ? (d['rates']['TWD'] as num).toDouble() : null
  ),
  (
    'fawazahmed0 currency-api',
    'https://cdn.jsdelivr.net/npm/@fawazahmed0/currency-api@latest/v1/currencies/usd.json',
    (d) => (d['usd']['twd'] as num).toDouble()
  ),
  (
    'fawazahmed0 (pages.dev)',
    'https://latest.currency-api.pages.dev/v1/currencies/usd.json',
    (d) => (d['usd']['twd'] as num).toDouble()
  ),
];

Future<FxResult?> fetchFxRate(http.Client client, void Function(String) log) async {
  for (final (name, url, pick) in _fxSources) {
    try {
      final d = jsonDecode(await httpGet(client, url, timeout: 10, retries: 1));
      final rate = pick(d);
      if (rate != null && rate > 10 && rate < 100) return FxResult(rate, name);
    } catch (e) {
      log('[匯率] $name 失敗: $e');
    }
  }
  return null;
}

/// Decide the rate for this run: auto -> fetch (fallback to stored), else manual.
Future<FxResult> resolveFx(http.Client client, AppConfig cfg, void Function(String) log) async {
  final saved = cfg.fxRate > 0 ? cfg.fxRate : 32.0;
  if (cfg.fxAuto) {
    final r = await fetchFxRate(client, log);
    if (r != null) return FxResult(r.rate, '${r.source} 即時');
    log('[匯率] 自動取得失敗，改用已儲存的 $saved');
    return FxResult(saved, '已儲存值（自動取得失敗）');
  }
  return FxResult(saved, '手動輸入');
}

// ---------- Steam ----------
String steamListingUrl(String name) => 'https://steamcommunity.com/market/listings/730/${enc(name)}';

class SteamInfo {
  final double buyer;
  final int? volume;
  final double? median;
  final String src; // priceoverview | search
  double net = 0;
  SteamInfo(this.buyer, this.volume, this.median, this.src);
}

Future<dynamic> _steamJson(http.Client client, String url, CancelToken cancel, double interval,
    void Function(String) log,
    {int maxRetry = 3}) async {
  var delay = interval * 3 < 10.0 ? 10.0 : interval * 3;
  for (var attempt = 0; attempt <= maxRetry; attempt++) {
    cancel.check();
    try {
      final txt = await httpGet(client, url,
          headers: {'User-Agent': steamUa, 'Accept': 'application/json'}, retries: 2);
      return jsonDecode(txt);
    } on RateLimited {
      if (attempt >= maxRetry) rethrow;
      log('  [steam] 被限流 (429)，等待 ${delay.toStringAsFixed(0)} 秒後重試（${attempt + 1}/$maxRetry）');
      await cancel.sleep(delay);
      delay *= 2;
    }
  }
}

Future<SteamInfo?> steamPriceoverview(
    http.Client client, String name, CancelToken cancel, double interval, void Function(String) log) async {
  final url = 'https://steamcommunity.com/market/priceoverview/?appid=730&currency=30&market_hash_name=${enc(name)}';
  final d = await _steamJson(client, url, cancel, interval, log);
  if (d is! Map || d['success'] != true) return null;
  final buyer = parseTwd(d['lowest_price'] as String?);
  if (buyer == null || buyer == 0) return null;
  int? vol;
  final v = d['volume'];
  if (v != null) vol = int.tryParse(v.toString().replaceAll(',', ''));
  return SteamInfo(buyer, vol, parseTwd(d['median_price'] as String?), 'priceoverview');
}

/// Search fallback (USD only, converted with fx -> estimate). Only for names without a wear suffix.
Future<SteamInfo?> steamSearchFallback(http.Client client, String name, CancelToken cancel,
    double interval, void Function(String) log, double? fx) async {
  if (RegExp('\\((${wears.join('|')})\\)\\s*\$').hasMatch(name)) return null;
  if (fx == null) return null;
  final params = {
    'appid': 730,
    'strQuery': name,
    'start': 0,
    'count': 10,
    'filters': {},
    'price': {'eCurrency': 1},
    'accessoryFilters': {},
  };
  final url = 'https://steamcommunity.com/market/actions?q=Search&qp=${enc(jsonEncode([params]))}';
  final txt = await httpGet(client, url,
      headers: {'User-Agent': steamUa, 'x-valve-request-type': 'queryAction'}, retries: 2);
  final data = (jsonDecode(txt) as Map)['data'];
  if (data is! Map) return null;
  for (final r in (data['results'] as List? ?? [])) {
    if (r is Map && r['strHash'] == name && (r['eCurrency'] ?? 1) == 1) {
      final buyer = parseMoney(r['strMinSellSubtotal'] as String?);
      if (buyer != null && buyer > 0) {
        return SteamInfo((buyer * fx).roundToDouble(), null, null, 'search');
      }
    }
  }
  return null;
}

Future<SteamInfo?> getSteamPrice(http.Client client, String name, CancelToken cancel, double interval,
    void Function(String) log, double fx, double steamPct, double cs2Pct) async {
  SteamInfo? info;
  try {
    info = await steamPriceoverview(client, name, cancel, interval, log);
  } on Cancelled {
    rethrow;
  } on RateLimited {
    log('  [steam] priceoverview 持續 429');
  } catch (e) {
    log('  [steam] priceoverview 失敗: $e');
  }
  if (info == null) {
    try {
      info = await steamSearchFallback(client, name, cancel, interval, log, fx);
    } on Cancelled {
      rethrow;
    } on RateLimited {
      // ignore
    } catch (e) {
      log('  [steam] search 後備失敗: $e');
    }
  }
  if (info == null) return null;
  info.net = steamNetCents(toCents(info.buyer), steamPct, cs2Pct) / 100;
  return info;
}

// ---------- CS.MONEY ----------
String cmUrl(String name) => 'https://cs.money/market/buy/?search=${enc(name)}&sort=price&order=asc';

/// Parse the inline {"inventory":...} JSON out of the page; returns (minPriceUsd, count) or null.
(double, int)? parseCsmoneyPage(String page, String name) {
  final m = RegExp(r'>(\{"inventory".*?)</script>', dotAll: true).firstMatch(page);
  if (m == null) return null;
  final inv = (jsonDecode(m.group(1)!) as Map)['inventory']['items'] as List;
  final prices = <double>[];
  for (final i in inv) {
    if (i is! Map) continue;
    final full = (i['asset'] is Map && i['asset']['names'] is Map) ? i['asset']['names']['full'] : null;
    final c = (i['pricing'] is Map) ? i['pricing']['computed'] : null;
    // Bot listings with priceCoefficient != 1 (e.g. 0.84) are ~16% cheaper but are not
    // shown/buyable in the normal buy view; only count coefficient-1 listings.
    final k = (i['pricing'] is Map) ? i['pricing']['priceCoefficient'] : null;
    final isNormal = k == null || (k is num && (k - 1).abs() < 1e-6);
    if (full == name && isNormal && c is num && c != 0) prices.add(c.toDouble());
  }
  if (prices.isEmpty) return null;
  prices.sort();
  return (prices.first, prices.length);
}

Future<(double, int)?> queryCsmoney(http.Client client, String name) async =>
    parseCsmoneyPage(await httpGet(client, cmUrl(name)), name);

// ---------- Buff ----------
class BuffItem {
  final String name;
  final double price; // USD
  final int num;
  final dynamic id;
  BuffItem(this.name, this.price, this.num, this.id);
}

Future<Map<String, dynamic>> _buffFetch(http.Client client, int page, int pageSize, String? cookie,
    [Map<String, dynamic>? extra]) async {
  final q = <String, String>{'game': 'csgo', 'page_num': '$page', 'page_size': '$pageSize'};
  extra?.forEach((k, v) => q[k] = '$v');
  final url = Uri.https('api.buff.market', '/api/market/goods', q).toString();
  final headers = (cookie != null && cookie.isNotEmpty) ? {'Cookie': cookie} : null;
  final d = jsonDecode(await httpGet(client, url, headers: headers)) as Map<String, dynamic>;
  final code = d['code'];
  if (code != 'OK') {
    if ('$code'.toLowerCase().contains('login')) throw BuffAuthError('$code');
    throw Exception('Buff 回應 $code');
  }
  return d['data'] as Map<String, dynamic>;
}

List<BuffItem> buffItems(Map<String, dynamic> data) {
  final out = <BuffItem>[];
  for (final it in (data['items'] as List? ?? [])) {
    try {
      final price = double.tryParse('${it['sell_min_price'] ?? 0}') ?? 0;
      final n = int.tryParse('${it['sell_num'] ?? 0}') ?? 0;
      final name = it['market_hash_name'];
      if (price > 0 && name is String && name.isNotEmpty) {
        out.add(BuffItem(name, price, n, it['id']));
      }
    } catch (_) {}
  }
  return out;
}

/// Anonymous: only the first 100 (2 pages × 50).
Future<Map<String, BuffItem>> buffAnonymousTop(
    http.Client client, void Function(String) log, CancelToken cancel) async {
  final res = <String, BuffItem>{};
  for (final p in [1, 2]) {
    try {
      final data = await _buffFetch(client, p, buffAnonCap ~/ 2, null);
      for (final it in buffItems(data)) {
        res.putIfAbsent(it.name, () => it);
      }
    } on Cancelled {
      rethrow;
    } catch (e) {
      log('[buff] 匿名第 $p 頁失敗: $e');
      break;
    }
    await cancel.sleep(0.5);
  }
  log('[buff] 匿名熱門 ${res.length} 件');
  return res;
}

/// Login mode (UNTESTED with a real account, same as desktop).
Future<List<BuffItem>> buffLoginScan(http.Client client, String cookie, AppConfig cfg, double fx,
    void Function(String) log, CancelToken cancel) async {
  final items = <BuffItem>[];
  final seen = <String>{};
  final pages = cfg.buffPages < 1 ? 1 : cfg.buffPages;
  for (var p = 1; p <= pages; p++) {
    cancel.check();
    final extra = <String, dynamic>{'sort_by': 'sell_num.desc'};
    final k = fx * costMultiplier(cfg, 'buff');
    if (cfg.minPrice > 0) extra['min_price'] = (cfg.minPrice / k).toStringAsFixed(2);
    if (cfg.maxPrice > 0) extra['max_price'] = (cfg.maxPrice / k).toStringAsFixed(2);
    final data = await _buffFetch(client, p, 50, cookie.trim(), extra);
    final got = buffItems(data);
    for (final it in got) {
      if (seen.add(it.name)) items.add(it);
    }
    final totalPage = int.tryParse('${data['total_page'] ?? pages}') ?? pages;
    log('[buff] 第 $p/${pages < totalPage ? pages : totalPage} 頁，累計 ${items.length} 件');
    if (p >= totalPage || got.isEmpty) break;
    await cancel.sleep(1.0);
  }
  return items;
}

String buffGoodsUrl(dynamic id) => 'https://buff.market/market/goods/$id';
