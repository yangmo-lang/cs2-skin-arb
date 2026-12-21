# -*- coding: utf-8 -*-
"""預設分類（武器箱 / 膠囊 / 紀念包 / 刀 / 手套 / 收藏系列）→ Steam market_hash_name 清單。

資料來源：ByMykel/CSGO-API（en 的 skins.json / skins_not_grouped.json / crates.json，
中文名取 zh-CN 的 skins.json 並以 OpenCC 轉繁體）。建置時會用 skins_not_grouped 裡每筆的
market_hash_name 驗證「由 基底名稱 + 磨損 (+ StatTrak™) 組出的字串」確實存在，所以產生的名稱與資料集一致。

presets.json 格式（桌面 data\\presets.json 與 mobile/assets/presets.json.gz 相同）：
  cases / sticker_capsules / autograph_capsules / souvenir_packages : [market_hash_name, ...]
  knife_vanilla : [[type, "★ Karambit", "★ StatTrak™ Karambit"], ...]
  knives / gloves : {type: {"zh": 中文, "skins": [[base, wears, st_wears], ...]}}
  colls : [{"n": 英文, "zh": 中文, "skins": [[base, wears, st_wears], ...]}]
  wears / st_wears 是磨損代碼字串：0=FN 1=MW 2=FT 3=WW 4=BS（只含該款實際存在的磨損）。
"""
import json
import os

WEAR_NAMES = ["Factory New", "Minimal Wear", "Field-Tested", "Well-Worn", "Battle-Scarred"]
WEAR_ZH = ["全新", "略有磨損", "久經沙場", "破損不堪", "戰痕累累"]
WEAR_CODE = {n: str(i) for i, n in enumerate(WEAR_NAMES)}
# 由浮動值決定的磨損區間（供驗證用）
WEAR_RANGES = [(0.0, 0.07), (0.07, 0.15), (0.15, 0.38), (0.38, 0.45), (0.45, 1.0)]
ST = "StatTrak™ "

CASE_TYPES = {
    "cases": ("Case",),
    "sticker_capsules": ("Sticker Capsule",),
    "autograph_capsules": ("Autograph Capsule",),
    "souvenir_packages": ("Souvenir",),
}


# ---------- 名稱產生 ----------
def with_st(base):
    """'AK-47 | Redline' -> 'StatTrak™ AK-47 | Redline'；'★ Karambit | Fade' -> '★ StatTrak™ Karambit | Fade'。"""
    if base.startswith("★ "):
        return "★ " + ST + base[2:]
    return ST + base


def skin_names(skin, wear_codes, stattrak=False):
    """skin = [base, wears, st_wears]；回傳該款在所選磨損下的 market_hash_name（只含實際存在的磨損）。
    stattrak=True 時再加上 StatTrak™ 版本（該款有 StatTrak 才會有）。"""
    base, wears, st_wears = skin[0], skin[1], skin[2] if len(skin) > 2 else ""
    out = []
    for c in sorted(set(wear_codes)):
        if c in wears:
            out.append(f"{base} ({WEAR_NAMES[int(c)]})")
    if stattrak:
        for c in sorted(set(wear_codes)):
            if c in st_wears:
                out.append(f"{with_st(base)} ({WEAR_NAMES[int(c)]})")
    return out


def skins_names(skins, wear_codes, stattrak=False):
    out = []
    for s in skins:
        out += skin_names(s, wear_codes, stattrak)
    return out


def knife_vanilla_names(p, stattrak=False, types=None):
    out = []
    for t, plain, st in p.get("knife_vanilla", []):
        if types is not None and t not in types:
            continue
        out.append(plain)
        if stattrak and st:
            out.append(st)
    return out


def dedupe_append(existing, new):
    """existing（list of str，保序）後面接上 new 中尚未出現的名稱。回傳 (合併後 list, 新增數)。
    比對時忽略前後空白；已存在的行（含註解行）原樣保留。"""
    seen = {s.strip() for s in existing}
    out = list(existing)
    added = 0
    for n in new:
        k = n.strip()
        if k and k not in seen:
            seen.add(k)
            out.append(k)
            added += 1
    return out, added


def count_new(existing_text, new):
    """new 中有幾筆是目前清單文字（含註解行以外的名稱）沒有的。"""
    have = {l.strip() for l in (existing_text or "").splitlines() if l.strip() and not l.strip().startswith("#")}
    seen = set()
    n = 0
    for x in new:
        k = x.strip()
        if k and k not in have and k not in seen:
            seen.add(k)
            n += 1
    return n


def append_to_text(text, new):
    """把 new 去重後接到清單文字尾端。回傳 (新文字, 新增數)。"""
    lines = (text or "").splitlines()
    have = {l.strip() for l in lines if l.strip() and not l.strip().startswith("#")}
    add = []
    for x in new:
        k = x.strip()
        if k and k not in have:
            have.add(k)
            add.append(k)
    if not add:
        return text or "", 0
    body = (text or "").rstrip("\n")
    return (body + "\n" if body else "") + "\n".join(add) + "\n", len(add)


# ---------- 選單用（桌面 / 手機共用邏輯） ----------
PICKER_KINDS = {"knife": "刀 – 選刀型＋磨損", "glove": "手套 – 選手套＋磨損", "coll": "收藏系列 – 選系列＋磨損"}
BIG_WARN = 100      # 超過這個件數要在確認時警告（每件 Steam 查詢約 3 秒）


def simple_presets(p):
    """一鍵匯入的預設：[(key, 標籤, 名稱清單)]（只列有資料的）。"""
    defs = [
        ("cases", "全部武器箱", p.get("cases", [])),
        ("sticker_capsules", "印花膠囊", p.get("sticker_capsules", [])),
        ("autograph_capsules", "簽名膠囊", p.get("autograph_capsules", [])),
        ("souvenir_packages", "紀念包", p.get("souvenir_packages", [])),
        ("knife_vanilla", "刀 – 原版（★ Vanilla）", knife_vanilla_names(p)),
    ]
    return [(k, lab, list(n)) for k, lab, n in defs if n]


def picker_items(p, kind):
    """[(key, 顯示文字)]；顯示「中文 ／ 英文」。"""
    if kind == "coll":
        return [(d["n"], f"{d['zh']} ／ {d['n']}" if d.get("zh") and d["zh"] != d["n"] else d["n"])
                for d in p.get("colls", [])]
    src = p.get("knives" if kind == "knife" else "gloves", {})
    return [(t, f"{d['zh']} ／ {t}" if d.get("zh") and d["zh"] != t else t) for t, d in src.items()]


def picker_names(p, kind, keys, wear_codes, stattrak=False, vanilla=False):
    """依所選項目（刀型 / 手套 / 收藏系列）、磨損代碼、StatTrak、是否含原版刀產生名稱（保序、去重）。"""
    wear_codes = [c for c in wear_codes if c in "01234"]
    keys = list(keys)
    out = []
    if kind == "coll":
        by = {d["n"]: d for d in p.get("colls", [])}
        for k in keys:
            if k in by:
                out += skins_names(by[k]["skins"], wear_codes, stattrak)
    else:
        src = p.get("knives" if kind == "knife" else "gloves", {})
        for k in keys:
            if k in src:
                out += skins_names(src[k]["skins"], wear_codes, stattrak)
        if kind == "knife" and vanilla:
            out += knife_vanilla_names(p, stattrak, set(keys))
    seen, res = set(), []
    for n in out:
        if n not in seen:
            seen.add(n)
            res.append(n)
    return res


# ---------- 載入 ----------
def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def find_presets(data_dir, resource_path=None):
    """先找 data\\presets.json（可被更新），再找內建的。"""
    for p in (os.path.join(data_dir, "presets.json"),
              resource_path("presets.json") if resource_path else None):
        if p and os.path.exists(p):
            try:
                d = load(p)
                if d.get("colls"):
                    return d
            except (OSError, ValueError):
                pass
    return None


# ---------- 建置 ----------
def _wear_codes(wears):
    return "".join(sorted(WEAR_CODE[w["name"]] for w in (wears or []) if w["name"] in WEAR_CODE))


def build_presets(skins, not_grouped, crates, skins_zh=None, to_trad=None):
    """skins / not_grouped / crates 為 en 的 skins.json / skins_not_grouped.json / crates.json。
    skins_zh 為 zh-CN skins.json（取刀 / 手套 / 收藏系列中文名）；to_trad 把簡體轉繁體。"""
    to_trad = to_trad or (lambda s: s)
    mh = {x["market_hash_name"] for x in not_grouped if x.get("market_hash_name")}
    zh_by_id = {x["id"]: x for x in (skins_zh or [])}

    # 每個 skin_id 實際存在的（磨損, 是否 StatTrak）— 以資料集為準
    exist = {}
    for x in not_grouped:
        if x.get("souvenir") or not x.get("market_hash_name"):
            continue
        w = x.get("wear") or {}
        if w.get("name") in WEAR_CODE:
            exist.setdefault(x["skin_id"], {"n": set(), "s": set()})["s" if x.get("stattrak") else "n"].add(WEAR_CODE[w["name"]])

    def entry(sk):
        e = exist.get(sk["id"])
        if not e or not e["n"]:
            return None
        return [sk["name"], "".join(sorted(e["n"])), "".join(sorted(e["s"]))]

    out = {"v": 1}
    for key, types in CASE_TYPES.items():
        out[key] = sorted({c["market_hash_name"] for c in crates
                           if c.get("type") in types and c.get("market_hash_name")})

    van = {}
    for x in not_grouped:
        if x["category"]["name"] == "Knives" and "|" not in x["name"] and x.get("market_hash_name"):
            t = x["weapon"]["name"]
            van.setdefault(t, ["", ""])[1 if x.get("stattrak") else 0] = x["market_hash_name"]
    out["knife_vanilla"] = [[t, v[0], v[1]] for t, v in sorted(van.items()) if v[0]]

    knives, gloves, colls = {}, {}, {}
    zh_cache = {}

    def tr(s):
        if s not in zh_cache:
            zh_cache[s] = to_trad(s)
        return zh_cache[s]

    for sk in skins:
        e = entry(sk)
        if e is None:
            continue
        cat = sk["category"]["name"]
        wn = sk["weapon"]["name"]
        zsk = zh_by_id.get(sk["id"], {})
        if cat in ("Knives", "Gloves"):
            tgt = knives if cat == "Knives" else gloves
            d = tgt.setdefault(wn, {"zh": tr((zsk.get("weapon") or {}).get("name") or wn), "skins": []})
            d["skins"].append(e)
        for c in sk.get("collections") or []:
            zc = next((z for z in (zsk.get("collections") or []) if z["id"] == c["id"]), None)
            d = colls.setdefault(c["id"], {"n": c["name"], "zh": tr(zc["name"]) if zc else c["name"], "skins": []})
            d["skins"].append(e)
    out["knives"] = dict(sorted(knives.items()))
    out["gloves"] = dict(sorted(gloves.items()))
    out["colls"] = sorted(colls.values(), key=lambda d: d["n"])

    # 驗證：所有產生的名稱都必須在資料集 market_hash_name 中
    bad = []
    pools = list(out["knives"].values()) + list(out["gloves"].values()) + out["colls"]
    for d in pools:
        for s in d["skins"]:
            for n in skins_names([s], "01234", True):
                if n not in mh:
                    bad.append(n)
    out["_unverified"] = len(bad)
    if bad:
        out["_unverified_sample"] = bad[:10]
    return out


def write_presets(p, path):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(p, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, path)
