import 'dart:convert';
import 'dart:io';

import 'package:cs2_skin_arb/core/config.dart';
import 'package:cs2_skin_arb/core/fees.dart';
import 'package:cs2_skin_arb/core/names.dart';
import 'package:cs2_skin_arb/core/scanner.dart';
import 'package:cs2_skin_arb/core/sources.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

void main() {
  group('money parsing', () {
    test('parseTwd', () {
      expect(parseTwd('NT\$ 1,234.56'), 1234.56);
      expect(parseTwd('NT\$ 128'), 128);
      expect(parseTwd('NT\$ 112.84'), 112.84);
      expect(parseTwd(null), isNull);
      expect(parseTwd('abc'), isNull);
    });
    test('parseMoney', () {
      expect(parseMoney('\$3.36'), 3.36);
      expect(parseMoney('US\$ 1,234.50'), 1234.50);
      expect(parseMoney('3,36€'), 3.36);
    });
  });

  group('Steam fee algorithm', () {
    test('buyer 115.00 -> net 100.00 at 5%+10%', () {
      expect(steamNetCents(11500), 10000);
      expect(steamNetCents(11500, 3, 10), 10178);
    });
    test('fees: floored, min 1 cent', () {
      expect(steamFeesCents(10000), (500, 1000));
      expect(steamFeesCents(3), (1, 1));
    });
    test('net is the maximum s with s+fees <= buyer (same invariants as selfcheck)', () {
      for (final buyer in [3, 14, 115, 11500, 123456, 5000000]) {
        for (final (sp, cp) in [(5.0, 10.0), (3.0, 10.0), (0.0, 0.0)]) {
          final s = steamNetCents(buyer, sp, cp);
          final (a, b) = steamFeesCents(s, sp, cp);
          expect(s + a + b <= buyer || s == 0, isTrue, reason: '$buyer $sp $cp');
          final (a2, b2) = steamFeesCents(s + 1, sp, cp);
          expect(s + 1 + a2 + b2 > buyer, isTrue, reason: '$buyer $sp $cp');
        }
      }
    });
  });

  group('cost multiplier', () {
    test('CS.MONEY card default = 1.033 x 1.03 = 1.06399', () {
      final c = AppConfig();
      expect(costMultiplier(c, 'cm'), closeTo(1.033 * 1.03, 1e-9));
      expect(costMultiplier(c, 'cm'), closeTo(1.06399, 5e-6));
    });
    test('Buff card default', () {
      expect(costMultiplier(AppConfig(), 'buff'), closeTo(1.0365 * 1.03, 1e-9));
    });
    test('crypto has no card fee', () {
      final c = AppConfig(cmMethod: 'crypto');
      expect(costMultiplier(c, 'cm'), 1.0);
      c.cmCryptoPct = 2;
      expect(costMultiplier(c, 'cm'), closeTo(1.02, 1e-12));
    });
    test('buyTwd', () {
      expect(buyTwd(10, AppConfig(), 'cm', 32.0), closeTo(10 * 32 * 1.033 * 1.03, 1e-9));
    });
  });

  group('config migration', () {
    test('old default 85 migrates once to 100', () {
      expect(AppConfig.fromJson({'direct_discount': 85.0}).directDiscount, 100.0);
      expect(AppConfig.fromJson({'direct_discount': 95.0}).directDiscount, 95.0);
      expect(AppConfig.fromJson({'direct_discount': 85.0, 'config_version': 2}).directDiscount, 85.0);
      final c = AppConfig.fromJson({'direct_discount': 85.0});
      expect(AppConfig.fromJson(c.toJson()).directDiscount, 100.0);
      expect(AppConfig().directDiscount, 100.0);
    });
  });

  group('finalize', () {
    test('discount, best platform, verdict', () {
      final r = ScanRow('x')
        ..steamNet = 100
        ..cmPrice = 80
        ..buffPrice = 90;
      finalizeRow(r, 100);
      expect(r.cmDisc, 80);
      expect(r.best, 'CS.MONEY');
      expect(r.bestDisc, 80);
      expect(r.verdict, 'good');
      expect(r.savePct, closeTo((100 - 80) / 100 * 100, 1e-9));
      final bad = ScanRow('y')
        ..steamNet = 100
        ..cmPrice = 105;
      finalizeRow(bad, 100);
      expect(bad.verdict, 'bad');
    });
  });

  group('names', () {
    final db = NameDb({
      'Chroma 2 Case': ['幻彩 2 號武器箱', 'img1'],
      'Chroma 3 Case': ['幻彩 3 號武器箱', 'img2'],
      'AK-47 | Redline (Field-Tested)': ['AK-47 | 紅線 (久經沙場)', 'img3'],
      'AK-47 | Redline (Minimal Wear)': ['AK-47 | 紅線 (略有磨損)', 'img4'],
    });
    test('exact (zh and en, case/space insensitive)', () {
      expect(db.resolve('幻彩2號武器箱').hash, 'Chroma 2 Case');
      expect(db.resolve('chroma 2 case').status, 'exact');
    });
    test('unique substring / ambiguous / unknown', () {
      expect(db.resolve('久經沙場').hash, 'AK-47 | Redline (Field-Tested)');
      expect(db.resolve('久經沙場').status, 'substring');
      expect(db.resolve('Chroma').status, 'ambiguous');
      expect(db.resolve('zzz').status, 'unknown');
    });
    test('resolveInputs', () {
      final logs = <String>[];
      final out = db.resolveInputs(['幻彩 2 號武器箱', 'Chroma 2 Case', 'Some New Item', '不存在的中文', 'Chroma'], logs.add);
      expect(out, ['Chroma 2 Case', 'Some New Item']);
      expect(logs.length, greaterThanOrEqualTo(3));
    });
    test('parseNames: comments, blanks, dedupe', () {
      expect(parseNames('# c\n\nA\n  B \nA\n'), ['A', 'B']);
    });
    test('image url sizing', () {
      expect(db.imgBase('Chroma 2 Case'), '${imgPrefix}img1');
      expect(NameDb.sized('${imgPrefix}img1', 96), '${imgPrefix}img1/96fx96f');
    });
    test('bundled asset loads and resolves real names', () {
      final gz = File('assets/names_zh-TW.json.gz').readAsBytesSync();
      final real = NameDb.fromGzip(gz);
      expect(real.items.length, greaterThan(30000));
      expect(real.resolve('Chroma 2 Case').hash, 'Chroma 2 Case');
      final zh = real.zh('Chroma 2 Case');
      expect(zh, isNotNull);
      expect(real.resolve(zh!).hash, 'Chroma 2 Case');
      expect(real.imgBase('Chroma 2 Case'), isNotNull);
    });
  });

  group('parsers with saved sample responses', () {
    test('CS.MONEY page: exact name match, min computed price', () {
      final page = File('test/fixtures/csmoney_chroma2.html').readAsStringSync();
      final r = parseCsmoneyPage(page, 'Chroma 2 Case');
      expect(r, isNotNull);
      expect(r!.$1, 2.69);
      expect(r.$2, 8);
      expect(parseCsmoneyPage(page, 'Nothing Like It'), isNull);
      expect(parseCsmoneyPage('<html></html>', 'Chroma 2 Case'), isNull);
    });
    test('CS.MONEY page: ignores priceCoefficient != 1 listings', () {
      Map<String, dynamic> item(num computed, num? k) => {
            'asset': {'names': {'full': 'Test Case'}},
            'pricing': {'computed': computed, if (k != null) 'priceCoefficient': k},
          };
      final json = jsonEncode({
        'inventory': {
          'items': [item(0.51, 0.84), item(0.65, 1), item(0.70, null)]
        }
      });
      final page = '<script>$json</script>';
      final r = parseCsmoneyPage(page, 'Test Case');
      expect(r, isNotNull);
      expect(r!.$1, 0.65);
      expect(r.$2, 2);
    });
    test('Steam priceoverview -> SteamInfo', () async {
      final body = File('test/fixtures/steam_priceoverview.json').readAsStringSync();
      final client = MockClient((req) async {
        expect(req.url.queryParameters['currency'], '30');
        expect(req.url.queryParameters['appid'], '730');
        expect(req.headers['User-Agent'], steamUa);
        return http.Response(body, 200);
      });
      final info = await steamPriceoverview(client, 'Chroma 2 Case', CancelToken(), 3, (_) {});
      expect(info!.buyer, 1128.56);
      expect(info.volume, 2689);
      expect(info.median, 126.60);
    });
    test('Steam 429 -> backoff wait (>=10 s, cancellable)', () async {
      final logs = <String>[];
      final always = MockClient((req) async => http.Response('', 429));
      final tok = CancelToken();
      final f = steamPriceoverview(always, 'x', tok, 1, logs.add);
      await Future.delayed(const Duration(milliseconds: 300));
      expect(logs.single, contains('429'));
      tok.cancel();
      await expectLater(f, throwsA(isA<Cancelled>()));
    });
    test('Steam net uses fee algorithm', () async {
      final client = MockClient((req) async => http.Response('{"success":true,"lowest_price":"NT\$ 115"}', 200));
      final st = await getSteamPrice(client, 'AK-47 | Redline (Field-Tested)', CancelToken(), 3, (_) {}, 32, 5, 10);
      expect(st!.net, 100.0);
    });
    test('Buff items parse', () {
      final items = buffItems({
        'items': [
          {'market_hash_name': 'A', 'sell_min_price': '1.50', 'sell_num': 7, 'id': 11},
          {'market_hash_name': 'B', 'sell_min_price': '0', 'sell_num': 1, 'id': 12},
          {'sell_min_price': '2', 'sell_num': 1},
        ]
      });
      expect(items.length, 1);
      expect(items.first.price, 1.5);
      expect(items.first.num, 7);
    });
  });

  test('end-to-end scan with mock HTTP', () async {
    final cmPage = File('test/fixtures/csmoney_chroma2.html').readAsStringSync();
    final client = MockClient((req) async {
      final u = req.url.toString();
      if (u.contains('cs.money')) return http.Response(cmPage, 200);
      if (u.contains('priceoverview')) {
        return http.Response(jsonEncode({'success': true, 'lowest_price': 'NT\$ 128', 'volume': '10'}), 200);
      }
      return http.Response('{}', 404);
    });
    final cfg = AppConfig(fxAuto: false, fxRate: 32, useBuff: false, steamInterval: 1);
    final db = NameDb({'Chroma 2 Case': ['幻彩 2 號武器箱', 'img1']});
    final rows = <ScanRow>[];
    final res = await runScan(cfg, ['幻彩 2 號武器箱'],
        db: db, client: client, cancel: CancelToken(), onRow: rows.add);
    expect(res.rows.length, 1);
    final r = res.rows.first;
    expect(r.cmPrice, closeTo(2.69 * 32 * 1.033 * 1.03, 1e-6));
    expect(r.steamNet, steamNetCents(12800) / 100);
    expect(r.best, 'CS.MONEY');
    expect(rows.length, 1);
  }, timeout: const Timeout(Duration(seconds: 30)));
}
