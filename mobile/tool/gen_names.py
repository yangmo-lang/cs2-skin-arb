# -*- coding: utf-8 -*-
"""Regenerate assets/names_zh-TW.json.gz from the desktop cache (data/names_zh-TW.json).

Usage: python tool/gen_names.py [--src PATH] [--refresh]
  --refresh : first rebuild the desktop cache via cs_names.py (needs network + opencc).
Output: {market_hash_name: [zh, img_suffix]} (already Traditional Chinese), gzipped.
"""
import argparse
import gzip
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
MOBILE = os.path.dirname(HERE)
ROOT = os.path.dirname(MOBILE)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default=os.path.join(ROOT, "data", "names_zh-TW.json"))
    ap.add_argument("--out", default=os.path.join(MOBILE, "assets", "names_zh-TW.json.gz"))
    ap.add_argument("--refresh", action="store_true")
    a = ap.parse_args()
    if a.refresh:
        sys.path.insert(0, ROOT)
        import cs_names
        cs_names.get_db().refresh(force=True)
    with open(a.src, encoding="utf-8") as f:
        items = json.load(f)["items"]
    # empty zh means "no Chinese name" (same as desktop NameDB.zh)
    slim = {h: [v[0] if v[0] and v[0] != h else "", v[1] or ""] for h, v in items.items()}
    raw = json.dumps(slim, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    with open(a.out, "wb") as fo:
        with gzip.GzipFile(fileobj=fo, mode="wb", compresslevel=9, mtime=0) as g:
            g.write(raw)
    print(f"{len(slim):,} items, raw {len(raw):,} B -> {os.path.getsize(a.out):,} B gz")


if __name__ == "__main__":
    main()
