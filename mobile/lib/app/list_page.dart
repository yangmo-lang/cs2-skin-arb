import 'package:flutter/material.dart';

import '../core/names.dart';
import '../core/presets.dart';
import 'state.dart';
import 'theme.dart';

class ListPage extends StatefulWidget {
  final AppState state;
  const ListPage({super.key, required this.state});

  @override
  State<ListPage> createState() => _ListPageState();
}

class _ListPageState extends State<ListPage> {
  late final TextEditingController c;
  AppState get s => widget.state;

  @override
  void initState() {
    super.initState();
    c = TextEditingController(text: s.watchlist);
    s.addListener(_sync);
  }

  void _sync() {
    // watchlist can be replaced from outside (e.g. after init() loads prefs)
    if (c.text != s.watchlist && !_focus.hasFocus) c.text = s.watchlist;
  }

  final _focus = FocusNode();

  @override
  void dispose() {
    s.removeListener(_sync);
    _focus.dispose();
    c.dispose();
    super.dispose();
  }

  Future<void> _loadSample() async {
    if (c.text.trim().isNotEmpty) {
      final ok = await showDialog<bool>(
        context: context,
        builder: (ctx) => AlertDialog(
          title: const Text('載入範例'),
          content: const Text('會取代目前的清單內容，確定嗎？'),
          actions: [
            TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('取消')),
            FilledButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('取代')),
          ],
        ),
      );
      if (ok != true) return;
    }
    c.text = sampleList;
    await s.setWatchlist(sampleList);
  }

  /// 確認（顯示新增件數，>100 件警告）後把 names 加到清單。
  Future<void> _confirmAdd(String label, List<String> names) async {
    final msg = ScaffoldMessenger.of(context);
    if (names.isEmpty) {
      msg.showSnackBar(const SnackBar(content: Text('這個條件沒有任何項目')));
      return;
    }
    final fresh = countNew(s.watchlist, names);
    if (fresh == 0) {
      msg.showSnackBar(SnackBar(content: Text('「$label」共 ${names.length} 件，全部都已在清單中')));
      return;
    }
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('匯入分類'),
        content: Text('「$label」共 ${names.length} 件，其中 $fresh 件不在清單中。\n\n要把這 $fresh 件加到清單末端嗎？'
            '${fresh > bigWarn ? '\n\n⚠ 超過 $bigWarn 件：每件 Steam 查詢約 3 秒，整份清單比價約需 ${fresh * 3 ~/ 60 + 1} 分鐘以上。' : ''}'),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('取消')),
          FilledButton(onPressed: () => Navigator.pop(ctx, true), child: Text('加入 $fresh 件')),
        ],
      ),
    );
    if (ok != true || !mounted) return;
    final added = await s.addToWatchlist(names);
    c.text = s.watchlist;
    setState(() {});
    msg
      ..hideCurrentSnackBar()
      ..showSnackBar(SnackBar(content: Text('已匯入「$label」：新增 $added 件')));
  }

  Future<void> _pick(PickerKind kind) async {
    final names = await showModalBottomSheet<(String, List<String>)>(
      context: context,
      isScrollControlled: true,
      showDragHandle: true,
      constraints: BoxConstraints(maxHeight: MediaQuery.of(context).size.height * 0.92),
      builder: (_) => PresetPicker(presets: s.presets, kind: kind, watchlist: () => s.watchlist),
    );
    if (names != null) await _confirmAdd(names.$1, names.$2);
  }

  @override
  Widget build(BuildContext context) {
    final count = parseNames(c.text).length;
    return Scaffold(
      appBar: AppBar(
        title: const Text('監控清單', style: TextStyle(fontWeight: FontWeight.w700)),
        actions: [
          PopupMenuButton<String>(
            tooltip: '匯入分類',
            icon: const Icon(Icons.library_add_outlined),
            onSelected: (v) {
              if (v.startsWith('pick:')) {
                _pick(PickerKind.values.byName(v.substring(5)));
              } else if (v == 'sample') {
                _loadSample();
              } else {
                final p = s.presets.simplePresets().firstWhere((e) => e.key == v);
                _confirmAdd(p.label, p.names);
              }
            },
            itemBuilder: (_) => [
              if (s.presets.isEmpty) const PopupMenuItem(enabled: false, child: Text('（分類資料未載入）')),
              for (final p in s.presets.simplePresets())
                PopupMenuItem(value: p.key, child: Text('${p.label}（${p.names.length} 件）')),
              if (!s.presets.isEmpty) const PopupMenuDivider(),
              if (!s.presets.isEmpty)
                for (final k in PickerKind.values)
                  PopupMenuItem(value: 'pick:${k.name}', child: Text('${pickerTitle(k)}…')),
              const PopupMenuDivider(),
              const PopupMenuItem(value: 'sample', child: Text('載入範例（取代清單）')),
            ],
          ),
          IconButton(
            tooltip: '清空',
            onPressed: () {
              c.clear();
              s.setWatchlist('');
              setState(() {});
            },
            icon: const Icon(Icons.delete_sweep_outlined),
          ),
        ],
      ),
      body: Padding(
        padding: const EdgeInsets.fromLTRB(16, 4, 16, 16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              '一行一個，中文或英文都可以（先完全符合，再比對唯一的部分字串）。以 # 開頭為註解。',
              style: const TextStyle(color: AppColors.muted, fontSize: 12),
            ),
            const SizedBox(height: 8),
            Expanded(
              child: TextField(
                controller: c,
                focusNode: _focus,
                maxLines: null,
                expands: true,
                textAlignVertical: TextAlignVertical.top,
                keyboardType: TextInputType.multiline,
                style: const TextStyle(fontSize: 13, height: 1.4),
                decoration: const InputDecoration(
                  hintText: 'Chroma 2 Case\nAK-47 | Redline (Field-Tested)\n蝴蝶刀 | 都市迷彩 (戰痕累累)',
                  alignLabelWithHint: true,
                ),
                onChanged: (v) {
                  s.setWatchlist(v);
                  setState(() {});
                },
              ),
            ),
            const SizedBox(height: 8),
            Text('共 $count 件', style: const TextStyle(color: AppColors.muted, fontSize: 12)),
          ],
        ),
      ),
    );
  }
}

/// 選刀型 / 手套 / 收藏系列 + 磨損 + StatTrak 的底部面板。確定後回傳 (標籤, 名稱清單)。
class PresetPicker extends StatefulWidget {
  final Presets presets;
  final PickerKind kind;
  final String Function() watchlist;
  const PresetPicker({super.key, required this.presets, required this.kind, required this.watchlist});

  @override
  State<PresetPicker> createState() => _PresetPickerState();
}

class _PresetPickerState extends State<PresetPicker> {
  final sel = <String>{};
  final wears = <int>{2};
  bool st = false;
  bool vanilla = false;

  List<String> get names => widget.presets.pickerNames(widget.kind, sel, wears.map((i) => '$i'),
      stattrak: st, vanilla: vanilla);

  @override
  Widget build(BuildContext context) {
    final items = widget.presets.pickerItems(widget.kind);
    final n = names;
    final fresh = countNew(widget.watchlist(), n);
    return SafeArea(
      child: Padding(
        padding: const EdgeInsets.fromLTRB(16, 0, 16, 12),
        child: Column(
          children: [
            Text(pickerTitle(widget.kind), style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w700)),
            const SizedBox(height: 8),
            Expanded(
              child: ListView(
                children: [
                  for (final it in items)
                    CheckboxListTile(
                      dense: true,
                      value: sel.contains(it.key),
                      title: Text(it.label, style: const TextStyle(fontSize: 13)),
                      onChanged: (v) => setState(() => v == true ? sel.add(it.key) : sel.remove(it.key)),
                    ),
                ],
              ),
            ),
            Wrap(
              spacing: 6,
              children: [
                for (var i = 0; i < 5; i++)
                  FilterChip(
                    label: Text('${wearZh[i]} ${wearAbbr[i]}', style: const TextStyle(fontSize: 12)),
                    selected: wears.contains(i),
                    onSelected: (v) => setState(() => v ? wears.add(i) : wears.remove(i)),
                  ),
              ],
            ),
            Row(
              children: [
                Switch(value: st, onChanged: (v) => setState(() => st = v)),
                const Text('含 StatTrak™'),
                if (widget.kind == PickerKind.knife) ...[
                  const SizedBox(width: 12),
                  Switch(value: vanilla, onChanged: (v) => setState(() => vanilla = v)),
                  const Text('含原版'),
                ],
              ],
            ),
            Text(
              '共 ${n.length} 件，其中 $fresh 件不在清單中${fresh > bigWarn ? '　⚠ 超過 $bigWarn 件，比價會很久' : ''}',
              style: TextStyle(color: fresh > bigWarn ? AppColors.bad : AppColors.muted, fontSize: 12),
            ),
            const SizedBox(height: 8),
            SizedBox(
              width: double.infinity,
              child: FilledButton(
                onPressed: n.isEmpty
                    ? null
                    : () => Navigator.pop(context, (pickerTitle(widget.kind).split(' – ').first, n)),
                child: const Text('加入清單'),
              ),
            ),
          ],
        ),
      ),
    );
  }
}
