# -*- coding: utf-8 -*-
"""飾品中文名稱 / 圖片資料庫（資料來源：ByMykel/CSGO-API）。

- 優先使用 zh-TW 語系；該 repo 目前只有 en 與 zh-CN，所以找不到 zh-TW 時改用 zh-CN，
  並以 OpenCC（s2twp，簡轉繁並套用台灣用語）轉成繁體。
- 對照表 market_hash_name -> [中文名, 圖片網址後段] 快取在 data\\names_zh-TW.json，超過 7 天才重抓；
  離線時直接用快取；完全沒資料就退回英文名。
- 查詢 Steam / CS.MONEY 一律使用英文 market_hash_name。
"""
import gzip
import hashlib
import http.client
import json
import os
import queue
import re
import socket
import ssl
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

import cs_arb_core as core
import cs_presets

RAW = "https://raw.githubusercontent.com/ByMykel/CSGO-API/main/public/api/{loc}/{f}.json"
LOCALES = ("zh-TW", "zh-CN")                   # 依序嘗試；zh-CN 會轉成繁體
FILES = ("skins_not_grouped", "crates", "keys", "agents", "patches", "graffiti", "keychains", "stickers")
NEED_EN = {"stickers"}                         # 這些檔案的 zh 記錄沒有 market_hash_name，要用 en 檔同 id 的名稱
CACHE_DAYS = 7
IMG_PREFIX = "https://community.akamai.steamstatic.com/economy/image/"
CJK = re.compile(r"[\u3400-\u9fff\uf900-\ufaff]")
WEAR_RE = re.compile(r"\s*\((Factory New|Minimal Wear|Field-Tested|Well-Worn|Battle-Scarred)\)\s*$")


class _RaceHTTPS(http.client.HTTPSConnection):
    """同時嘗試所有解析到的 IP，取最先連上的。
    （部分網路下 raw.githubusercontent.com 解析出的 IP 只有一個通，逐個等逾時會卡一分鐘以上。）"""

    def connect(self):
        infos = socket.getaddrinfo(self.host, self.port, type=socket.SOCK_STREAM)
        q = queue.Queue()

        def go(addr):
            try:
                sk = socket.create_connection(addr[4][:2], timeout=min(8, self.timeout or 8))
                q.put(sk)
            except OSError as e:
                q.put(e)

        for ai in infos:
            threading.Thread(target=go, args=(ai,), daemon=True).start()
        last, sock = None, None
        for _ in infos:
            r = q.get()
            if isinstance(r, OSError):
                last = r
            elif sock is None:
                sock = r
            else:
                r.close()
        if sock is None:
            raise last or OSError("connect failed")
        self.sock = self._context.wrap_socket(sock, server_hostname=self.host)


class _RaceHandler(urllib.request.HTTPSHandler):
    def https_open(self, req):
        return self.do_open(_RaceHTTPS, req, context=ssl.create_default_context())


_OPENER = urllib.request.build_opener(_RaceHandler)


def http_bytes(url, timeout=60, retries=2, headers=None):
    """下載網址內容（bytes，自動解 gzip）；網路錯誤重試。"""
    h = {"User-Agent": core.BROWSER_UA, "Accept-Encoding": "gzip"}
    h.update(headers or {})
    last = None
    for i in range(retries):
        try:
            with _OPENER.open(urllib.request.Request(url, headers=h), timeout=timeout) as r:
                data = r.read()
                if r.headers.get("Content-Encoding") == "gzip":
                    data = gzip.decompress(data)
                return data
        except urllib.error.HTTPError as e:
            if e.code < 500:
                raise
            last = e
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            last = e
        time.sleep(1.5 * (i + 1))
    raise last


def data_dir():
    d = os.path.join(core.app_dir(), "data")
    os.makedirs(d, exist_ok=True)
    return d


def cache_path():
    return os.path.join(data_dir(), "names_zh-TW.json")


def has_cjk(s):
    return bool(CJK.search(s or ""))


def _norm(s):
    return re.sub(r"[\s\u3000]+", "", s or "").lower()


class NameDB:
    def __init__(self):
        self.items = {}            # hash -> [zh, img_suffix]
        self.ts = 0.0
        self.locale = ""
        self.loading = False
        self._lock = threading.Lock()
        self._index = None         # [(key, hash)] zh 與英文名稱的正規化鍵
        self._exact = {}
        self._cc = None

    # ----- 基本查詢 -----
    @property
    def ready(self):
        return bool(self.items)

    def age_days(self):
        return (time.time() - self.ts) / 86400 if self.ts else None

    def zh(self, h):
        v = self.items.get(h)
        return v[0] if v and v[0] and v[0] != h else None

    def display(self, h):
        return self.zh(h) or h

    def img_base(self, h):
        v = self.items.get(h)
        if not v or not v[1]:
            return None
        return v[1] if v[1].startswith("http") else IMG_PREFIX + v[1]

    @staticmethod
    def sized(base, px):
        """Steam economy 圖可加 /{px}fx{px}f 取得指定大小；其他來源原樣回傳。"""
        if base and base.startswith(IMG_PREFIX):
            return f"{base}/{px}fx{px}f"
        return base

    # ----- 快取 -----
    def load_cache(self):
        try:
            with open(cache_path(), encoding="utf-8") as f:
                d = json.load(f)
            items = d.get("items") or {}
            if items:
                with self._lock:
                    self.items, self.ts = items, float(d.get("ts") or 0)
                    self.locale = d.get("locale", "")
                    self._index = None
                return True
        except (OSError, ValueError):
            pass
        return False

    def stale(self):
        return (not self.ts) or (time.time() - self.ts) > CACHE_DAYS * 86400

    def _converter(self):
        if self._cc is None:
            try:
                from opencc import OpenCC
                self._cc = OpenCC("s2twp").convert
            except Exception:  # noqa  沒裝 opencc 就不轉換
                self._cc = False
        return self._cc

    def to_trad(self, text):
        cc = self._converter()
        return cc(text) if cc else text

    # ----- 下載 / 建立 -----
    def refresh(self, log=print, force=False):
        """下載並重建對照表。回傳 True=已更新。失敗時保留舊快取。"""
        if not force and self.ready and not self.stale():
            return False
        self.loading = True
        try:
            return self._refresh(log)
        finally:
            self.loading = False

    def _fetch(self, loc, f):
        return json.loads(http_bytes(RAW.format(loc=loc, f=f), timeout=180).decode("utf-8"))

    def _refresh(self, log):
        loc = None
        first = None
        for cand in LOCALES:
            try:
                log(f"[名稱] 下載 {cand}/{FILES[0]}.json …")
                first = self._fetch(cand, FILES[0])
                loc = cand
                break
            except Exception as e:  # noqa
                log(f"[名稱] {cand} 不可用（{e}）")
        if loc is None:
            log("[名稱] 無法下載名稱資料，使用現有快取或英文名稱")
            return False
        convert = loc != "zh-TW"
        memo = {}

        def tr(name):
            if not convert:
                return name
            parts = re.split(r"( \| | \()", name)
            out = []
            for p in parts:
                if p in (" | ", " ("):
                    out.append(p)
                else:
                    if p not in memo:
                        memo[p] = self.to_trad(p)
                    out.append(memo[p])
            return "".join(out)

        items = {}

        def take(recs, en=None):
            for i, r in enumerate(recs):
                mh = r.get("market_hash_name")
                if not mh or mh == "None":
                    mh = en[i]["name"] if en is not None else None
                if not mh or mh == "None":
                    continue
                img = r.get("image") or ""
                if img.startswith(IMG_PREFIX):
                    img = img[len(IMG_PREFIX):]
                items[mh] = [tr(r.get("name") or mh), img]

        take(first)
        del first
        for f in FILES[1:]:
            try:
                log(f"[名稱] 下載 {loc}/{f}.json …")
                recs = self._fetch(loc, f)
                en = None
                if f in NEED_EN:
                    en = self._fetch("en", f)
                    ids_ok = len(en) == len(recs) and all(a["id"] == b["id"] for a, b in zip(recs, en))
                    if not ids_ok:
                        by = {x["id"]: x for x in en}
                        en = [by.get(r["id"], {"name": None}) for r in recs]
                take(recs, en)
            except Exception as e:  # noqa
                log(f"[名稱] {f} 失敗，略過（{e}）")
        if len(items) < 1000:
            log("[名稱] 資料量異常，放棄更新")
            return False
        d = {"ts": time.time(), "locale": loc, "converted": convert, "items": items}
        tmp = cache_path() + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(d, fh, ensure_ascii=False, separators=(",", ":"))
        os.replace(tmp, cache_path())
        with self._lock:
            self.items, self.ts, self.locale, self._index = items, d["ts"], loc, None
        log(f"[名稱] 完成：{len(items):,} 筆（來源 {loc}{'，已轉繁體' if convert else ''}）")
        return True

    # ----- 輸入解析 -----
    def _build_index(self):
        with self._lock:
            idx, exact = [], {}
            for h, (zh, _img) in self.items.items():
                for txt in {h, zh}:
                    k = _norm(txt)
                    if k:
                        idx.append((k, h))
                        exact.setdefault(k, set()).add(h)
            self._index, self._exact = idx, exact

    def resolve(self, text):
        """回傳 (hash|None, 狀態, 候選清單)。狀態：exact / substring / ambiguous / unknown。"""
        if self._index is None:
            self._build_index()
        keys = [_norm(text)]
        trad = _norm(self.to_trad(text)) if has_cjk(text) else None
        if trad and trad not in keys:
            keys.append(trad)
        for k in keys:
            hs = self._exact.get(k)
            if hs:
                if len(hs) == 1:
                    return next(iter(hs)), "exact", []
                return None, "ambiguous", sorted(hs)[:8]
        for k in keys:
            if not k:
                continue
            hs = {h for key, h in self._index if k in key}
            if len(hs) == 1:
                return next(iter(hs)), "substring", []
            if len(hs) > 1:
                return None, "ambiguous", sorted(hs)[:8]
        return None, "unknown", []


_DB = NameDB()


def get_db():
    return _DB


def ensure(log=print, allow_download=True):
    """CLI / 核心用：載入快取，必要時下載（會阻塞）。"""
    if not _DB.ready:
        _DB.load_cache()
    if allow_download and (not _DB.ready or _DB.stale()):
        try:
            _DB.refresh(log, force=True)
        except Exception as e:  # noqa
            log(f"[名稱] 更新失敗：{e}")
    return _DB


def resolve_inputs(names, log=print, db=None):
    """把使用者輸入（英文 market_hash_name 或中文名稱）轉成 market_hash_name 清單。
    精確比對優先，其次唯一子字串；不明確或找不到的會記錄。回傳 [hash, ...]（去重、保持順序）。"""
    db = db or _DB
    out, seen = [], set()

    def add(h):
        if h not in seen:
            seen.add(h)
            out.append(h)

    for raw in names:
        if not db.ready:
            if has_cjk(raw):
                log(f"[名稱] 「{raw}」：中文名稱資料尚未載入，略過（可改用英文名稱）")
            else:
                add(raw)
            continue
        h, st, cands = db.resolve(raw)
        if h:
            if st == "substring" or h != raw:
                log(f"[名稱] 「{raw}」→ {db.display(h)} ／ {h}（{'唯一部分符合' if st == 'substring' else '完全符合'}）")
            add(h)
        elif st == "ambiguous":
            show = "；".join(f"{db.display(c)}" for c in cands[:5])
            log(f"[名稱] 「{raw}」符合多個項目，略過：{show}{' …' if len(cands) > 5 else ''}")
        else:
            if has_cjk(raw):
                log(f"[名稱] 「{raw}」在資料集中找不到，略過")
            else:
                log(f"[名稱] 「{raw}」不在資料集中，直接以英文名稱查詢")
                add(raw)
    return out


# ---------- 預設分類資料（cs_presets） ----------
PRESETS_FILES = (("en", "skins"), ("en", "skins_not_grouped"), ("en", "crates"), ("zh-CN", "skins"))


def presets_path():
    return os.path.join(data_dir(), "presets.json")


def load_presets():
    """data\\presets.json（可更新）優先，其次內建（exe 內 / 專案根目錄的 presets.json）。"""
    return cs_presets.find_presets(data_dir(), core.resource_path)


def presets_stale():
    try:
        return (time.time() - os.path.getmtime(presets_path())) > CACHE_DAYS * 86400
    except OSError:
        return True


def refresh_presets(log=print):
    """下載 ByMykel 資料並重建 data\\presets.json。失敗時保留舊檔。回傳 True=已更新。"""
    try:
        d = {}
        for loc, f in PRESETS_FILES:
            log(f"[分類] 下載 {loc}/{f}.json …")
            d[(loc, f)] = json.loads(http_bytes(RAW.format(loc=loc, f=f), timeout=240).decode("utf-8"))
        cc = _DB._converter()
        p = cs_presets.build_presets(d[("en", "skins")], d[("en", "skins_not_grouped")], d[("en", "crates")],
                                     d[("zh-CN", "skins")], _DB.to_trad if cc else None)
        if len(p.get("colls", [])) < 20 or not p.get("cases"):
            log("[分類] 資料量異常，放棄更新")
            return False
        cs_presets.write_presets(p, presets_path())
        log(f"[分類] 完成：{len(p['cases'])} 種武器箱、{len(p['colls'])} 個收藏系列")
        return True
    except Exception as e:  # noqa
        log(f"[分類] 更新失敗，沿用現有資料（{e}）")
        return False


# ---------- 圖片磁碟快取 ----------
def img_dir():
    d = os.path.join(data_dir(), "img")
    os.makedirs(d, exist_ok=True)
    return d


def fetch_image_file(url, timeout=20):
    """下載圖片到 data\\img\\<sha1>.bin（已存在則直接用）。回傳路徑；失敗回 None。"""
    if not url:
        return None
    p = os.path.join(img_dir(), hashlib.sha1(url.encode()).hexdigest() + ".bin")
    if os.path.exists(p) and os.path.getsize(p) > 0:
        return p
    try:
        data = http_bytes(url, timeout=timeout, retries=2)
        if not data:
            return None
        tmp = p + ".tmp"
        with open(tmp, "wb") as f:
            f.write(data)
        os.replace(tmp, p)
        return p
    except Exception:  # noqa
        return None


def steam_icon_fallback(name):
    """資料集沒有圖片時，向 Steam 市集搜尋取 icon_url。回傳圖片網址或 None。"""
    try:
        q = urllib.parse.urlencode({"appid": 730, "norender": 1, "count": 5, "query": name})
        txt = core.http_get("https://steamcommunity.com/market/search/render/?" + q,
                            headers={"User-Agent": core.STEAM_UA}, retries=1, timeout=15)
        for r in json.loads(txt).get("results", []):
            if r.get("hash_name") == name:
                icon = (r.get("asset_description") or {}).get("icon_url")
                if icon:
                    return IMG_PREFIX + icon + "/360fx360f"
    except Exception:  # noqa
        pass
    return None
