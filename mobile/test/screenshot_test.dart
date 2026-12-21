// Renders the real app widgets to PNG with a Windows CJK font (no emulator needed).
// Only runs when SHOTS=<output dir> is set:  SHOTS=../docs flutter test test/screenshot_test.dart
import 'dart:io';
import 'dart:typed_data';
import 'dart:ui' as ui;

import 'package:cs2_skin_arb/app/state.dart';
import 'package:cs2_skin_arb/core/scanner.dart';
import 'package:cs2_skin_arb/main.dart';
import 'package:flutter/rendering.dart';
import 'package:flutter/services.dart';
import 'package:flutter/widgets.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';

ScanRow row(String name, String zh, double cm, double? buff, double buyer, int vol) {
  final r = ScanRow(name, zh: zh, img: null)
    ..cmPrice = cm
    ..buffPrice = buff
    ..cmUsd = cm / 32 / 1.064
    ..cmNum = 60
    ..buffNum = 12
    ..buffUsd = buff == null ? null : buff / 32 / 1.0676
    ..steamBuyer = buyer
    ..steamNet = (buyer / 1.15).floorToDouble()
    ..steamVolume = vol
    ..steamSrc = 'priceoverview';
  finalizeRow(r, 100);
  return r;
}

void main() {
  final out = Platform.environment['SHOTS'];
  testWidgets('screenshots', (tester) async {
    SharedPreferences.setMockInitialValues({});
    final font = File('C:/Windows/Fonts/NotoSansTC-VF.ttf').readAsBytesSync();
    final loader = FontLoader('Noto')..addFont(Future.value(ByteData.sublistView(font)));
    await loader.load();
    final icons = FontLoader('MaterialIcons')
      ..addFont(Future.value(ByteData.sublistView(File('D:/devtools/flutter/bin/cache/artifacts/material_fonts/MaterialIcons-Regular.otf').readAsBytesSync())));
    await icons.load();
    await tester.binding.setSurfaceSize(const Size(1080 / 2.625, 2200 / 2.625));
    tester.view.devicePixelRatio = 2.625;

    final s = AppState();
    s.loaded = true;
    s.fx = 32.0;
    s.fxSource = 'manual (sample)';
    s.watchlist = sampleList;
    s.rows = [
      row('AWP | Neo-Noir (Field-Tested)', 'AWP | 霓虹騎士 (久經沙場)', 560, 590, 1000, 312),
      row('Prisma 2 Case', '稜彩2號武器箱', 29, null, 41, 9120),
      row('Chroma 2 Case', '幻彩 2 號武器箱', 92, null, 128, 2689),
      row('AK-47 | Redline (Field-Tested)', 'AK-47 | 紅線 (久經沙場)', 743, 760, 895, 150),
      row('M4A4 | Asiimov (Field-Tested)', 'M4A4 | 閃耀 (久經沙場)', 600, null, 640, 88),
    ]..sort((a, b) => a.bestDisc!.compareTo(b.bestDisc!));

    final key = GlobalKey();
    await tester.pumpWidget(RepaintBoundary(
      key: key,
      child: CsArbApp(state: s, fontFamily: 'Noto'),
    ));
    await tester.pump(const Duration(milliseconds: 300));

    Future<void> shot(String name) async {
      await tester.pump(const Duration(milliseconds: 400));
      await tester.runAsync(() async {
        final b = key.currentContext!.findRenderObject() as RenderRepaintBoundary;
        final img = await b.toImage(pixelRatio: 1.0);
        final bytes = (await img.toByteData(format: ui.ImageByteFormat.png))!;
        File('$out/$name').writeAsBytesSync(bytes.buffer.asUint8List());
      });
    }

    // the Noto family is applied through the theme's fontFamily fallback
    await shot('mobile_results.png');

    await tester.tap(find.text('CS2 飾品比價').first, warnIfMissed: false);
    await tester.tap(find.text('AWP | 霓虹騎士 (久經沙場)'));
    await tester.pump(const Duration(milliseconds: 600));
    await shot('mobile_detail.png');
    await tester.tapAt(const Offset(10, 60));
    await tester.pump(const Duration(milliseconds: 600));

    await tester.tap(find.text('設定'));
    await tester.pump(const Duration(milliseconds: 400));
    await shot('mobile_settings.png');

    await tester.tap(find.text('清單'));
    await tester.pump(const Duration(milliseconds: 400));
    await shot('mobile_list.png');
  }, skip: out == null);
}
