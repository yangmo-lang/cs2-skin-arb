import 'dart:io';

import 'package:cs2_skin_arb/app/list_page.dart';
import 'package:cs2_skin_arb/core/presets.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

final mini = Presets.fromJson({
  'cases': ['Chroma Case', 'Dreams & Nightmares Case'],
  'knife_vanilla': [
    ['Karambit', '★ Karambit', '★ StatTrak™ Karambit'],
    ['Bayonet', '★ Bayonet', '★ StatTrak™ Bayonet'],
  ],
  'knives': {
    'Karambit': {
      'zh': '爪子刀',
      'skins': [
        ['★ Karambit | Fade', '01', '01'],
        ['★ Karambit | Night Stripe', '1234', ''],
      ]
    }
  },
  'gloves': {
    'Driver Gloves': {
      'zh': '駕駛手套',
      'skins': [
        ['★ Driver Gloves | Lunar Weave', '01234', '']
      ]
    }
  },
  'colls': [
    {
      'n': 'The Test Collection',
      'zh': '測試',
      'skins': [
        ['AK-47 | Redline', '234', '234'],
        ['P250 | Sand Dune', '01234', '01234'],
        ['MAC-10 | Lapis', '0', ''],
      ]
    }
  ],
});

void main() {
  group('name generation (same expectations as tests/test_presets.py)', () {
    test('StatTrak prefix', () {
      expect(withSt('AK-47 | Redline'), 'StatTrak™ AK-47 | Redline');
      expect(withSt('★ Karambit | Fade'), '★ StatTrak™ Karambit | Fade');
    });
    test('only existing wears', () {
      const s = PSkin('AK-47 | Redline', '234', '234');
      expect(skinNames(s, ['0', '1', '2']), ['AK-47 | Redline (Field-Tested)']);
      expect(skinNames(s, ['4'], stattrak: true),
          ['AK-47 | Redline (Battle-Scarred)', 'StatTrak™ AK-47 | Redline (Battle-Scarred)']);
      expect(skinNames(const PSkin('MAC-10 | Lapis', '0', ''), ['0', '1', '2', '3', '4'], stattrak: true),
          ['MAC-10 | Lapis (Factory New)']);
    });
    test('knife picker', () {
      expect(mini.pickerNames(PickerKind.knife, ['Karambit'], ['0'], stattrak: true, vanilla: true), [
        '★ Karambit | Fade (Factory New)',
        '★ StatTrak™ Karambit | Fade (Factory New)',
        '★ Karambit',
        '★ StatTrak™ Karambit',
      ]);
      expect(mini.pickerNames(PickerKind.knife, ['Karambit'], ['1']),
          ['★ Karambit | Fade (Minimal Wear)', '★ Karambit | Night Stripe (Minimal Wear)']);
    });
    test('collection / glove picker', () {
      expect(mini.pickerNames(PickerKind.coll, ['The Test Collection'], ['0', '2']), [
        'AK-47 | Redline (Field-Tested)',
        'P250 | Sand Dune (Factory New)',
        'P250 | Sand Dune (Field-Tested)',
        'MAC-10 | Lapis (Factory New)',
      ]);
      expect(mini.pickerNames(PickerKind.glove, ['Driver Gloves'], ['3'], stattrak: true),
          ['★ Driver Gloves | Lunar Weave (Well-Worn)']);
      expect(mini.pickerNames(PickerKind.coll, ['nope'], ['0']), isEmpty);
    });
    test('simple presets skip empty ones', () {
      final m = {for (final p in mini.simplePresets()) p.key: p.names};
      expect(m['cases'], ['Chroma Case', 'Dreams & Nightmares Case']);
      expect(m['knife_vanilla'], ['★ Karambit', '★ Bayonet']);
      expect(m.containsKey('souvenir_packages'), isFalse);
    });
  });

  group('dedupe', () {
    test('appendToText', () {
      final (t, n) = appendToText('# c\nChroma Case\n', ['Chroma Case', 'Gamma Case', 'Gamma Case', ' X ']);
      expect(t, '# c\nChroma Case\nGamma Case\nX\n');
      expect(n, 2);
      expect(appendToText('A\nB', ['B']), ('A\nB', 0));
      expect(appendToText('', ['A']), ('A\n', 1));
    });
    test('comment lines do not count as present', () {
      expect(countNew('# Gamma Case\nA', ['Gamma Case', 'A']), 1);
    });
  });

  group('bundled asset', () {
    late Presets p;
    setUpAll(() => p = Presets.fromGzip(File('assets/presets.json.gz').readAsBytesSync()));

    test('known names', () {
      expect(p.cases, contains('Dreams & Nightmares Case'));
      expect(p.cases.length, greaterThanOrEqualTo(40));
      expect(p.knifeVanilla.length, 20);
      final k = p.pickerNames(PickerKind.knife, ['Karambit'], ['0'], stattrak: true);
      expect(k, contains('★ Karambit | Fade (Factory New)'));
      expect(k, contains('★ StatTrak™ Karambit | Fade (Factory New)'));
      final all = p.pickerNames(PickerKind.coll, [for (final d in p.colls) d.n], ['0', '1', '2', '3', '4'], stattrak: true);
      expect(all, contains('AK-47 | Redline (Field-Tested)'));
      expect(all, contains('StatTrak™ AK-47 | Redline (Field-Tested)'));
      expect(all, isNot(contains('AK-47 | Redline (Factory New)')));
    });
    test('all picks unique', () {
      for (final kind in PickerKind.values) {
        final keys = [for (final i in p.pickerItems(kind)) i.key];
        final n = p.pickerNames(kind, keys, ['0', '1', '2', '3', '4'], stattrak: true, vanilla: true);
        expect(n.length, n.toSet().length);
      }
    });
  });

  testWidgets('PresetPicker counts new items and returns names', (t) async {
    (String, List<String>)? res;
    await t.pumpWidget(MaterialApp(
      home: Scaffold(
        body: Builder(
          builder: (ctx) => TextButton(
            onPressed: () async => res = await showModalBottomSheet<(String, List<String>)>(
              context: ctx,
              isScrollControlled: true,
              builder: (_) => PresetPicker(
                  presets: mini, kind: PickerKind.coll, watchlist: () => 'P250 | Sand Dune (Field-Tested)\n'),
            ),
            child: const Text('open'),
          ),
        ),
      ),
    ));
    await t.tap(find.text('open'));
    await t.pumpAndSettle();
    expect(find.textContaining('共 0 件'), findsOneWidget);
    await t.tap(find.textContaining('測試'));
    await t.pumpAndSettle();
    // default wear = FT: Redline FT + Sand Dune FT, of which Sand Dune FT is already in the list
    expect(find.textContaining('共 2 件，其中 1 件不在清單中'), findsOneWidget);
    await t.tap(find.text('加入清單'));
    await t.pumpAndSettle();
    expect(res!.$2, ['AK-47 | Redline (Field-Tested)', 'P250 | Sand Dune (Field-Tested)']);
  });
}
