import 'package:flutter/material.dart';

import '../core/buff_login.dart';
import '../core/config.dart';
import '../core/fees.dart';
import 'buff_login_page.dart';
import 'state.dart';
import 'theme.dart';
import 'widgets.dart';

class SettingsPage extends StatefulWidget {
  final AppState state;
  const SettingsPage({super.key, required this.state});

  @override
  State<SettingsPage> createState() => _SettingsPageState();
}

class _SettingsPageState extends State<SettingsPage> {
  AppState get s => widget.state;
  AppConfig get c => s.config;
  late final TextEditingController cookie;
  bool showCookie = false;

  @override
  void initState() {
    super.initState();
    cookie = TextEditingController(text: c.cookie);
    s.addListener(_resync);
  }

  void _resync() {
    if (cookie.text.isEmpty && c.cookie.isNotEmpty) cookie.text = c.cookie;
    if (mounted) setState(() {});
  }

  @override
  void dispose() {
    s.removeListener(_resync);
    cookie.dispose();
    super.dispose();
  }

  void _set(VoidCallback f) {
    setState(f);
    s.saveConfig();
  }

  Future<void> _login() async {
    final res = await Navigator.of(context).push<String>(MaterialPageRoute(builder: (_) => const BuffLoginPage()));
    if (res == null || res.isEmpty) return;
    await s.setLoginCookie(res);
    c.mode = 'buff';
    await s.saveConfig();
    if (!mounted) return;
    setState(() => cookie.text = c.cookie);
    ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text('已取得 cookie（${cookieCount(c.cookie)} 個）')));
  }

  Future<void> _logout() async {
    await s.saveCookie('');
    try {
      await clearBuffWebViewCookies();
    } catch (_) {}
    if (!mounted) return;
    setState(() => cookie.text = '');
    ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('已登出並清除 cookie')));
  }

  Widget _gap([double h = 12]) => SizedBox(height: h);

  Widget _method(String label, String value, ValueChanged<String> on) => Row(
        children: [
          Expanded(child: Text(label, style: const TextStyle(fontWeight: FontWeight.w600))),
          SegmentedButton<String>(
            showSelectedIcon: false,
            style: const ButtonStyle(visualDensity: VisualDensity.compact),
            segments: const [
              ButtonSegment(value: 'card', label: Text('刷卡')),
              ButtonSegment(value: 'crypto', label: Text('加密貨幣')),
            ],
            selected: {value},
            onSelectionChanged: (v) => on(v.first),
          ),
        ],
      );

  Widget _pair(Widget a, Widget b) => Row(children: [Expanded(child: a), const SizedBox(width: 10), Expanded(child: b)]);

  @override
  Widget build(BuildContext context) {
    final multCm = costMultiplier(c, 'cm');
    final multBuff = costMultiplier(c, 'buff');
    return Scaffold(
      appBar: AppBar(title: const Text('設定', style: TextStyle(fontWeight: FontWeight.w700))),
      body: ListView(
        padding: const EdgeInsets.fromLTRB(16, 4, 16, 24),
        children: [
          SectionCard(title: '比價', icon: Icons.tune, children: [
            NumField(
              label: '比較基準（直充 Steam 餘額 = 100 折）',
              value: c.directDiscount,
              suffix: '折',
              helper: '填 100 = 直接儲值原價；若你能用折扣買到餘額，填那個折數。最佳折數低於它 = 比直充划算',
              onChanged: (v) => _set(() => c.directDiscount = v),
            ),
            _gap(),
            _pair(
              NumField(label: '買入價下限', value: c.minPrice, suffix: 'NT\$', onChanged: (v) => _set(() => c.minPrice = v)),
              NumField(label: '買入價上限', value: c.maxPrice, suffix: 'NT\$', onChanged: (v) => _set(() => c.maxPrice = v)),
            ),
            _gap(),
            NumField(
              label: '最少在售數',
              value: c.minListings.toDouble(),
              integer: true,
              onChanged: (v) => _set(() => c.minListings = v.toInt()),
            ),
            SwitchListTile(
              contentPadding: EdgeInsets.zero,
              title: const Text('查 CS.MONEY'),
              value: c.useCsmoney,
              onChanged: (v) => _set(() => c.useCsmoney = v),
            ),
            SwitchListTile(
              contentPadding: EdgeInsets.zero,
              title: const Text('查 Buff'),
              subtitle: const Text('匿名模式只涵蓋 Buff 熱門前 100 件'),
              value: c.useBuff,
              onChanged: (v) => _set(() => c.useBuff = v),
            ),
          ]),
          _gap(),
          SectionCard(title: '匯率', icon: Icons.currency_exchange, children: [
            SwitchListTile(
              contentPadding: EdgeInsets.zero,
              title: const Text('每次開始時自動取得 USD→TWD'),
              subtitle: Text(s.fx != null ? '上次：1 USD = ${s.fx!.toStringAsFixed(4)} TWD（${s.fxSource}）' : '失敗時改用下面的值'),
              value: c.fxAuto,
              onChanged: (v) => _set(() => c.fxAuto = v),
            ),
            _gap(4),
            NumField(
              label: c.fxAuto ? '後備匯率' : '手動匯率',
              value: c.fxRate,
              suffix: 'TWD / USD',
              onChanged: (v) => _set(() => c.fxRate = v),
            ),
          ]),
          _gap(),
          SectionCard(title: 'Steam', icon: Icons.sell_outlined, children: [
            NumField(
              label: '請求間隔',
              value: c.steamInterval,
              suffix: '秒',
              helper: '預設 3 秒；被限流（429）會自動退避，連續 5 件失敗就停止查 Steam',
              onChanged: (v) => _set(() => c.steamInterval = v),
            ),
            _gap(),
            _pair(
              NumField(label: 'Steam 手續費', value: c.steamFeePct, suffix: '%', onChanged: (v) => _set(() => c.steamFeePct = v)),
              NumField(label: 'CS2 手續費', value: c.cs2FeePct, suffix: '%', onChanged: (v) => _set(() => c.cs2FeePct = v)),
            ),
            const Padding(
              padding: EdgeInsets.only(top: 6),
              child: Text('各項至少 0.01 元、無條件捨去；預設買家 115.00 → 實拿 100.00',
                  style: TextStyle(color: AppColors.muted, fontSize: 11)),
            ),
          ]),
          _gap(),
          SectionCard(title: '儲值成本', icon: Icons.account_balance_wallet_outlined, children: [
            _pair(
              NumField(label: '每次儲值金額', value: c.depositUsd, suffix: 'USD', onChanged: (v) => _set(() => c.depositUsd = v)),
              NumField(label: '銀行海外刷卡費', value: c.cardFee, suffix: '%', onChanged: (v) => _set(() => c.cardFee = v)),
            ),
            const Padding(
              padding: EdgeInsets.only(top: 4, bottom: 10),
              child: Text('固定手續費會攤到每次儲值金額；銀行刷卡費只在「刷卡」時計入。',
                  style: TextStyle(color: AppColors.muted, fontSize: 11)),
            ),
            const Divider(color: AppColors.line),
            _method('CS.MONEY', c.cmMethod, (v) => _set(() => c.cmMethod = v)),
            _gap(),
            if (c.cmMethod == 'card')
              _pair(
                NumField(label: '刷卡 %', value: c.cmCardPct, suffix: '%', onChanged: (v) => _set(() => c.cmCardPct = v)),
                NumField(label: '固定費', value: c.cmCardFixed, suffix: 'USD', onChanged: (v) => _set(() => c.cmCardFixed = v)),
              )
            else
              NumField(label: '加密貨幣 %', value: c.cmCryptoPct, suffix: '%', onChanged: (v) => _set(() => c.cmCryptoPct = v)),
            _gap(4),
            Text('成本倍率 ${multCm.toStringAsFixed(5)}', style: const TextStyle(color: AppColors.accent, fontSize: 12)),
            _gap(6),
            const Divider(color: AppColors.line),
            _method('Buff', c.buffMethod, (v) => _set(() => c.buffMethod = v)),
            _gap(),
            if (c.buffMethod == 'card')
              _pair(
                NumField(label: '刷卡 %', value: c.buffCardPct, suffix: '%', onChanged: (v) => _set(() => c.buffCardPct = v)),
                NumField(label: '固定費', value: c.buffCardFixed, suffix: 'USD', onChanged: (v) => _set(() => c.buffCardFixed = v)),
              )
            else
              NumField(label: '加密貨幣 %', value: c.buffCryptoPct, suffix: '%', onChanged: (v) => _set(() => c.buffCryptoPct = v)),
            _gap(4),
            Text('成本倍率 ${multBuff.toStringAsFixed(5)}', style: const TextStyle(color: AppColors.accent, fontSize: 12)),
          ]),
          _gap(),
          SectionCard(title: 'Buff 登入模式', icon: Icons.lock_outline, children: [
            Container(
              padding: const EdgeInsets.all(10),
              decoration: BoxDecoration(
                color: AppColors.bad.withValues(alpha: 0.12),
                borderRadius: BorderRadius.circular(10),
              ),
              child: const Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
                Icon(Icons.warning_amber_rounded, color: AppColors.bad, size: 18),
                SizedBox(width: 8),
                Expanded(
                  child: Text('Cookie 等同你的登入狀態，屬於私人資料：只存在本機（加密儲存），不要分享給任何人。'
                      '此模式尚未用真實帳號測試。',
                      style: TextStyle(fontSize: 12)),
                ),
              ]),
            ),
            _gap(),
            SegmentedButton<String>(
              showSelectedIcon: false,
              segments: const [
                ButtonSegment(value: 'list', label: Text('清單模式')),
                ButtonSegment(value: 'buff', label: Text('Buff 登入模式')),
              ],
              selected: {c.mode},
              onSelectionChanged: (v) => _set(() => c.mode = v.first),
            ),
            _gap(),
            Row(children: [
              Icon(c.cookie.isEmpty ? Icons.person_off_outlined : Icons.verified_user_outlined,
                  size: 18, color: c.cookie.isEmpty ? AppColors.muted : AppColors.accent),
              const SizedBox(width: 6),
              Expanded(
                child: Text(
                  c.cookie.isEmpty ? '未登入' : '已登入（${cookieCount(c.cookie)} 個 cookie）',
                  style: TextStyle(color: c.cookie.isEmpty ? AppColors.muted : AppColors.accent, fontWeight: FontWeight.w600),
                ),
              ),
            ]),
            _gap(8),
            Row(children: [
              Expanded(
                child: FilledButton.icon(
                  onPressed: _login,
                  icon: const Icon(Icons.login),
                  label: Text(c.cookie.isEmpty ? '登入 Buff' : '重新登入'),
                ),
              ),
              const SizedBox(width: 10),
              OutlinedButton.icon(
                onPressed: c.cookie.isEmpty ? null : _logout,
                icon: const Icon(Icons.logout),
                label: const Text('登出 / 清除'),
              ),
            ]),
            _gap(),
            TextField(
              controller: cookie,
              obscureText: !showCookie,
              maxLines: showCookie ? 3 : 1,
              decoration: InputDecoration(
                labelText: 'Buff Cookie（可手動貼上）',
                suffixIcon: IconButton(
                  icon: Icon(showCookie ? Icons.visibility_off : Icons.visibility),
                  onPressed: () => setState(() => showCookie = !showCookie),
                ),
              ),
              onChanged: (v) => s.saveCookie(v),
            ),
            _gap(),
            _pair(
              NumField(
                  label: '掃描頁數', value: c.buffPages.toDouble(), integer: true, onChanged: (v) => _set(() => c.buffPages = v.toInt())),
              NumField(
                  label: '最多查幾件', value: c.maxItems.toDouble(), integer: true, onChanged: (v) => _set(() => c.maxItems = v.toInt())),
            ),
          ]),
          _gap(),
          const SectionCard(title: '關於', icon: Icons.info_outline, children: [
            Text(
              '只讀取公開價格，不登入、不買賣。折數 = 買入價 ÷ Steam 實拿 × 100，越低越好。\n'
              '買入的飾品有交易保護／冷卻期；Steam 餘額無法提領；價格僅供參考，不構成投資建議。',
              style: TextStyle(color: AppColors.muted, fontSize: 12, height: 1.5),
            ),
          ]),
        ],
      ),
    );
  }
}
