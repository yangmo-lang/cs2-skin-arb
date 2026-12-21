import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:webview_flutter/webview_flutter.dart';
import 'package:http/http.dart' as http;

import '../core/buff_login.dart';
import 'theme.dart';

const buffHome = 'https://buff.market/';
const _userInfoUrl = 'https://api.buff.market/account/api/user/info';
const _mobileUa = 'Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 '
    '(KHTML, like Gecko) Chrome/126.0.0.0 Mobile Safari/537.36';

const _channel = MethodChannel('cs2arb/cookies');

/// 讀取 WebView 內 buff.market / api.buff.market 的 cookie（原生 CookieManager，含 HttpOnly）。
Future<String> readBuffCookieHeader() async {
  final all = <CookiePair>[];
  for (final u in ['https://buff.market/', 'https://api.buff.market/']) {
    final raw = await _channel.invokeMethod<String>('getCookie', {'url': u}) ?? '';
    all.addAll(parseCookieHeader(raw));
  }
  return buildCookieHeader(all);
}

Future<void> clearBuffWebViewCookies() async {
  await _channel.invokeMethod('clear');
}

/// 在 App 內開 Buff 網頁讓使用者自己登入；成功後 pop 出 cookie 字串（沒完成則 null）。
class BuffLoginPage extends StatefulWidget {
  const BuffLoginPage({super.key});
  @override
  State<BuffLoginPage> createState() => _BuffLoginPageState();
}

class _BuffLoginPageState extends State<BuffLoginPage> {
  Timer? _timer;
  String _cookie = '';
  BuffLoginState _state = BuffLoginState.unknown;
  bool _busy = false;
  double _progress = 0;
  late final WebViewController _web;

  @override
  void initState() {
    super.initState();
    _web = WebViewController()
      ..setJavaScriptMode(JavaScriptMode.unrestricted)
      ..setUserAgent(_mobileUa)
      // 不攔截任何導向：Steam OpenID 會跳到 steamcommunity.com 再回來，全部留在 WebView 內。
      ..setNavigationDelegate(NavigationDelegate(
        onProgress: (p) {
          if (mounted) setState(() => _progress = p / 100);
        },
        onPageFinished: (_) => _check(),
      ))
      ..loadRequest(Uri.parse(buffHome));
    _timer = Timer.periodic(const Duration(seconds: 3), (_) => _check());
  }

  @override
  void dispose() {
    _timer?.cancel();
    super.dispose();
  }

  Future<void> _check() async {
    if (_busy || !mounted) return;
    _busy = true;
    try {
      final header = await readBuffCookieHeader();
      var st = BuffLoginState.unknown;
      if (header.isNotEmpty) {
        try {
          final r = await http
              .get(Uri.parse(_userInfoUrl), headers: {'Cookie': header, 'User-Agent': _mobileUa})
              .timeout(const Duration(seconds: 8));
          st = parseLoginState(r.body);
        } catch (_) {}
      }
      if (mounted) setState(() {
        _cookie = header;
        _state = st;
      });
    } catch (_) {
    } finally {
      _busy = false;
    }
  }

  Future<void> _done() async {
    await _check();
    if (!mounted) return;
    if (_cookie.isEmpty) {
      ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('還沒有取得任何 cookie，請先登入')));
      return;
    }
    if (_state == BuffLoginState.loggedOut) {
      final ok = await showDialog<bool>(
        context: context,
        builder: (c) => AlertDialog(
          title: const Text('看起來還沒登入'),
          content: const Text('Buff 回應「未登入」。仍要儲存目前的 cookie 嗎？'),
          actions: [
            TextButton(onPressed: () => Navigator.pop(c, false), child: const Text('繼續登入')),
            TextButton(onPressed: () => Navigator.pop(c, true), child: const Text('仍要儲存')),
          ],
        ),
      );
      if (ok != true) return;
    }
    if (mounted) Navigator.pop(context, _cookie);
  }

  @override
  Widget build(BuildContext context) {
    final (label, color) = switch (_state) {
      BuffLoginState.loggedIn => ('已偵測到登入（${cookieCount(_cookie)} 個 cookie）', AppColors.accent),
      BuffLoginState.loggedOut => ('尚未登入', AppColors.muted),
      BuffLoginState.unknown =>
        (_cookie.isEmpty ? '請在下方網頁登入 Buff' : '已有 ${cookieCount(_cookie)} 個 cookie，登入狀態未確認', AppColors.muted),
    };
    return Scaffold(
      appBar: AppBar(
        title: const Text('登入 Buff'),
        actions: [
          TextButton(
            onPressed: _done,
            child: Text('完成', style: TextStyle(fontWeight: FontWeight.w700, color: AppColors.accent)),
          ),
        ],
        bottom: PreferredSize(
          preferredSize: const Size.fromHeight(26),
          child: Padding(
            padding: const EdgeInsets.only(bottom: 6),
            child: Text(label, style: TextStyle(color: color, fontSize: 12)),
          ),
        ),
      ),
      body: Column(children: [
        if (_progress > 0 && _progress < 1) LinearProgressIndicator(value: _progress, minHeight: 2),
        Expanded(
          child: WebViewWidget(controller: _web),
        ),
      ]),
    );
  }
}
