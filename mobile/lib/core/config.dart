/// App configuration (mirrors DEFAULT_CONFIG in cs_arb_core.py). UI independent.
/// 2 = 比較基準預設 100（舊版預設 85 只遷移一次）
const int kConfigVersion = 2;

class AppConfig {
  String cookie; // Buff cookie (kept in secure storage by the app layer, never in prefs)
  String mode; // 'list' | 'buff'
  double directDiscount;
  double minPrice;
  double maxPrice;
  double fxRate;
  bool fxAuto;
  double steamFeePct;
  double cs2FeePct;
  double cardFee;
  double depositUsd;
  String cmMethod; // 'card' | 'crypto'
  double cmCardPct;
  double cmCardFixed;
  double cmCryptoPct;
  String buffMethod;
  double buffCardPct;
  double buffCardFixed;
  double buffCryptoPct;
  int minListings;
  int buffPages;
  int maxItems;
  double steamInterval;
  bool useCsmoney;
  bool useBuff;

  AppConfig({
    this.cookie = '',
    this.mode = 'list',
    this.directDiscount = 100.0, // 比較基準：直充 Steam 餘額 = 100 折
    this.minPrice = 15.0,
    this.maxPrice = 15000.0,
    this.fxRate = 32.0,
    this.fxAuto = true,
    this.steamFeePct = 5.0,
    this.cs2FeePct = 10.0,
    this.cardFee = 3.0,
    this.depositUsd = 100.0,
    this.cmMethod = 'card',
    this.cmCardPct = 3.0,
    this.cmCardFixed = 0.30,
    this.cmCryptoPct = 0.0,
    this.buffMethod = 'card',
    this.buffCardPct = 3.5,
    this.buffCardFixed = 0.15,
    this.buffCryptoPct = 0.0,
    this.minListings = 1,
    this.buffPages = 5,
    this.maxItems = 100,
    this.steamInterval = 3.0,
    this.useCsmoney = true,
    this.useBuff = true,
  });

  AppConfig copy() => AppConfig.fromJson(toJson(), cookie: cookie);

  /// Cookie is intentionally NOT part of toJson (it goes to secure storage).
  Map<String, dynamic> toJson() => {
        'mode': mode,
        'direct_discount': directDiscount,
        'config_version': kConfigVersion,
        'min_price': minPrice,
        'max_price': maxPrice,
        'fx_rate': fxRate,
        'fx_auto': fxAuto,
        'steam_fee_pct': steamFeePct,
        'cs2_fee_pct': cs2FeePct,
        'card_fee': cardFee,
        'deposit_usd': depositUsd,
        'cm_method': cmMethod,
        'cm_card_pct': cmCardPct,
        'cm_card_fixed': cmCardFixed,
        'cm_crypto_pct': cmCryptoPct,
        'buff_method': buffMethod,
        'buff_card_pct': buffCardPct,
        'buff_card_fixed': buffCardFixed,
        'buff_crypto_pct': buffCryptoPct,
        'min_listings': minListings,
        'buff_pages': buffPages,
        'max_items': maxItems,
        'steam_interval': steamInterval,
        'use_csmoney': useCsmoney,
        'use_buff': useBuff,
      };

  factory AppConfig.fromJson(Map<String, dynamic> j, {String cookie = ''}) {
    final d = AppConfig();
    double n(String k, double def) => (j[k] is num) ? (j[k] as num).toDouble() : def;
    int i(String k, int def) => (j[k] is num) ? (j[k] as num).toInt() : def;
    bool b(String k, bool def) => (j[k] is bool) ? j[k] as bool : def;
    String s(String k, String def) => (j[k] is String) ? j[k] as String : def;
    return AppConfig(
      cookie: cookie,
      mode: s('mode', d.mode),
      // 一次性遷移：舊預設 85（直購折扣）-> 100（直充原價）；其他值保留
      directDiscount: (i('config_version', 1) < kConfigVersion && n('direct_discount', d.directDiscount) == 85.0)
          ? 100.0
          : n('direct_discount', d.directDiscount),
      minPrice: n('min_price', d.minPrice),
      maxPrice: n('max_price', d.maxPrice),
      fxRate: n('fx_rate', d.fxRate),
      fxAuto: b('fx_auto', d.fxAuto),
      steamFeePct: n('steam_fee_pct', d.steamFeePct),
      cs2FeePct: n('cs2_fee_pct', d.cs2FeePct),
      cardFee: n('card_fee', d.cardFee),
      depositUsd: n('deposit_usd', d.depositUsd),
      cmMethod: s('cm_method', d.cmMethod),
      cmCardPct: n('cm_card_pct', d.cmCardPct),
      cmCardFixed: n('cm_card_fixed', d.cmCardFixed),
      cmCryptoPct: n('cm_crypto_pct', d.cmCryptoPct),
      buffMethod: s('buff_method', d.buffMethod),
      buffCardPct: n('buff_card_pct', d.buffCardPct),
      buffCardFixed: n('buff_card_fixed', d.buffCardFixed),
      buffCryptoPct: n('buff_crypto_pct', d.buffCryptoPct),
      minListings: i('min_listings', d.minListings),
      buffPages: i('buff_pages', d.buffPages),
      maxItems: i('max_items', d.maxItems),
      steamInterval: n('steam_interval', d.steamInterval),
      useCsmoney: b('use_csmoney', d.useCsmoney),
      useBuff: b('use_buff', d.useBuff),
    );
  }
}

/// Platform keys: 'cm' = CS.MONEY, 'buff' = Buff.
const platformLabel = {'cm': 'CS.MONEY', 'buff': 'Buff'};
