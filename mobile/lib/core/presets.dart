/// Preset categories (cases / capsules / knives / gloves / collections) -> Steam market_hash_name lists.
/// Mirror of cs_presets.py; data from assets/presets.json.gz (tool/gen_presets.py).
import 'dart:convert';
import 'dart:io' show gzip;

const wearNames = ['Factory New', 'Minimal Wear', 'Field-Tested', 'Well-Worn', 'Battle-Scarred'];
const wearZh = ['全新', '略有磨損', '久經沙場', '破損不堪', '戰痕累累'];
const wearAbbr = ['FN', 'MW', 'FT', 'WW', 'BS'];
const stPrefix = 'StatTrak™ ';

/// Warn when a preset adds more than this many items (each Steam lookup takes ~3 s).
const bigWarn = 100;

enum PickerKind { knife, glove, coll }

String pickerTitle(PickerKind k) => switch (k) {
      PickerKind.knife => '刀 – 選刀型＋磨損',
      PickerKind.glove => '手套 – 選手套＋磨損',
      PickerKind.coll => '收藏系列 – 選系列＋磨損',
    };

/// [base, wears, stWears]; wears are codes '0'..'4' (FN..BS) that actually exist for the skin.
class PSkin {
  final String base;
  final String wears;
  final String stWears;
  const PSkin(this.base, this.wears, this.stWears);
  factory PSkin.fromJson(List<dynamic> j) => PSkin(j[0] as String, j[1] as String, j.length > 2 ? j[2] as String : '');
}

class SimplePreset {
  final String key;
  final String label;
  final List<String> names;
  const SimplePreset(this.key, this.label, this.names);
}

class PickerItem {
  final String key;
  final String label;
  const PickerItem(this.key, this.label);
}

String withSt(String base) => base.startsWith('★ ') ? '★ $stPrefix${base.substring(2)}' : '$stPrefix$base';

List<String> skinNames(PSkin s, Iterable<String> wearCodes, {bool stattrak = false}) {
  final codes = wearCodes.toSet().toList()..sort();
  final out = <String>[];
  for (final c in codes) {
    if (s.wears.contains(c)) out.add('${s.base} (${wearNames[int.parse(c)]})');
  }
  if (stattrak) {
    for (final c in codes) {
      if (s.stWears.contains(c)) out.add('${withSt(s.base)} (${wearNames[int.parse(c)]})');
    }
  }
  return out;
}

List<String> skinsNames(Iterable<PSkin> skins, Iterable<String> wearCodes, {bool stattrak = false}) =>
    [for (final s in skins) ...skinNames(s, wearCodes, stattrak: stattrak)];

/// Append [names] to list text, skipping names already present (comment lines don't count).
/// Returns (new text, number added).
(String, int) appendToText(String text, Iterable<String> names) {
  final have = <String>{
    for (final l in const LineSplitter().convert(text))
      if (l.trim().isNotEmpty && !l.trim().startsWith('#')) l.trim()
  };
  final add = <String>[];
  for (final n in names) {
    final k = n.trim();
    if (k.isNotEmpty && have.add(k)) add.add(k);
  }
  if (add.isEmpty) return (text, 0);
  final body = text.replaceAll(RegExp(r'\n+$'), '');
  return ('${body.isEmpty ? '' : '$body\n'}${add.join('\n')}\n', add.length);
}

int countNew(String text, Iterable<String> names) => appendToText(text, names).$2;

class Presets {
  final List<String> cases, stickerCapsules, autographCapsules, souvenirPackages;
  final List<List<String>> knifeVanilla; // [type, plain, statTrak]
  final Map<String, ({String zh, List<PSkin> skins})> knives, gloves;
  final List<({String n, String zh, List<PSkin> skins})> colls;

  Presets({
    this.cases = const [],
    this.stickerCapsules = const [],
    this.autographCapsules = const [],
    this.souvenirPackages = const [],
    this.knifeVanilla = const [],
    this.knives = const {},
    this.gloves = const {},
    this.colls = const [],
  });

  factory Presets.fromGzip(List<int> gz) =>
      Presets.fromJson(jsonDecode(utf8.decode(gzip.decode(gz))) as Map<String, dynamic>);

  factory Presets.fromJson(Map<String, dynamic> j) {
    List<String> strs(String k) => [for (final x in (j[k] as List? ?? const [])) x as String];
    List<PSkin> skins(dynamic l) => [for (final x in (l as List)) PSkin.fromJson(x as List)];
    Map<String, ({String zh, List<PSkin> skins})> group(String k) => {
          for (final e in ((j[k] as Map?) ?? const {}).entries)
            e.key as String: (
              zh: ((e.value as Map)['zh'] as String?) ?? e.key as String,
              skins: skins((e.value as Map)['skins'])
            )
        };
    return Presets(
      cases: strs('cases'),
      stickerCapsules: strs('sticker_capsules'),
      autographCapsules: strs('autograph_capsules'),
      souvenirPackages: strs('souvenir_packages'),
      knifeVanilla: [
        for (final x in (j['knife_vanilla'] as List? ?? const [])) [for (final y in (x as List)) y as String]
      ],
      knives: group('knives'),
      gloves: group('gloves'),
      colls: [
        for (final d in (j['colls'] as List? ?? const []))
          (
            n: (d as Map)['n'] as String,
            zh: (d['zh'] as String?) ?? d['n'] as String,
            skins: skins(d['skins'])
          )
      ],
    );
  }

  bool get isEmpty => colls.isEmpty && cases.isEmpty;

  List<String> knifeVanillaNames({bool stattrak = false, Set<String>? types}) => [
        for (final v in knifeVanilla)
          if (types == null || types.contains(v[0])) ...[v[1], if (stattrak && v[2].isNotEmpty) v[2]]
      ];

  List<SimplePreset> simplePresets() {
    final all = [
      SimplePreset('cases', '全部武器箱', cases),
      SimplePreset('sticker_capsules', '印花膠囊', stickerCapsules),
      SimplePreset('autograph_capsules', '簽名膠囊', autographCapsules),
      SimplePreset('souvenir_packages', '紀念包', souvenirPackages),
      SimplePreset('knife_vanilla', '刀 – 原版（★ Vanilla）', knifeVanillaNames()),
    ];
    return all.where((p) => p.names.isNotEmpty).toList();
  }

  List<PickerItem> pickerItems(PickerKind kind) {
    String lab(String zh, String en) => zh.isNotEmpty && zh != en ? '$zh ／ $en' : en;
    if (kind == PickerKind.coll) return [for (final d in colls) PickerItem(d.n, lab(d.zh, d.n))];
    final src = kind == PickerKind.knife ? knives : gloves;
    return [for (final e in src.entries) PickerItem(e.key, lab(e.value.zh, e.key))];
  }

  List<String> pickerNames(PickerKind kind, Iterable<String> keys, Iterable<String> wearCodes,
      {bool stattrak = false, bool vanilla = false}) {
    final codes = wearCodes.where((c) => '01234'.contains(c) && c.length == 1).toList();
    final ks = keys.toList();
    final out = <String>[];
    if (kind == PickerKind.coll) {
      for (final k in ks) {
        for (final d in colls) {
          if (d.n == k) out.addAll(skinsNames(d.skins, codes, stattrak: stattrak));
        }
      }
    } else {
      final src = kind == PickerKind.knife ? knives : gloves;
      for (final k in ks) {
        final g = src[k];
        if (g != null) out.addAll(skinsNames(g.skins, codes, stattrak: stattrak));
      }
      if (kind == PickerKind.knife && vanilla) out.addAll(knifeVanillaNames(stattrak: stattrak, types: ks.toSet()));
    }
    final seen = <String>{};
    return [
      for (final n in out)
        if (seen.add(n)) n
    ];
  }
}
