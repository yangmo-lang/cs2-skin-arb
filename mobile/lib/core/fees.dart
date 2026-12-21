/// Money parsing and fee algorithms — direct port of cs_arb_core.py.
import 'config.dart';

int toCents(double x) => (x * 100).round();

/// '$3.36' / 'US$ 1,234.50' / '3,36€' -> 3.36 (last '.'/',' is the decimal mark).
double? parseMoney(String? s) {
  final m = RegExp(r'\d[\d.,\s]*').firstMatch(s ?? '');
  if (m == null) return null;
  var t = m.group(0)!.trim().replaceAll(RegExp(r'\s'), '');
  if (t.contains(',') && t.contains('.')) {
    if (t.lastIndexOf(',') > t.lastIndexOf('.')) {
      t = t.replaceAll('.', '').replaceAll(',', '.');
    } else {
      t = t.replaceAll(',', '');
    }
  } else if (t.contains(',')) {
    final tail = t.split(',').last;
    t = (tail.length == 1 || tail.length == 2) ? t.replaceAll(',', '.') : t.replaceAll(',', '');
  }
  return double.tryParse(t);
}

/// 'NT$ 1,234' / 'NT$ 1,234.56' -> double. Commas are always thousands separators.
double? parseTwd(String? s) {
  final m = RegExp(r'\d[\d.,\s]*').firstMatch(s ?? '');
  if (m == null) return null;
  var t = m.group(0)!.trim().replaceAll(RegExp(r'\s'), '').replaceAll(',', '');
  while (t.endsWith('.')) {
    t = t.substring(0, t.length - 1);
  }
  return double.tryParse(t);
}

/// pct (e.g. 5.0) -> thousandths of a percent as int, exact for <= 3 decimals.
int _milli(double pct) => (pct * 1000).round();

/// net * pct%, floored, at least 1 cent.
int pctCents(int netCents, double pct) {
  final v = (netCents * _milli(pct)) ~/ 100000;
  return v < 1 ? 1 : v;
}

/// seller net (cents) -> (Steam fee, CS2 fee), each >= 1 cent, floored.
(int, int) steamFeesCents(int netCents, [double steamPct = 5.0, double cs2Pct = 10.0]) =>
    (pctCents(netCents, steamPct), pctCents(netCents, cs2Pct));

/// buyer price (cents) -> max seller net s such that s + fees <= buyer.
int steamNetCents(int buyerCents, [double steamPct = 5.0, double cs2Pct = 10.0]) {
  if (buyerCents <= 0) return 0;
  // Upper bound estimate so big prices don't need millions of iterations.
  final est = (buyerCents * 100000) ~/ (100000 + _milli(steamPct) + _milli(cs2Pct)) + 3;
  var s = est < buyerCents ? est : buyerCents;
  while (s > 0) {
    final (a, b) = steamFeesCents(s, steamPct, cs2Pct);
    if (s + a + b <= buyerCents) return s;
    s--;
  }
  return 0;
}

/// Deposit cost multiplier (USD price × FX × this = TWD paid). plat = 'cm' | 'buff'.
/// card: (1 + platform% + fixedUSD/deposit) × (1 + bank card fee%); crypto: 1 + crypto%.
double costMultiplier(AppConfig c, String plat) {
  final isCm = plat == 'cm';
  final method = isCm ? c.cmMethod : c.buffMethod;
  if (method == 'crypto') {
    return 1 + (isCm ? c.cmCryptoPct : c.buffCryptoPct) / 100;
  }
  var dep = c.depositUsd;
  if (dep <= 0) dep = 100.0;
  final pct = isCm ? c.cmCardPct : c.buffCardPct;
  final fixed = isCm ? c.cmCardFixed : c.buffCardFixed;
  final eff = pct / 100 + fixed / dep;
  return (1 + eff) * (1 + c.cardFee / 100);
}

double? buyTwd(double? usd, AppConfig c, String plat, double fx) =>
    usd == null ? null : usd * fx * costMultiplier(c, plat);
