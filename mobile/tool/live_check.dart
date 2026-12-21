// Live integration check of the Dart core (no Flutter needed): dart run tool/live_check.dart
// Compare with: python cs_arb.py --no-names --no-report --fx 32 --name ... (desktop).
import 'dart:io';

import 'package:cs2_skin_arb/core/config.dart';
import 'package:cs2_skin_arb/core/names.dart';
import 'package:cs2_skin_arb/core/scanner.dart';
import 'package:cs2_skin_arb/core/sources.dart';
import 'dart:async';
import 'package:http/http.dart' as http;

/// Desktop-only stand-in for the Android Cronet client: cs.money (Cloudflare) rejects Dart's TLS
/// fingerprint, so with --curl the requests go through curl.exe (Windows schannel) instead.
class CurlClient extends http.BaseClient {
  @override
  Future<http.StreamedResponse> send(http.BaseRequest request) async {
    final args = ['-sL', '--compressed', '-m', '30', '-w', '\n%{http_code}'];
    request.headers.forEach((k, v) => args.addAll(['-H', '$k: $v']));
    args.add(request.url.toString());
    final r = await Process.run('curl.exe', args, stdoutEncoding: null);
    final out = r.stdout as List<int>;
    var i = out.length - 1;
    while (i >= 0 && out[i] != 10) { i--; }
    final code = int.tryParse(String.fromCharCodes(out.sublist(i + 1)).trim()) ?? 0;
    final body = out.sublist(0, i < 0 ? 0 : i);
    return http.StreamedResponse(Stream.value(body), code);
  }
}

Future<void> main(List<String> args) async {
  final nums = args.where((a) => !a.startsWith('--')).toList();
  final fx = nums.isNotEmpty ? double.parse(nums.first) : 32.0;
  final db = NameDb.fromGzip(File('assets/names_zh-TW.json.gz').readAsBytesSync());
  final cfg = AppConfig(fxAuto: false, fxRate: fx);
  final client = args.contains('--curl') ? CurlClient() : http.Client();
  final res = await runScan(
    cfg,
    ['Chroma 2 Case', 'Prisma 2 Case', 'AK-47 | Redline (Field-Tested)'],
    db: db,
    client: client,
    cancel: CancelToken(),
    log: stdout.writeln,
  );
  client.close();
  stdout.writeln('\nfx=${res.fx} (${res.fxSource})');
  stdout.writeln('name | CS.M | Buff | Steam buyer | net | disc | best');
  for (final r in res.rows) {
    String t(double? v) => v == null ? '' : v.round().toString();
    stdout.writeln('${r.display} | ${t(r.cmPrice)} | ${t(r.buffPrice)} | ${t(r.steamBuyer)} | ${t(r.steamNet)} | '
        '${r.bestDisc?.toStringAsFixed(2)} | ${r.best}');
  }
  // also verify the FX auto-fetch path
  final c2 = http.Client();
  final f = await fetchFxRate(c2, stdout.writeln);
  stdout.writeln('auto FX: ${f?.rate} (${f?.source})');
  c2.close();
}
