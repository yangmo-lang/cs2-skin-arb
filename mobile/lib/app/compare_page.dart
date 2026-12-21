import 'package:flutter/material.dart';

import '../core/scanner.dart';
import 'detail_sheet.dart';
import 'state.dart';
import 'theme.dart';
import 'widgets.dart';

class ComparePage extends StatefulWidget {
  final AppState state;
  const ComparePage({super.key, required this.state});

  @override
  State<ComparePage> createState() => _ComparePageState();
}

class _ComparePageState extends State<ComparePage> {
  AppState get s => widget.state;

  @override
  void initState() {
    super.initState();
    s.addListener(_onState);
  }

  @override
  void dispose() {
    s.removeListener(_onState);
    super.dispose();
  }

  void _onState() {
    final n = s.notice;
    if (n != null && mounted) {
      s.notice = null;
      ScaffoldMessenger.of(context)
        ..hideCurrentSnackBar()
        ..showSnackBar(SnackBar(content: Text(n)));
    }
  }

  Future<void> _addGood(List<ScanRow> vis) async {
    final msg = ScaffoldMessenger.of(context);
    final names = [for (final r in vis) if (r.verdict == 'good') r.name];
    String text;
    if (names.isEmpty) {
      text = '目前顯示的項目中沒有比直充划算的';
    } else {
      final added = await s.addToWatchlist(names);
      text = added == 0
          ? '已在清單中：這 ${names.length} 件都已在清單'
          : '已加入清單：$added 件${added < names.length ? '（${names.length - added} 件已在清單中）' : ''}';
    }
    msg
      ..hideCurrentSnackBar()
      ..showSnackBar(SnackBar(content: Text(text)));
  }

  @override
  Widget build(BuildContext context) {
    return ListenableBuilder(
      listenable: s,
      builder: (context, _) {
        final vis = s.visible;
        return Scaffold(
          appBar: AppBar(
            title: const Text('CS2 飾品比價', style: TextStyle(fontWeight: FontWeight.w700)),
            actions: [
              PopupMenuButton<String>(
                tooltip: '更多',
                onSelected: (v) {
                  if (v == 'addgood') _addGood(vis);
                },
                itemBuilder: (_) => [
                  PopupMenuItem(
                    value: 'addgood',
                    enabled: vis.any((r) => r.verdict == 'good'),
                    child: const Text('把目前顯示的划算項目全加入清單'),
                  ),
                ],
              ),
              Padding(
                padding: const EdgeInsets.only(right: 12),
                child: s.running
                    ? FilledButton.tonalIcon(
                        onPressed: s.cancel,
                        icon: const Icon(Icons.stop_rounded),
                        label: const Text('取消'),
                        style: FilledButton.styleFrom(foregroundColor: AppColors.bad),
                      )
                    : FilledButton.icon(
                        onPressed: s.loaded ? s.start : null,
                        icon: const Icon(Icons.play_arrow_rounded),
                        label: const Text('開始'),
                      ),
              ),
            ],
          ),
          body: Column(
            children: [
              if (s.running) _progress(),
              if (s.rows.isNotEmpty || !s.running) _chips(vis.length),
              _filters(),
              Expanded(child: _list(vis)),
            ],
          ),
        );
      },
    );
  }

  Widget _progress() {
    final v = s.total > 0 ? s.done / s.total : null;
    return Padding(
      padding: const EdgeInsets.fromLTRB(16, 4, 16, 8),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          LinearProgressIndicator(value: v, borderRadius: BorderRadius.circular(4), minHeight: 6),
          const SizedBox(height: 6),
          Text(
            s.total > 0 ? '${s.done}/${s.total}　${s.current}' : s.current,
            maxLines: 1,
            overflow: TextOverflow.ellipsis,
            style: const TextStyle(color: AppColors.muted, fontSize: 12),
          ),
        ],
      ),
    );
  }

  Widget _chips(int shown) {
    final best = s.bestDisc;
    return SizedBox(
      height: 40,
      child: ListView(
        scrollDirection: Axis.horizontal,
        padding: const EdgeInsets.symmetric(horizontal: 16),
        children: [
          _chip('顯示 $shown/共 ${s.rows.length}', AppColors.accent),
          _chip('划算 ${s.goodCount} 件', AppColors.good),
          _chip('最佳折數 ${best == null ? '—' : best.toStringAsFixed(1)}', AppColors.good),
          _chip('匯率 ${s.fx == null ? '—' : s.fx!.toStringAsFixed(3)}', AppColors.muted),
        ],
      ),
    );
  }

  Widget _chip(String t, Color c) => Padding(
        padding: const EdgeInsets.only(right: 8, top: 4, bottom: 4),
        child: Chip(
          label: Text(t, style: TextStyle(color: c, fontWeight: FontWeight.w600, fontSize: 12)),
          backgroundColor: c.withValues(alpha: 0.12),
          side: BorderSide.none,
          visualDensity: VisualDensity.compact,
          padding: EdgeInsets.zero,
        ),
      );

  Widget _filters() {
    return Padding(
      padding: const EdgeInsets.fromLTRB(16, 4, 16, 4),
      child: Column(
        children: [
          Row(
            children: [
              Expanded(
                child: TextField(
                  decoration: const InputDecoration(
                    hintText: '搜尋中文或英文名稱',
                    prefixIcon: Icon(Icons.search, size: 20),
                  ),
                  onChanged: (v) {
                    s.query = v;
                    s.touch();
                  },
                ),
              ),
              const SizedBox(width: 8),
              Text('只看划算', style: TextStyle(color: AppColors.muted, fontSize: 12)),
              Switch(
                value: s.onlyGood,
                onChanged: (v) {
                  s.onlyGood = v;
                  s.touch();
                },
              ),
            ],
          ),
          const SizedBox(height: 4),
          Row(
            children: [
              const Text('平台', style: TextStyle(color: AppColors.muted, fontSize: 12)),
              const SizedBox(width: 6),
              DropdownButton<String>(
                value: s.platform,
                underline: const SizedBox(),
                isDense: true,
                items: const ['全部', 'CS.MONEY', 'Buff']
                    .map((e) => DropdownMenuItem(value: e, child: Text(e)))
                    .toList(),
                onChanged: (v) {
                  s.platform = v ?? '全部';
                  s.touch();
                },
              ),
              const Spacer(),
              SegmentedButton<SortKey>(
                showSelectedIcon: false,
                style: const ButtonStyle(visualDensity: VisualDensity.compact),
                segments: const [
                  ButtonSegment(value: SortKey.disc, label: Text('折數')),
                  ButtonSegment(value: SortKey.save, label: Text('省%')),
                  ButtonSegment(value: SortKey.volume, label: Text('成交量')),
                ],
                selected: {s.sort},
                onSelectionChanged: (v) {
                  s.sort = v.first;
                  s.touch();
                },
              ),
            ],
          ),
        ],
      ),
    );
  }

  Widget _list(List<ScanRow> vis) {
    if (vis.isEmpty) {
      return Center(
        child: Padding(
          padding: const EdgeInsets.all(32),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              Icon(s.rows.isEmpty ? Icons.query_stats_rounded : Icons.filter_alt_off_rounded,
                  size: 56, color: AppColors.muted),
              const SizedBox(height: 12),
              Text(
                s.running
                    ? '查詢中，結果會陸續出現…'
                    : (s.rows.isEmpty ? '按右上角「開始」比價\n（清單在「清單」分頁編輯）' : '沒有符合篩選條件的項目'),
                textAlign: TextAlign.center,
                style: const TextStyle(color: AppColors.muted),
              ),
            ],
          ),
        ),
      );
    }
    return ListView.separated(
      padding: const EdgeInsets.fromLTRB(16, 8, 16, 16),
      itemCount: vis.length,
      separatorBuilder: (_, __) => const SizedBox(height: 10),
      itemBuilder: (_, i) => _ItemCard(row: vis[i], direct: s.config.directDiscount, state: s),
    );
  }
}

class _ItemCard extends StatelessWidget {
  final ScanRow row;
  final double direct;
  final AppState state;
  const _ItemCard({required this.row, required this.direct, required this.state});

  @override
  Widget build(BuildContext context) {
    final r = row;
    final col = discColor(r.verdict);
    return Card(
      clipBehavior: Clip.antiAlias,
      child: InkWell(
        onTap: () => showDetailSheet(context, r, direct, state),
        onLongPress: () async {
          final n = await state.addToWatchlist([r.name]);
          if (context.mounted) {
            ScaffoldMessenger.of(context)
              ..hideCurrentSnackBar()
              ..showSnackBar(SnackBar(content: Text(n > 0 ? '已加入清單：${r.display}' : '已在清單中：${r.display}')));
          }
        },
        child: Padding(
          padding: const EdgeInsets.all(12),
          child: Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              ItemImage(base: r.img, size: 72),
              const SizedBox(width: 12),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(r.display,
                        maxLines: 2, overflow: TextOverflow.ellipsis, style: const TextStyle(fontWeight: FontWeight.w700)),
                    if (r.zh != null && r.zh!.isNotEmpty)
                      Text(r.name,
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                          style: const TextStyle(color: AppColors.muted, fontSize: 11)),
                    const SizedBox(height: 6),
                    Wrap(
                      spacing: 6,
                      runSpacing: 4,
                      children: [
                        if (r.best != null) Pill(r.best!),
                        if (r.savePct != null)
                          Pill('比直充省 ${r.savePct!.toStringAsFixed(1)}%',
                              color: r.savePct! > 0 ? AppColors.good : AppColors.bad),
                      ],
                    ),
                    const SizedBox(height: 6),
                    Text(
                      '買入 NT\$ ${fmtTwd(r.bestPrice)} → 實拿 NT\$ ${fmtTwd(r.steamNet)}',
                      style: const TextStyle(fontSize: 12),
                    ),
                    Text('24h 量 ${fmtNum(r.steamVolume)}',
                        style: const TextStyle(color: AppColors.muted, fontSize: 11)),
                  ],
                ),
              ),
              const SizedBox(width: 8),
              Column(
                crossAxisAlignment: CrossAxisAlignment.end,
                children: [
                  Text(r.bestDisc == null ? '—' : r.bestDisc!.toStringAsFixed(1),
                      style: TextStyle(fontSize: 28, fontWeight: FontWeight.w800, color: col, height: 1.0)),
                  const Text('折', style: TextStyle(color: AppColors.muted, fontSize: 11)),
                ],
              ),
            ],
          ),
        ),
      ),
    );
  }
}
