import 'dart:convert';

/// 一個 cookie 的名稱與值（只取送出 Cookie 標頭需要的部分）。
class CookiePair {
  final String name;
  final String value;
  const CookiePair(this.name, this.value);
}

/// 把多個來源（buff.market、api.buff.market）的 cookie 合併成 Cookie 標頭字串。
/// 同名後者覆蓋前者；略過空名稱與空值。
String buildCookieHeader(Iterable<CookiePair> cookies) {
  final m = <String, String>{};
  for (final c in cookies) {
    if (c.name.isEmpty || c.value.isEmpty) continue;
    m[c.name] = c.value;
  }
  return m.entries.map((e) => '${e.key}=${e.value}').join('; ');
}

/// 把 `a=b; c=d` 形式的 Cookie 字串拆成 pair（值內可含 `=`）。
List<CookiePair> parseCookieHeader(String header) {
  final out = <CookiePair>[];
  for (final part in header.split(';')) {
    final i = part.indexOf('=');
    if (i <= 0) continue;
    final name = part.substring(0, i).trim();
    if (name.isEmpty) continue;
    out.add(CookiePair(name, part.substring(i + 1).trim()));
  }
  return out;
}

/// 標頭字串裡有幾個 cookie（只用來顯示數量，不洩漏內容）。
int cookieCount(String header) =>
    header.split(';').where((p) => p.trim().contains('=')).length;

/// 標頭中是否含某名稱的 cookie。
bool hasCookie(String header, String name) => header
    .split(';')
    .map((p) => p.trim())
    .any((p) => p.startsWith('$name=') && p.length > name.length + 1);

/// Buff 可能的登入 session cookie 名稱（匿名訪客也可能拿到 `session`，所以只能當輔助）。
const buffSessionCookieNames = ['session', 'remember_me', 'P_INFO'];

bool hasSessionCookie(String header) => buffSessionCookieNames.any((n) => hasCookie(header, n));

enum BuffLoginState { loggedIn, loggedOut, unknown }

/// 解析 Buff `/account/api/user/info` 的回應：
/// code == OK 且 data 內有使用者 id 或暱稱 → 已登入；
/// code 含 login → 未登入；其他（網路錯誤、格式不明）→ unknown。
BuffLoginState parseLoginState(String? body) {
  if (body == null || body.isEmpty) return BuffLoginState.unknown;
  try {
    final d = jsonDecode(body);
    if (d is! Map) return BuffLoginState.unknown;
    final code = '${d['code']}';
    if (code == 'OK') {
      final data = d['data'];
      if (data is Map && (data['id'] != null || data['nickname'] != null)) {
        return BuffLoginState.loggedIn;
      }
      return BuffLoginState.loggedOut;
    }
    if (code.toLowerCase().contains('login')) return BuffLoginState.loggedOut;
  } catch (_) {}
  return BuffLoginState.unknown;
}
