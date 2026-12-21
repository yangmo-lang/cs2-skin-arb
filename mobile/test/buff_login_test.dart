import 'package:cs2_skin_arb/core/buff_login.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  test('buildCookieHeader merges, dedupes, skips empty', () {
    final h = buildCookieHeader(const [
      CookiePair('session', 'a'),
      CookiePair('csrf_token', 'b'),
      CookiePair('session', 'c'),
      CookiePair('', 'x'),
      CookiePair('empty', ''),
    ]);
    expect(h, 'session=c; csrf_token=b');
    expect(cookieCount(h), 2);
    expect(cookieCount(''), 0);
  });
  test('parseCookieHeader keeps = inside values', () {
    final l = parseCookieHeader('a=1; b=x=y==; junk; =z');
    expect(l.map((c) => '${c.name}|${c.value}').toList(), ['a|1', 'b|x=y==']);
  });
  test('hasCookie / hasSessionCookie', () {
    expect(hasCookie('a=1; session=zz', 'session'), isTrue);
    expect(hasCookie('xsession=1', 'session'), isFalse);
    expect(hasCookie('session=', 'session'), isFalse);
    expect(hasSessionCookie('csrf_token=1'), isFalse);
    expect(hasSessionCookie('csrf_token=1; remember_me=q'), isTrue);
  });
  test('parseLoginState', () {
    expect(parseLoginState('{"code":"OK","data":{"id":"123","nickname":"n"}}'), BuffLoginState.loggedIn);
    expect(parseLoginState('{"code":"OK","data":{}}'), BuffLoginState.loggedOut);
    expect(parseLoginState('{"code":"Login Required"}'), BuffLoginState.loggedOut);
    expect(parseLoginState('{"code":"System Error"}'), BuffLoginState.unknown);
    expect(parseLoginState('<html>'), BuffLoginState.unknown);
    expect(parseLoginState(null), BuffLoginState.unknown);
  });
}
