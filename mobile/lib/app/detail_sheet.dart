import 'package:flutter/material.dart';
import 'package:url_launcher/url_launcher.dart';

import '../core/scanner.dart';
import '../core/sources.dart';
import 'state.dart';
import 'theme.dart';
import 'widgets.dart';

void showDetailSheet(BuildContext context, ScanRow r, double direct, AppState state) {
  showModalBottomSheet<void>(
    context: context,
    isScrollControlled: true,
    showDragHandle: true,
    constraints: BoxConstraints(maxHeight: MediaQuery.of(context).size.height * 0.92),
    builder: (_) => _Detail(r: r, direct: direct, state: state),
  );
}

Future<void> _open(BuildContext context, String url) async {
  final ok = await launchUrl(Uri.parse(url), mode: LaunchMode.externalApplication);
  if (!ok && context.mounted) {
    ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text('無法開啟 $url')));
  }
}

class _Detail extends StatelessWidget {
  final ScanRow r;
  final double direct;
  final AppState state;
  const _Detail({required this.r, required this.direct, required this.state});

  @override
  Widget build(BuildContext context) {
    final col = discColor(r.verdict);
    final buffUrl = r.buffId != null
        ? buffGoodsUrl(r.buffId)
        : 'https://buff.market/market/csgo#tab=selling&search=${enc(r.name)}';
    return SingleChildScrollView(
      padding: const EdgeInsets.fromLTRB(20, 0, 20, 24),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Center(child: ItemImage(base: r.img, size: 220, px: 360)),
          const SizedBox(height: 14),
          Text(r.display, style: const TextStyle(fontSize: 20, fontWeight: FontWeight.w800)),
          if (r.zh != null && r.zh!.isNotEmpty)
            Text(r.name, style: const TextStyle(color: AppColors.muted, fontSize: 12)),
          const SizedBox(height: 14),
          Row(
            crossAxisAlignment: CrossAxisAlignment.end,
            children: [
              Text(r.bestDisc == null ? '—' : r.bestDisc!.toStringAsFixed(2),
                  style: TextStyle(fontSize: 44, fontWeight: FontWeight.w800, color: col, height: 1.0)),
              const SizedBox(width: 6),
              const Padding(
                padding: EdgeInsets.only(bottom: 6),
                child: Text('折', style: TextStyle(color: AppColors.muted)),
              ),
              const Spacer(),
              if (r.savePct != null)
                Pill(
                  r.savePct! > 0
                      ? '比直充（${direct.toStringAsFixed(0)} 折）省 ${r.savePct!.toStringAsFixed(1)}%'
                      : '不如直充（${direct.toStringAsFixed(0)} 折）',
                  color: col,
                ),
            ],
          ),
          const SizedBox(height: 16),
          _table(),
          const SizedBox(height: 16),
          Text('Steam 來源：${r.steamSrc.isEmpty ? '—' : r.steamSrc}'
              '${r.steamSrc == 'search' ? '（匯率估算）' : ''}',
              style: const TextStyle(color: AppColors.muted, fontSize: 11)),
          const SizedBox(height: 12),
          ListenableBuilder(
            listenable: state,
            builder: (context, _) {
              final inList = state.inWatchlist(r.name);
              return SizedBox(
                width: double.infinity,
                child: FilledButton.icon(
                  onPressed: inList
                      ? null
                      : () async {
                          final n = await state.addToWatchlist([r.name]);
                          if (context.mounted) {
                            ScaffoldMessenger.of(context)
                              ..hideCurrentSnackBar()
                              ..showSnackBar(SnackBar(content: Text(n > 0 ? '已加入清單' : '已在清單中')));
                          }
                        },
                  icon: Icon(inList ? Icons.check : Icons.playlist_add),
                  label: Text(inList ? '已在清單中' : '加入清單'),
                ),
              );
            },
          ),
          const SizedBox(height: 8),
          Wrap(
            spacing: 8,
            runSpacing: 8,
            children: [
              FilledButton.tonalIcon(
                  onPressed: () => _open(context, steamListingUrl(r.name)),
                  icon: const Icon(Icons.open_in_new, size: 16),
                  label: const Text('Steam')),
              FilledButton.tonalIcon(
                  onPressed: () => _open(context, cmUrl(r.name)),
                  icon: const Icon(Icons.open_in_new, size: 16),
                  label: const Text('CS.MONEY')),
              FilledButton.tonalIcon(
                  onPressed: () => _open(context, buffUrl),
                  icon: const Icon(Icons.open_in_new, size: 16),
                  label: const Text('Buff')),
            ],
          ),
        ],
      ),
    );
  }

  Widget _table() {
    Widget row(String a, String b, String c, String d, {bool head = false, Color? color}) {
      final st = TextStyle(
          fontSize: 12, color: head ? AppColors.muted : color, fontWeight: head ? FontWeight.w600 : FontWeight.w500);
      return Padding(
        padding: const EdgeInsets.symmetric(vertical: 6),
        child: Row(children: [
          Expanded(flex: 3, child: Text(a, style: st)),
          Expanded(flex: 3, child: Text(b, style: st, textAlign: TextAlign.right)),
          Expanded(flex: 3, child: Text(c, style: st, textAlign: TextAlign.right)),
          Expanded(flex: 2, child: Text(d, style: st, textAlign: TextAlign.right)),
        ]),
      );
    }

    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
      decoration: BoxDecoration(
        color: const Color(0xFF191C22),
        borderRadius: BorderRadius.circular(12),
      ),
      child: Column(children: [
        row('平台', '買入 NT\$', 'USD / 在售', '折數', head: true),
        const Divider(height: 1, color: AppColors.line),
        row('CS.MONEY', fmtTwd(r.cmPrice), r.cmUsd == null ? '—' : '${fmt2(r.cmUsd)} / ${r.cmNum ?? '—'}',
            r.cmDisc == null ? '—' : r.cmDisc!.toStringAsFixed(1),
            color: r.best == 'CS.MONEY' ? AppColors.good : null),
        row('Buff', fmtTwd(r.buffPrice), r.buffUsd == null ? '—' : '${fmt2(r.buffUsd)} / ${r.buffNum ?? '—'}',
            r.buffDisc == null ? '—' : r.buffDisc!.toStringAsFixed(1),
            color: r.best == 'Buff' ? AppColors.good : null),
        const Divider(height: 1, color: AppColors.line),
        row('Steam 買家價', fmtTwd(r.steamBuyer), '', ''),
        row('Steam 實拿', fmtTwd(r.steamNet), '', ''),
        row('24h 成交量', fmtNum(r.steamVolume), '', ''),
      ]),
    );
  }
}
