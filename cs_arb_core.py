# -*- coding: utf-8 -*-
"""CS2 飾品比價核心邏輯（無 UI，僅標準庫）。

只讀公開價格，不登入、不買賣。
- 一律以新台幣（TWD）顯示。Steam 直接取 TWD 價（priceoverview currency=30）；
  Buff / CS.MONEY 為美元，以即時匯率換算並加計海外刷卡手續費。
- 買入價：CS.MONEY（公開頁面）、Buff（匿名前 100 筆，或使用者自己的 Cookie）
- Steam：market/priceoverview（精確到每個磨損），失敗時才退回 market/actions Search（只有 USD，換算後估算）
- 折數 = 買入價(TWD) ÷ Steam 實拿(TWD) × 100（越低越好），再與「比較基準（直充 Steam 餘額 = 100 折）」比較
"""
import csv
import datetime
import gzip
import html
import json
import os
import re
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

APP_NAME = "CS比價工具"
BROWSER_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")
# Steam 對瀏覽器 UA 的 /market/ 頁面較容易回 429，實測用中性 UA 較穩
STEAM_UA = "CS-Arb/1.0 (public price viewer)"

BUFF_ANON_CAP = 100          # 匿名：page_num * page_size <= 100
CM_COUNT_CAP = 60            # CS.MONEY 單頁最多顯示 60 件

DEFAULT_CONFIG = {
    "cookie": "",
    "mode": "list",              # list=清單模式, buff=Buff 登入模式
    "direct_discount": 100.0,    # 比較基準折數（直充 Steam 餘額 = 100 折；若能用折扣買到餘額就填該折數）
    "config_version": 2,         # 2 = 比較基準預設 100（舊預設 85 只遷移一次）
    "currency": "TWD",           # 設定檔幣別標記（舊版為 USD、無此欄）
    "min_price": 15.0,           # 買入價下限 TWD
    "max_price": 15000.0,        # 買入價上限 TWD
    "fx_rate": 32.0,             # USD→TWD 匯率（自動抓取失敗時的後備值）
    "fx_auto": True,             # True=每次開始時自動抓匯率；False=用上面的手動值
    "steam_fee_pct": 5.0,        # Steam 平台手續費 %（賣家實拿的百分比，至少 0.01）
    "cs2_fee_pct": 10.0,         # CS2 遊戲方手續費 %（賣家實拿的百分比，至少 0.01）
    "card_fee": 3.0,             # 銀行海外刷卡手續費 %（只在儲值方式為「刷卡」時，複利加在實際刷卡金額上）
    "deposit_usd": 100.0,        # 每次儲值金額 USD（固定手續費攤到每筆儲值上）
    "cm_method": "card",         # CS.MONEY 儲值方式：card=刷卡, crypto=加密貨幣
    "cm_card_pct": 3.0,          # CS.MONEY 刷卡儲值：3% + US$0.30
    "cm_card_fixed": 0.30,
    "cm_crypto_pct": 0.0,        # CS.MONEY 加密貨幣儲值：0%
    "buff_method": "card",       # Buff.market 儲值方式
    "buff_card_pct": 3.5,        # Buff 刷卡儲值：3.5% + US$0.15
    "buff_card_fixed": 0.15,
    "buff_crypto_pct": 0.0,      # Buff 加密貨幣儲值：截圖未顯示手續費，預設 0%，可自行修改
    "min_listings": 1,           # 最少在售數
    "buff_pages": 5,             # Buff 登入模式掃幾頁
    "max_items": 100,            # Buff 登入模式最多查幾件（Steam 查詢很慢）
    "steam_interval": 3.0,       # Steam 每次請求間隔（秒）
    "use_csmoney": True,
    "use_buff": True,
    "output_dir": "",            # 空 = exe 旁邊的 output
    "names_text": "",
}

WEARS = ("Factory New", "Minimal Wear", "Field-Tested", "Well-Worn", "Battle-Scarred")


class Cancelled(Exception):
    pass


class BuffAuthError(Exception):
    pass


class RateLimited(Exception):
    pass


# ---------- 路徑 / 設定 ----------
def app_dir():
    """exe 所在資料夾（打包後）或原始碼資料夾。"""
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


def resource_path(name):
    base = getattr(sys, "_MEIPASS", None)
    if base and os.path.exists(os.path.join(base, name)):
        return os.path.join(base, name)
    return os.path.join(app_dir(), name)


def config_path():
    return os.path.join(app_dir(), "config.json")


def load_config():
    cfg = dict(DEFAULT_CONFIG)
    try:
        with open(config_path(), encoding="utf-8") as f:
            data = json.load(f)
        for k in cfg:
            if k in data:
                cfg[k] = data[k]
        if data.get("currency") != "TWD":
            # 舊版（USD）設定：價格區間不能沿用，上限 ≤ 500 視為 USD 值，重設為台幣預設
            try:
                old_max = float(data.get("max_price", 0))
            except (TypeError, ValueError):
                old_max = 0.0
            if old_max <= 500:
                cfg["min_price"] = DEFAULT_CONFIG["min_price"]
                cfg["max_price"] = DEFAULT_CONFIG["max_price"]
            cfg["currency"] = "TWD"
        if int(data.get("config_version") or 1) < 2:
            # 一次性遷移：舊預設 85（直購折扣）-> 新預設 100（直充原價）；其他值保留
            try:
                if float(data.get("direct_discount", 85.0)) == 85.0:
                    cfg["direct_discount"] = 100.0
            except (TypeError, ValueError):
                cfg["direct_discount"] = 100.0
        cfg["config_version"] = DEFAULT_CONFIG["config_version"]
        if cfg.get("card_fee") == 1.5:      # 舊預設 1.5 -> 新預設 3（信用卡海外手續費）
            cfg["card_fee"] = 3.0
    except (OSError, ValueError):
        pass
    return cfg


def save_config(cfg):
    data = {k: cfg.get(k, v) for k, v in DEFAULT_CONFIG.items()}
    with open(config_path(), "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def output_dir(cfg):
    d = (cfg.get("output_dir") or "").strip()
    if not d:
        return os.path.join(app_dir(), "output")
    return d if os.path.isabs(d) else os.path.join(app_dir(), d)


def rel_path(p):
    """程式資料夾內的路徑 -> 相對路徑顯示（避免在畫面／記錄露出使用者的完整路徑）；其他路徑原樣。"""
    try:
        base = os.path.normcase(os.path.abspath(app_dir()))
        ap = os.path.normcase(os.path.abspath(p))
        if os.path.commonpath([ap, base]) == base:
            return os.path.relpath(os.path.abspath(p), app_dir())
    except ValueError:
        pass
    return p


def parse_names(text):
    """多行文字 -> 去重後的 market_hash_name 清單（# 開頭為註解）。"""
    seen, out = set(), []
    for line in (text or "").splitlines():
        s = line.strip().lstrip("\ufeff")
        if not s or s.startswith("#"):
            continue
        if s not in seen:
            seen.add(s)
            out.append(s)
    return out


# ---------- HTTP ----------
def http_get(url, headers=None, timeout=30, retries=3):
    """一般請求：網路錯誤 / 5xx 重試；429 與其他 4xx 直接拋出。"""
    h = {"User-Agent": BROWSER_UA, "Accept-Encoding": "gzip", "Accept-Language": "en-US,en;q=0.9"}
    if headers:
        h.update(headers)
    delay = 2.0
    last = None
    for _ in range(retries):
        try:
            req = urllib.request.Request(url, headers=h)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                data = r.read()
                if r.headers.get("Content-Encoding") == "gzip":
                    data = gzip.decompress(data)
                return data.decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            last = e
            if e.code == 429:
                raise RateLimited(url)
            if e.code >= 500:
                time.sleep(delay)
                delay *= 2
                continue
            raise
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            last = e
            time.sleep(delay)
            delay *= 2
    raise last


def sleep_c(sec, cancel):
    """可被取消的 sleep。"""
    if cancel is not None:
        if cancel.wait(sec):
            raise Cancelled()
    else:
        time.sleep(sec)


# ---------- 金額 ----------
def to_cents(x):
    return int(round(float(x) * 100))


def parse_money(s):
    """'$3.36' / 'US$ 1,234.50' / '3,36€' -> 3.36（以最後一個小數點/逗號為小數點）。"""
    m = re.search(r"\d[\d.,\s]*", s or "")
    if not m:
        return None
    t = m.group(0).strip().replace(" ", "")
    if "," in t and "." in t:
        if t.rfind(",") > t.rfind("."):
            t = t.replace(".", "").replace(",", ".")
        else:
            t = t.replace(",", "")
    elif "," in t:
        # 只有逗號：後面剛好 1-2 位視為小數點，否則視為千分位
        tail = t.split(",")[-1]
        t = t.replace(",", ".") if len(tail) in (1, 2) else t.replace(",", "")
    try:
        return float(t)
    except ValueError:
        return None


def parse_twd(s):
    """'NT$ 1,234' / 'NT$ 1,234.00' / 'NT$ 112.84' -> float。逗號一律視為千分位。"""
    m = re.search(r"\d[\d.,\s]*", s or "")
    if not m:
        return None
    t = m.group(0).strip().replace(" ", "").replace(",", "").rstrip(".")
    try:
        return float(t)
    except ValueError:
        return None


FX_SOURCES = (
    ("open.er-api.com", "https://open.er-api.com/v6/latest/USD",
     lambda d: d["rates"]["TWD"] if d.get("result") == "success" else None),
    ("fawazahmed0 currency-api", "https://cdn.jsdelivr.net/npm/@fawazahmed0/currency-api@latest/v1/currencies/usd.json",
     lambda d: d["usd"]["twd"]),
    ("fawazahmed0 (pages.dev)", "https://latest.currency-api.pages.dev/v1/currencies/usd.json",
     lambda d: d["usd"]["twd"]),
)


def fetch_fx_rate(log=print):
    """抓 USD→TWD 即時匯率。回傳 (rate, source)；全部失敗回傳 (None, '')。"""
    for name, url, pick in FX_SOURCES:
        try:
            d = json.loads(http_get(url, timeout=10, retries=1))
            rate = float(pick(d))
            if 10 < rate < 100:
                return rate, name
        except Exception as e:  # noqa
            log(f"[匯率] {name} 失敗: {e}")
    return None, ""


def resolve_fx(cfg, log=print):
    """決定本次使用的匯率。回傳 (rate, 說明)。自動模式失敗時退回設定檔儲存值。"""
    saved = float(cfg.get("fx_rate") or DEFAULT_CONFIG["fx_rate"])
    if cfg.get("fx_auto", True):
        rate, src = fetch_fx_rate(log)
        if rate:
            return rate, f"{src} 即時"
        log(f"[匯率] 自動取得失敗，改用已儲存的 {saved:g}")
        return saved, "已儲存值（自動取得失敗）"
    return saved, "手動輸入"


PLATFORM_LABEL = {"cm": "CS.MONEY", "buff": "Buff"}


def cost_multiplier(cfg, plat):
    """儲值成本倍率（USD 價 × 匯率 × 此倍率 = 實際花費 TWD）。plat = 'cm' | 'buff'。
    刷卡：(1 + 平台% /100 + 固定費 USD / 每次儲值金額) × (1 + 銀行海外刷卡費 % /100)；固定費攤在每次儲值上，
          銀行刷卡費複利加在「實際刷卡金額」上。
    加密貨幣：1 + 加密貨幣儲值費 % /100（不含銀行刷卡費）。"""
    f = lambda k, d=0.0: float(cfg.get(k) if cfg.get(k) not in (None, "") else d)
    if cfg.get(f"{plat}_method", "card") == "crypto":
        return 1 + f(f"{plat}_crypto_pct") / 100
    dep = f("deposit_usd", 100.0)
    if dep <= 0:
        dep = 100.0
    eff = f(f"{plat}_card_pct") / 100 + f(f"{plat}_card_fixed") / dep
    return (1 + eff) * (1 + f("card_fee") / 100)


def buy_twd(usd, cfg, plat):
    """平台美元價 -> 含儲值手續費的台幣買入成本。"""
    if usd is None:
        return None
    return usd * float(cfg["_fx_rate"]) * cost_multiplier(cfg, plat)


def usd_to_twd(usd, cfg, plat="cm"):
    return buy_twd(usd, cfg, plat)


def fee_assumptions(cfg):
    """本次使用的費用假設（一行文字，放進 HTML / CSV 表頭與記錄）。"""
    dep = float(cfg.get("deposit_usd") or 100.0)
    parts = []
    for plat in ("cm", "buff"):
        label = PLATFORM_LABEL[plat]
        if cfg.get(f"{plat}_method", "card") == "crypto":
            parts.append(f"{label}：加密貨幣儲值 {float(cfg.get(plat + '_crypto_pct') or 0):g}%"
                         f"（成本倍率 {cost_multiplier(cfg, plat):.4f}）")
        else:
            parts.append(f"{label}：刷卡 {float(cfg.get(plat + '_card_pct') or 0):g}% + "
                         f"US${float(cfg.get(plat + '_card_fixed') or 0):g}／次（以每次儲值 US${dep:g} 攤算），"
                         f"再加銀行海外刷卡費 {float(cfg.get('card_fee') or 0):g}%"
                         f"（成本倍率 {cost_multiplier(cfg, plat):.4f}）")
    parts.append(f"Steam 賣出：Steam {float(cfg.get('steam_fee_pct', 5.0)):g}% + CS2 {float(cfg.get('cs2_fee_pct', 10.0)):g}%")
    return "；".join(parts)


def selfcheck():
    """內建驗算：CS.MONEY 刷卡、儲值 US$100 -> 1.033 × 1.03 ≈ 1.06399。失敗時拋出 AssertionError。"""
    c = dict(DEFAULT_CONFIG)
    m = cost_multiplier(c, "cm")
    assert abs(m - 1.033 * 1.03) < 1e-9 and abs(m - 1.06399) < 5e-6, m
    mb = cost_multiplier(c, "buff")                      # Buff 刷卡：(1+0.035+0.0015) × 1.03
    assert abs(mb - 1.0365 * 1.03) < 1e-9, mb
    c["cm_method"] = "crypto"
    assert abs(cost_multiplier(c, "cm") - 1.0) < 1e-12
    c["cm_method"], c["cm_crypto_pct"] = "crypto", 2.0   # 加密貨幣不含刷卡費
    assert abs(cost_multiplier(c, "cm") - 1.02) < 1e-12
    c = dict(DEFAULT_CONFIG, _fx_rate=32.0)              # US$10 -> NT$
    assert abs(buy_twd(10, c, "cm") - 10 * 32.0 * 1.033 * 1.03) < 1e-9
    # Steam 賣出：預設 5% + 10%；最大實拿 s 滿足 s + 兩項手續費 <= 買家價，且 s+1 不滿足
    for buyer in (3, 14, 115, 11500, 123456):
        for sp, cp in ((5.0, 10.0), (3.0, 10.0), (0.0, 0.0)):
            s = steam_net_cents(buyer, sp, cp)
            a, b = steam_fees_cents(s, sp, cp)
            assert s + a + b <= buyer or s == 0, (buyer, sp, cp, s)
            a, b = steam_fees_cents(s + 1, sp, cp)
            assert s + 1 + a + b > buyer, (buyer, sp, cp, s)
    assert steam_net_cents(11500) == 10000 and steam_net_cents(11500, 3, 10) == 10178
    return True


def _pct_cents(net_cents, pct):
    """net × pct%，無條件捨去（以 0.01 元為單位，用 Decimal 避免浮點誤差），至少 1 分。"""
    from decimal import Decimal
    return max(1, int(Decimal(int(net_cents)) * Decimal(str(pct)) / 100))


def steam_fees_cents(net_cents, steam_pct=5.0, cs2_pct=10.0):
    """賣家實拿 -> (Steam 手續費, CS2 手續費)，各至少 1 分、無條件捨去。預設 Steam 5% + CS2 10%。"""
    return _pct_cents(net_cents, steam_pct), _pct_cents(net_cents, cs2_pct)


def steam_net_cents(buyer_cents, steam_pct=5.0, cs2_pct=10.0):
    """買家價(分) -> 賣家實拿(分)：找最大 s 使 s + 兩項手續費 <= buyer。"""
    s = int(buyer_cents)
    while s > 0:
        a, b = steam_fees_cents(s, steam_pct, cs2_pct)
        if s + a + b <= buyer_cents:
            return s
        s -= 1
    return 0


# ---------- Steam ----------
def steam_listing_url(name):
    return "https://steamcommunity.com/market/listings/730/" + urllib.parse.quote(name)


def _steam_json(url, cancel, interval, log, max_retry=3):
    """Steam 請求：429 指數退避。回傳 (status, dict|None)。"""
    delay = max(10.0, interval * 3)
    for attempt in range(max_retry + 1):
        try:
            txt = http_get(url, headers={"User-Agent": STEAM_UA, "Accept": "application/json"}, retries=2)
            return json.loads(txt)
        except RateLimited:
            if attempt >= max_retry:
                raise
            log(f"  [steam] 被限流 (429)，等待 {delay:.0f} 秒後重試（{attempt + 1}/{max_retry}）")
            sleep_c(delay, cancel)
            delay *= 2


def steam_priceoverview(name, cancel, interval, log):
    url = ("https://steamcommunity.com/market/priceoverview/?appid=730&currency=30&market_hash_name="
           + urllib.parse.quote(name))
    d = _steam_json(url, cancel, interval, log)
    if not d or not d.get("success"):
        return None
    buyer = parse_twd(d.get("lowest_price"))
    if not buyer:
        return None
    vol = d.get("volume")
    try:
        vol = int(str(vol).replace(",", "")) if vol is not None else None
    except ValueError:
        vol = None
    return {"buyer": buyer, "volume": vol, "median": parse_twd(d.get("median_price")),
            "src": "priceoverview"}


def steam_search_fallback(name, cancel, interval, log, fx=None):
    """market/actions Search（只回 USD，實測 eCurrency 參數無效，以匯率換算成 TWD，屬估算）。Steam 會把同款不同磨損合併成一組(bucket)，只回傳一件代表，
    價格可能是別的磨損，所以只接受『沒有磨損後綴』的物品（箱子、鑰匙、貼紙等）且 strHash 完全相同。"""
    if re.search(r"\((%s)\)\s*$" % "|".join(WEARS), name):
        return None
    params = {"appid": 730, "strQuery": name, "start": 0, "count": 10, "filters": {},
              "price": {"eCurrency": 1}, "accessoryFilters": {}}
    url = ("https://steamcommunity.com/market/actions?q=Search&qp="
           + urllib.parse.quote(json.dumps([params], separators=(",", ":"))))
    txt = http_get(url, headers={"User-Agent": STEAM_UA, "x-valve-request-type": "queryAction"}, retries=2)
    data = json.loads(txt).get("data") or {}
    for r in data.get("results", []):
        if r.get("strHash") == name and r.get("eCurrency", 1) == 1 and fx:
            buyer = parse_money(r.get("strMinSellSubtotal"))
            if buyer:
                return {"buyer": float(round(buyer * fx)), "volume": None, "median": None,
                        "listings": r.get("cSellOrders"), "src": "search"}
    return None


def get_steam_price(name, cancel, interval, log, fx=None, steam_pct=5.0, cs2_pct=10.0):
    """回傳 dict(buyer, net, volume, src) 或 None。"""
    info = None
    try:
        info = steam_priceoverview(name, cancel, interval, log)
    except RateLimited:
        log("  [steam] priceoverview 持續 429")
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as e:
        log(f"  [steam] priceoverview 失敗: {e}")
    if info is None:
        try:
            info = steam_search_fallback(name, cancel, interval, log, fx)
        except RateLimited:
            pass
        except (urllib.error.URLError, TimeoutError, OSError, ValueError) as e:
            log(f"  [steam] search 後備失敗: {e}")
    if info is None:
        return None
    # 以 0.01 TWD 為單位套用 Steam 公式（與 priceoverview 的 median 有小數一致）
    info["net"] = steam_net_cents(to_cents(info["buyer"]), steam_pct, cs2_pct) / 100
    return info


# ---------- CS.MONEY ----------
def cm_url(name):
    return ("https://cs.money/market/buy/?search=" + urllib.parse.quote(name)
            + "&sort=price&order=asc")


def query_csmoney(name):
    page = http_get(cm_url(name))
    m = re.search(r'>(\{"inventory".*?)</script>', page, re.S)
    if not m:
        return None, 0
    inv = json.loads(m.group(1))["inventory"]["items"]
    # Bot listings with priceCoefficient != 1 (e.g. 0.84) are ~16% cheaper but are not
    # shown/buyable in the normal buy view; only count coefficient-1 listings.
    def _k1(i):
        k = i.get("pricing", {}).get("priceCoefficient")
        return k is None or abs(k - 1) < 1e-6
    prices = [i["pricing"]["computed"] for i in inv
              if (i.get("asset", {}).get("names", {}).get("full")) == name
              and i.get("pricing", {}).get("computed")
              and _k1(i)]
    if not prices:
        return None, 0
    return min(prices), len(prices)


# ---------- Buff ----------
def _buff_fetch(page, page_size, cookie, extra=None):
    q = {"game": "csgo", "page_num": page, "page_size": page_size}
    if extra:
        q.update(extra)
    url = "https://api.buff.market/api/market/goods?" + urllib.parse.urlencode(q)
    headers = {"Cookie": cookie} if cookie else None
    d = json.loads(http_get(url, headers=headers))
    code = d.get("code")
    if code != "OK":
        if code in ("Login Required", "Login required") or "login" in str(code).lower():
            raise BuffAuthError(str(code))
        raise ValueError(f"Buff 回應 {code}")
    return d["data"]


def _buff_items(data):
    out = []
    for it in data.get("items", []):
        try:
            price = float(it.get("sell_min_price") or 0)
            num = int(it.get("sell_num") or 0)
            if price > 0 and it.get("market_hash_name"):
                out.append({"name": it["market_hash_name"], "price": price, "num": num,
                            "id": it.get("id")})
        except (TypeError, ValueError):
            continue
    return out


def buff_anonymous_top(log, cancel=None):
    """匿名只能取前 100 筆（2 頁 x 50）。回傳 {name: item}。"""
    res = {}
    for p in (1, 2):
        try:
            data = _buff_fetch(p, BUFF_ANON_CAP // 2, None)
        except Exception as e:
            log(f"[buff] 匿名第 {p} 頁失敗: {e}")
            break
        for it in _buff_items(data):
            res.setdefault(it["name"], it)
        sleep_c(0.5, cancel)
    log(f"[buff] 匿名熱門 {len(res)} 件")
    return res


def buff_login_scan(cookie, cfg, log, cancel):
    """登入模式：依在售數排序掃描多頁，套用價格區間。（未經登入帳號實測）"""
    cookie = cookie.strip()
    items, seen = [], set()
    pages = max(1, int(cfg["buff_pages"]))
    size = 50
    for p in range(1, pages + 1):
        if cancel.is_set():
            raise Cancelled()
        extra = {"sort_by": "sell_num.desc"}
        # Buff 的價格參數是美元；使用者的區間是台幣買入價（含刷卡費），反推成 USD
        k = float(cfg["_fx_rate"]) * cost_multiplier(cfg, "buff")
        if cfg["min_price"] and float(cfg["min_price"]) > 0:
            extra["min_price"] = round(float(cfg["min_price"]) / k, 2)
        if cfg["max_price"] and float(cfg["max_price"]) > 0:
            extra["max_price"] = round(float(cfg["max_price"]) / k, 2)
        data = _buff_fetch(p, size, cookie, extra)
        got = _buff_items(data)
        for it in got:
            if it["name"] not in seen:
                seen.add(it["name"])
                items.append(it)
        total_page = int(data.get("total_page") or pages)
        log(f"[buff] 第 {p}/{min(pages, total_page)} 頁，累計 {len(items)} 件")
        if p >= total_page or not got:
            break
        sleep_c(1.0, cancel)
    return items


# ---------- 計算 ----------
def finalize(r, direct):
    """依 Steam 實拿計算各平台折數、最佳平台、比直充省 %。direct = 比較基準折數（直充 = 100）。"""
    net = r.get("steam_net")
    for key in ("buff", "cm"):
        p = r.get(f"{key}_price")
        r[f"{key}_disc"] = (p / net * 100) if (p and net and net > 0) else None
    cands = [(r[f"{k}_disc"], n) for k, n in (("buff", "Buff"), ("cm", "CS.MONEY"))
             if r.get(f"{k}_disc") is not None]
    if cands:
        r["best_disc"], r["best"] = min(cands)
        r["best_price"] = r["buff_price"] if r["best"] == "Buff" else r["cm_price"]
        r["save_pct"] = (direct - r["best_disc"]) / direct * 100 if direct else None
        r["verdict"] = "good" if r["best_disc"] < direct else "bad"
    else:
        r["best_disc"] = r["best"] = r["save_pct"] = r["best_price"] = None
        r["verdict"] = ""
    return r


def sort_rows(rows):
    rows.sort(key=lambda r: (r["best_disc"] is None, r["best_disc"] or 0, r["name"]))


# ---------- 主流程 ----------
def run_scan(cfg, names, log=print, progress=None, cancel=None):
    """執行一次掃描。names=None 且 cfg['mode']=='buff' 且有 cookie => Buff 登入模式。
    回傳 rows（已排序）。progress(done, total, text)。"""
    cancel = cancel or threading.Event()
    progress = progress or (lambda *a: None)
    if "_fx_rate" not in cfg:
        rate, src = resolve_fx(cfg, log)
        cfg["_fx_rate"], cfg["_fx_src"] = rate, src
    fx = float(cfg["_fx_rate"])
    log(f"[匯率] 1 USD = {fx:.4f} TWD（{cfg.get('_fx_src', '')}）")
    log("[費用] " + fee_assumptions(cfg))
    direct = float(cfg["direct_discount"])
    lo, hi = float(cfg["min_price"]), float(cfg["max_price"])
    min_l = int(cfg["min_listings"])
    interval = max(1.0, float(cfg["steam_interval"]))
    steam_pct, cs2_pct = float(cfg.get("steam_fee_pct", 5.0)), float(cfg.get("cs2_fee_pct", 10.0))
    use_buff, use_cm = bool(cfg["use_buff"]), bool(cfg["use_csmoney"])
    cookie = (cfg.get("cookie") or "").strip()
    login_mode = cfg.get("mode") == "buff" and bool(cookie)

    import cs_names
    db = cs_names.get_db()
    if not db.ready:
        db.load_cache()
    buff_map = {}
    if login_mode:
        log("[模式] Buff 登入模式")
        scanned = buff_login_scan(cookie, cfg, log, cancel)
        scanned.sort(key=lambda it: -it["num"])
        scanned = scanned[:max(1, int(cfg["max_items"]))]
        buff_map = {it["name"]: it for it in scanned}
        names = [it["name"] for it in scanned]
        use_buff = True
    else:
        log("[模式] 清單模式")
        names = cs_names.resolve_inputs(list(names or []), log, db)
        if use_buff and names:
            buff_map = buff_anonymous_top(log, cancel)
    if not names:
        log("沒有要查詢的飾品")
        return []

    total = len(names)
    rows = []
    steam_fails = 0
    steam_dead = False
    for i, name in enumerate(names, 1):
        if cancel.is_set():
            raise Cancelled()
        progress(i - 1, total, name)
        r = {"name": name, "zh": db.zh(name), "img": db.img_base(name), "buff_price": None, "buff_num": None, "buff_id": None,
             "buff_usd": None, "cm_usd": None, "cm_price": None, "cm_num": None, "steam_buyer": None, "steam_net": None,
             "steam_volume": None, "steam_src": "", "note": ""}

        b = buff_map.get(name) if use_buff else None
        if b:
            r["buff_usd"], r["buff_num"], r["buff_id"] = b["price"], b["num"], b["id"]
            r["buff_price"] = buy_twd(b["price"], cfg, "buff")

        if use_cm:
            try:
                p, c = query_csmoney(name)
                r["cm_usd"], r["cm_num"] = p, c
                r["cm_price"] = buy_twd(p, cfg, "cm")
            except RateLimited:
                log("  [cs.money] 429 限流")
            except Exception as e:
                log(f"  [cs.money] {name} 失敗: {e}")
            sleep_c(1.5, cancel)

        # 價格區間 / 最少在售數：套在買入價
        if r["buff_price"] is not None and not (lo <= r["buff_price"] <= hi and (r["buff_num"] or 0) >= min_l):
            r["buff_price"] = r["buff_usd"] = None
        if r["cm_price"] is not None and not (lo <= r["cm_price"] <= hi and (r["cm_num"] or 0) >= min_l):
            r["cm_price"] = r["cm_usd"] = None

        if r["buff_price"] is None and r["cm_price"] is None:
            log(f"[{i}/{total}] {db.display(name)}: 無符合條件的買入價，略過 Steam 查詢")
            continue

        if steam_dead:
            r["steam_src"] = "取得失敗"
        else:
            st = get_steam_price(name, cancel, interval, log, fx, steam_pct, cs2_pct)
            if st:
                steam_fails = 0
                r["steam_buyer"], r["steam_net"] = st["buyer"], st["net"]
                r["steam_volume"], r["steam_src"] = st.get("volume"), st["src"]
            else:
                steam_fails += 1
                r["steam_src"] = "取得失敗"
                if steam_fails >= 5:
                    steam_dead = True
                    log("[steam] 連續 5 件失敗（可能被限流），後續不再查 Steam；稍後再試")
            sleep_c(interval, cancel)

        finalize(r, direct)
        rows.append(r)
        log(f"[{i}/{total}] {db.display(name)}: Buff={_twd(r['buff_price'])} CS.M={_twd(r['cm_price'])} "
            f"Steam買家={_twd(r['steam_buyer'])} 實拿={_twd(r['steam_net'])} "
            f"折數={_f(r['best_disc'], 2)} {r['best'] or ''}")
    progress(total, total, "完成")
    sort_rows(rows)
    return rows


# ---------- 輸出 ----------
HEAD = ["飾品", "英文名稱", "最佳折數", "比直充省 %", "最佳平台", "最低買入 (NT$)", "Steam 實拿 (NT$)", "Steam 24h 量",
        "CS.MONEY (NT$)", "CS.MONEY 在售", "CS.MONEY 折數", "Buff (NT$)", "Buff 在售", "Buff 折數",
        "Steam 買家價 (NT$)", "Steam 來源", "CS.MONEY (USD)", "Buff (USD)"]


def _f(v, nd=2):
    return "" if v is None else (f"{v:.{nd}f}" if isinstance(v, float) else str(v))


def _twd(v):
    """台幣：整數 + 千分位。"""
    return "" if v is None else f"{int(round(v)):,}"


def display_name(r):
    return r.get("zh") or r["name"]


def row_vals(r):
    cmn = r["cm_num"]
    cmn_s = "" if cmn is None else (f"{cmn}+" if cmn >= CM_COUNT_CAP else str(cmn))
    vol = r["steam_volume"]
    return [display_name(r), r["name"], _f(r["best_disc"], 2), _f(r["save_pct"], 2), r["best"] or "",
            _twd(r.get("best_price")), _twd(r["steam_net"]), "" if vol is None else f"{vol:,}",
            _twd(r["cm_price"]), cmn_s, _f(r["cm_disc"], 2),
            _twd(r["buff_price"]), _f(r["buff_num"]), _f(r["buff_disc"], 2),
            _twd(r["steam_buyer"]), r["steam_src"],
            _f(r.get("cm_usd"), 2), _f(r.get("buff_usd"), 2)]


def write_csv(rows, path, cfg=None):
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        if cfg:
            fx = cfg.get("_fx_rate")
            w.writerow([("匯率 1 USD = %.4f TWD（%s）；" % (fx, cfg.get("_fx_src", "")) if fx else "")
                        + "費用假設：" + fee_assumptions(cfg)])
        w.writerow(HEAD + ["Steam 連結", "CS.MONEY 連結"])
        for r in rows:
            w.writerow(row_vals(r) + [steam_listing_url(r["name"]), cm_url(r["name"])])


def img_html_url(r, px=96):
    base = r.get("img")
    if not base:
        return ""
    if not base.startswith("http"):
        base = "https://community.akamai.steamstatic.com/economy/image/" + base
    return base + f"/{px}fx{px}f" if "steamstatic.com/economy/image/" in base else base


def write_html(rows, path, ts, direct, cfg=None):
    cfg = cfg or {}
    fx, fx_src = cfg.get("_fx_rate"), cfg.get("_fx_src", "")
    th = "<th>圖</th>" + "".join(f'<th onclick="sortBy({i + 1})">{html.escape(h)}</th>'
                                for i, h in enumerate(HEAD)) + "<th>連結</th>"
    body = []
    for r in rows:
        v = row_vals(r)
        cls = {"good": ' class="good"', "bad": ' class="bad"'}.get(r["verdict"], "")
        tds = "".join(f"<td>{html.escape(str(x))}</td>" for x in v)
        links = (f'<a href="{html.escape(steam_listing_url(r["name"]))}" target="_blank">Steam</a> '
                 f'<a href="{html.escape(cm_url(r["name"]))}" target="_blank">CS.MONEY</a>')
        if r.get("buff_id"):
            links += f' <a href="https://buff.market/market/goods/{r["buff_id"]}" target="_blank">Buff</a>'
        u = img_html_url(r)
        img = f'<img src="{html.escape(u)}" loading="lazy" alt="">' if u else ""
        search = html.escape((display_name(r) + " " + r["name"]).lower(), quote=True)
        body.append(f'<tr{cls} data-s="{search}" data-good="{1 if r["verdict"] == "good" else 0}" '
                    f'data-p="{html.escape(r["best"] or "")}"><td class="im">{img}</td>{tds}<td>{links}</td></tr>')
    fx_line = (f"本次匯率：1 USD = {fx:.4f} TWD（{html.escape(fx_src)}）；" if fx else "")
    fee_line = html.escape(fee_assumptions(cfg)) if cfg else ""
    steam_pct = float((cfg or {}).get("steam_fee_pct", 5.0))
    cs2_pct = float((cfg or {}).get("cs2_fee_pct", 10.0))
    doc = f"""<!DOCTYPE html><html lang="zh-Hant"><head><meta charset="utf-8">
<title>CS2 比價報告 {ts}</title><style>
body{{font-family:'Microsoft JhengHei',sans-serif;margin:16px}}table{{border-collapse:collapse;font-size:13px}}
th,td{{border:1px solid #ccc;padding:4px 8px;white-space:nowrap}}th{{cursor:pointer;background:#eee;position:sticky;top:0}}
td.im{{padding:2px 4px;text-align:center}}td.im img{{height:40px;width:auto;vertical-align:middle}}
tr.good{{background:#c8f7c5}}tr.bad{{background:#eee;color:#777}}.note{{color:#444;font-size:13px;line-height:1.7;margin-bottom:10px}}
.bar{{margin:8px 0 10px;font-size:14px}}.bar>*{{margin-right:14px;vertical-align:middle}}.bar input[type=text]{{padding:3px 6px;width:220px}}</style></head><body>
<h2>CS2 比價報告（{ts}）</h2><div class="note">
・價格單位皆為新台幣（NT$）。Steam 價格直接取自 Steam 台幣市集；Buff / CS.MONEY 為美元，已換算成台幣。<br>
・{fx_line}<b>費用假設：</b>{fee_line}。買入價 = USD × 匯率 × 儲值成本倍率。原始美元價見最後兩欄。<br>
・Steam 實拿 = 賣家在 Steam 市集賣出、扣除手續費（Steam {steam_pct:g}% + CS2 {cs2_pct:g}%，可在設定調整）後實際收到的餘額；Steam 買家價為目前最低掛單價。<br>
・折數 = 買入價 ÷ Steam 實拿 × 100，越低越好。目前設定的比較基準（直充 Steam 餘額 = 100 折）為 {direct:g} 折：
最佳折數低於它以<b>綠底</b>標示（比直充划算），高於它以灰底標示（不如直充）。比直充省 % = (比較基準 − 最佳折數) ÷ 比較基準 × 100。<br>
・買入的飾品有交易保護／冷卻期，無法立刻上架出售。<br>
・Steam 餘額無法提領。<br>
・價格隨時變動，僅供參考，<b>不構成投資建議</b>。CS.MONEY 在售數最多顯示 {CM_COUNT_CAP}（{CM_COUNT_CAP}+）。</div>
<div class="bar"><label><input type="checkbox" id="fg" onchange="applyF()"> 只顯示比直充划算</label>
<input type="text" id="fq" placeholder="搜尋中文或英文名稱" oninput="applyF()">
<label>最佳平台 <select id="fp" onchange="applyF()"><option value="">全部</option><option>CS.MONEY</option><option>Buff</option></select></label>
<span id="fc"></span></div>
<table id="t"><thead><tr>{th}</tr></thead><tbody>{''.join(body)}</tbody></table>
<script>
var dir={{}};
function num(x){{return parseFloat(String(x).replace(/,/g,''));}}
function applyF(){{var g=document.getElementById('fg').checked,q=document.getElementById('fq').value.trim().toLowerCase(),
p=document.getElementById('fp').value,rows=document.querySelectorAll('#t tbody tr'),n=0;
rows.forEach(function(r){{var ok=(!g||r.dataset.good==='1')&&(!p||r.dataset.p===p)&&(!q||r.dataset.s.indexOf(q)>=0);
r.style.display=ok?'':'none';if(ok)n++;}});
document.getElementById('fc').textContent='顯示 '+n+' / 共 '+rows.length+' 件';}}
function sortBy(c){{var tb=document.querySelector('#t tbody');var rows=[].slice.call(tb.rows);
dir[c]=!dir[c];rows.sort(function(a,b){{var x=a.cells[c].innerText,y=b.cells[c].innerText;
var nx=num(x),ny=num(y);var r;
if(x===''&&y!=='')return 1;if(y===''&&x!=='')return -1;
if(!isNaN(nx)&&!isNaN(ny)&&/^[\\d.]/.test(x)&&/^[\\d.]/.test(y))r=nx-ny;else r=x.localeCompare(y);
return dir[c]?r:-r;}});rows.forEach(function(r){{tb.appendChild(r);}});}}
applyF();
</script></body></html>"""
    with open(path, "w", encoding="utf-8") as f:
        f.write(doc)


def write_reports(rows, cfg):
    out = output_dir(cfg)
    os.makedirs(out, exist_ok=True)
    ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    pc = os.path.join(out, f"results_{ts}.csv")
    ph = os.path.join(out, f"results_{ts}.html")
    write_csv(rows, pc, cfg)
    write_html(rows, ph, datetime.datetime.now().strftime("%Y-%m-%d %H:%M"), float(cfg["direct_discount"]), cfg)
    return pc, ph


# ---------- CLI ----------
def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description="CS2 飾品比價（CS.MONEY / Buff vs Steam 實拿）")
    ap.add_argument("--list", help="清單檔 .txt（一行一個 market_hash_name）")
    ap.add_argument("--name", action="append", default=[], help="直接指定名稱，可重複")
    ap.add_argument("--buff-login", action="store_true", help="用 config.json 的 cookie 走 Buff 登入模式")
    ap.add_argument("--discount", type=float, help="比較基準折數（預設 100 = 直接儲值 Steam 餘額原價；若你能用折扣買到餘額，填那個折數，如 85）")
    ap.add_argument("--min-price", type=float, help="買入價下限（台幣）")
    ap.add_argument("--max-price", type=float, help="買入價上限（台幣）")
    ap.add_argument("--fx", type=float, help="手動指定 USD→TWD 匯率（不指定則自動抓取）")
    ap.add_argument("--card-fee", type=float, help="銀行海外刷卡手續費 %%（預設 3，只在儲值方式為刷卡時計入）")
    ap.add_argument("--steam-fee", type=float, help="Steam 平台手續費 %%（預設 5）")
    ap.add_argument("--cs2-fee", type=float, help="CS2 遊戲方手續費 %%（預設 10）")
    ap.add_argument("--deposit", type=float, help="每次儲值金額 USD（預設 100，用來攤算固定手續費）")
    ap.add_argument("--cm-method", choices=("card", "crypto"), help="CS.MONEY 儲值方式（預設 card）")
    ap.add_argument("--buff-method", choices=("card", "crypto"), help="Buff 儲值方式（預設 card）")
    ap.add_argument("--selfcheck", action="store_true", help="執行內建費用公式驗算後結束")
    ap.add_argument("--no-names", action="store_true", help="不下載／不使用中文名稱資料")
    ap.add_argument("--interval", type=float, help="Steam 請求間隔秒數")
    ap.add_argument("--no-csmoney", action="store_true")
    ap.add_argument("--no-buff", action="store_true")
    ap.add_argument("--no-report", action="store_true")
    a = ap.parse_args(argv)
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    if a.selfcheck:
        selfcheck()
        print("selfcheck OK：CS.MONEY 刷卡 / 儲值 US$100 → 倍率 %.6f（1.033 × 1.03）" % cost_multiplier(DEFAULT_CONFIG, "cm"))
        return
    cfg = load_config()
    if a.deposit is not None: cfg["deposit_usd"] = a.deposit
    if a.cm_method: cfg["cm_method"] = a.cm_method
    if a.buff_method: cfg["buff_method"] = a.buff_method
    if a.discount is not None: cfg["direct_discount"] = a.discount
    if a.min_price is not None: cfg["min_price"] = a.min_price
    if a.max_price is not None: cfg["max_price"] = a.max_price
    if a.fx is not None: cfg["fx_rate"], cfg["fx_auto"] = a.fx, False
    if a.card_fee is not None: cfg["card_fee"] = a.card_fee
    if a.steam_fee is not None: cfg["steam_fee_pct"] = a.steam_fee
    if a.cs2_fee is not None: cfg["cs2_fee_pct"] = a.cs2_fee
    if a.interval is not None: cfg["steam_interval"] = a.interval
    if a.no_csmoney: cfg["use_csmoney"] = False
    if a.no_buff: cfg["use_buff"] = False
    cfg["mode"] = "buff" if a.buff_login else "list"
    names = list(a.name)
    if a.list:
        with open(a.list, encoding="utf-8-sig") as f:
            names += parse_names(f.read())
    if not a.no_names:
        import cs_names
        cs_names.ensure(print)
    rows = run_scan(cfg, parse_names("\n".join(names)))
    print(f"\n匯率 1 USD = {cfg['_fx_rate']:.4f} TWD（{cfg['_fx_src']}）\n費用假設：{fee_assumptions(cfg)}")
    print(f"{'飾品':<44}{'CS.M':>8}{'Buff':>8}{'Steam':>8}{'實拿':>8}{'折數':>8} 平台   (NT$)")
    for r in rows:
        print(f"{display_name(r)[:42]:<44}{_twd(r['cm_price']):>8}{_twd(r['buff_price']):>8}"
              f"{_twd(r['steam_buyer']):>8}{_twd(r['steam_net']):>8}{_f(r['best_disc'], 2):>8} {r['best'] or ''}")
    if rows and not a.no_report:
        pc, ph = write_reports(rows, cfg)
        print(f"\nCSV : {rel_path(pc)}\nHTML: {rel_path(ph)}")


if __name__ == "__main__":
    main()
