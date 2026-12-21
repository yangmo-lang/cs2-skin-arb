/// Scan orchestration + result math (port of finalize / run_scan in cs_arb_core.py).
import 'package:http/http.dart' as http;

import 'config.dart';
import 'fees.dart';
import 'names.dart';
import 'sources.dart';

class ScanRow {
  final String name;
  final String? zh;
  final String? img; // full base image URL (no size suffix)
  double? buffPrice, buffUsd, cmUsd, cmPrice;
  int? buffNum, cmNum;
  dynamic buffId;
  double? steamBuyer, steamNet;
  int? steamVolume;
  String steamSrc = '';
  // computed by finalize
  double? buffDisc, cmDisc, bestDisc, savePct, bestPrice;
  String? best; // 'Buff' | 'CS.MONEY'
  String verdict = ''; // good | bad | ''

  ScanRow(this.name, {this.zh, this.img});

  String get display => (zh != null && zh!.isNotEmpty) ? zh! : name;
}

/// Compute per-platform discount (buy ÷ Steam net × 100), best platform, saving vs the baseline (direct top-up = 100).
void finalizeRow(ScanRow r, double direct) {
  final net = r.steamNet;
  double? disc(double? p) => (p != null && net != null && net > 0) ? p / net * 100 : null;
  r.buffDisc = disc(r.buffPrice);
  r.cmDisc = disc(r.cmPrice);
  final cands = <(double, String)>[
    if (r.buffDisc != null) (r.buffDisc!, 'Buff'),
    if (r.cmDisc != null) (r.cmDisc!, 'CS.MONEY'),
  ];
  if (cands.isNotEmpty) {
    // Python min() over (disc, name) tuples: lower disc wins, ties -> alphabetical ('Buff' < 'CS.MONEY')
    cands.sort((a, b) {
      final c = a.$1.compareTo(b.$1);
      return c != 0 ? c : a.$2.compareTo(b.$2);
    });
    r.bestDisc = cands.first.$1;
    r.best = cands.first.$2;
    r.bestPrice = r.best == 'Buff' ? r.buffPrice : r.cmPrice;
    r.savePct = direct != 0 ? (direct - r.bestDisc!) / direct * 100 : null;
    r.verdict = r.bestDisc! < direct ? 'good' : 'bad';
  } else {
    r.bestDisc = r.savePct = r.bestPrice = null;
    r.best = null;
    r.verdict = '';
  }
}

void sortRows(List<ScanRow> rows) {
  rows.sort((a, b) {
    final an = a.bestDisc == null ? 1 : 0, bn = b.bestDisc == null ? 1 : 0;
    if (an != bn) return an - bn;
    final c = (a.bestDisc ?? 0).compareTo(b.bestDisc ?? 0);
    return c != 0 ? c : a.name.compareTo(b.name);
  });
}

String feeAssumptions(AppConfig c) {
  String g(double v) => v == v.roundToDouble() ? v.toInt().toString() : v.toString();
  final parts = <String>[];
  for (final plat in ['cm', 'buff']) {
    final label = platformLabel[plat]!;
    final isCm = plat == 'cm';
    if ((isCm ? c.cmMethod : c.buffMethod) == 'crypto') {
      parts.add('$label：加密貨幣 ${g(isCm ? c.cmCryptoPct : c.buffCryptoPct)}%'
          '（倍率 ${costMultiplier(c, plat).toStringAsFixed(4)}）');
    } else {
      parts.add('$label：刷卡 ${g(isCm ? c.cmCardPct : c.buffCardPct)}% + '
          'US\$${g(isCm ? c.cmCardFixed : c.buffCardFixed)}／次（每次儲值 US\$${g(c.depositUsd)}），'
          '加銀行刷卡費 ${g(c.cardFee)}%（倍率 ${costMultiplier(c, plat).toStringAsFixed(4)}）');
    }
  }
  parts.add('Steam 賣出：Steam ${g(c.steamFeePct)}% + CS2 ${g(c.cs2FeePct)}%');
  return parts.join('；');
}

class ScanResult {
  final List<ScanRow> rows;
  final double fx;
  final String fxSource;
  ScanResult(this.rows, this.fx, this.fxSource);
}

/// Run one scan. [names] are raw user inputs (Chinese or English). Throws [Cancelled].
Future<ScanResult> runScan(
  AppConfig cfg,
  List<String> names, {
  required NameDb db,
  required http.Client client,
  required CancelToken cancel,
  void Function(String)? log,
  void Function(int done, int total, String text)? progress,
  void Function(ScanRow row)? onRow,
  FxResult? fxOverride,
}) async {
  void lg(String s) => log?.call(s);
  void prog(int a, int b, String t) => progress?.call(a, b, t);

  final fxr = fxOverride ?? await resolveFx(client, cfg, lg);
  final fx = fxr.rate;
  lg('[匯率] 1 USD = ${fx.toStringAsFixed(4)} TWD（${fxr.source}）');
  lg('[費用] ${feeAssumptions(cfg)}');
  final direct = cfg.directDiscount;
  final lo = cfg.minPrice, hi = cfg.maxPrice;
  final minL = cfg.minListings;
  final interval = cfg.steamInterval < 1.0 ? 1.0 : cfg.steamInterval;
  var useBuff = cfg.useBuff;
  final useCm = cfg.useCsmoney;
  final cookie = cfg.cookie.trim();
  final loginMode = cfg.mode == 'buff' && cookie.isNotEmpty;

  var buffMap = <String, BuffItem>{};
  List<String> list;
  if (loginMode) {
    lg('[模式] Buff 登入模式');
    final scanned = await buffLoginScan(client, cookie, cfg, fx, lg, cancel);
    scanned.sort((a, b) => b.num.compareTo(a.num));
    final cut = scanned.take(cfg.maxItems < 1 ? 1 : cfg.maxItems).toList();
    buffMap = {for (final it in cut) it.name: it};
    list = [for (final it in cut) it.name];
    useBuff = true;
  } else {
    lg('[模式] 清單模式');
    list = db.resolveInputs(names, lg);
    if (useBuff && list.isNotEmpty) {
      buffMap = await buffAnonymousTop(client, lg, cancel);
    }
  }
  if (list.isEmpty) {
    lg('沒有要查詢的飾品');
    return ScanResult([], fx, fxr.source);
  }

  final total = list.length;
  final rows = <ScanRow>[];
  var steamFails = 0;
  var steamDead = false;
  for (var i = 1; i <= total; i++) {
    cancel.check();
    final name = list[i - 1];
    prog(i - 1, total, db.display(name));
    final r = ScanRow(name, zh: db.zh(name), img: db.imgBase(name));

    final b = useBuff ? buffMap[name] : null;
    if (b != null) {
      r.buffUsd = b.price;
      r.buffNum = b.num;
      r.buffId = b.id;
      r.buffPrice = buyTwd(b.price, cfg, 'buff', fx);
    }

    if (useCm) {
      try {
        final res = await queryCsmoney(client, name);
        if (res != null) {
          r.cmUsd = res.$1;
          r.cmNum = res.$2;
          r.cmPrice = buyTwd(res.$1, cfg, 'cm', fx);
        }
      } on Cancelled {
        rethrow;
      } on RateLimited {
        lg('  [cs.money] 429 限流');
      } catch (e) {
        lg(e is HttpStatusError && e.code == 403
            ? '  [cs.money] $name 被 Cloudflare 擋下（HTTP 403）'
            : '  [cs.money] $name 失敗: $e');
      }
      await cancel.sleep(1.5);
    }

    // price range / min listings apply to the buy price
    if (r.buffPrice != null && !(r.buffPrice! >= lo && r.buffPrice! <= hi && (r.buffNum ?? 0) >= minL)) {
      r.buffPrice = r.buffUsd = null;
    }
    if (r.cmPrice != null && !(r.cmPrice! >= lo && r.cmPrice! <= hi && (r.cmNum ?? 0) >= minL)) {
      r.cmPrice = r.cmUsd = null;
    }
    if (r.buffPrice == null && r.cmPrice == null) {
      lg('[$i/$total] ${db.display(name)}: 無符合條件的買入價，略過 Steam 查詢');
      continue;
    }

    if (steamDead) {
      r.steamSrc = '取得失敗';
    } else {
      final st = await getSteamPrice(client, name, cancel, interval, lg, fx, cfg.steamFeePct, cfg.cs2FeePct);
      if (st != null) {
        steamFails = 0;
        r.steamBuyer = st.buyer;
        r.steamNet = st.net;
        r.steamVolume = st.volume;
        r.steamSrc = st.src;
      } else {
        steamFails++;
        r.steamSrc = '取得失敗';
        if (steamFails >= 5) {
          steamDead = true;
          lg('[steam] 連續 5 件失敗（可能被限流），後續不再查 Steam；稍後再試');
        }
      }
      await cancel.sleep(interval);
    }

    finalizeRow(r, direct);
    rows.add(r);
    onRow?.call(r);
    String t(double? v) => v == null ? '' : v.round().toString();
    lg('[$i/$total] ${db.display(name)}: Buff=${t(r.buffPrice)} CS.M=${t(r.cmPrice)} '
        'Steam買家=${t(r.steamBuyer)} 實拿=${t(r.steamNet)} 折數=${r.bestDisc?.toStringAsFixed(2) ?? ''} ${r.best ?? ''}');
  }
  prog(total, total, '完成');
  sortRows(rows);
  return ScanResult(rows, fx, fxr.source);
}
