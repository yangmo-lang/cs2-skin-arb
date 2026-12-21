# -*- coding: utf-8 -*-
"""Regenerate data/presets.json (desktop, bundled into the exe) and mobile/assets/presets.json.gz.

Usage: python tool/gen_presets.py [--src DIR]
  --src DIR : directory holding en/skins.json, en/skins_not_grouped.json, en/crates.json, zh-CN/skins.json
              (default: download from ByMykel/CSGO-API via cs_names.http_bytes)
"""
import argparse
import gzip
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
MOBILE = os.path.dirname(HERE)
ROOT = os.path.dirname(MOBILE)
sys.path.insert(0, ROOT)
import cs_names  # noqa: E402
import cs_presets  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src")
    ap.add_argument("--out-desktop", default=os.path.join(ROOT, "presets.json"))
    ap.add_argument("--out-mobile", default=os.path.join(MOBILE, "assets", "presets.json.gz"))
    a = ap.parse_args()
    d = {}
    for loc, f in cs_names.PRESETS_FILES:
        if a.src:
            with open(os.path.join(a.src, loc, f + ".json"), encoding="utf-8") as fh:
                d[(loc, f)] = json.load(fh)
        else:
            d[(loc, f)] = json.loads(cs_names.http_bytes(cs_names.RAW.format(loc=loc, f=f), timeout=240))
    db = cs_names.get_db()
    p = cs_presets.build_presets(d[("en", "skins")], d[("en", "skins_not_grouped")], d[("en", "crates")],
                                 d[("zh-CN", "skins")], db.to_trad)
    print("unverified names:", p.get("_unverified"), p.get("_unverified_sample", ""))
    cs_presets.write_presets(p, a.out_desktop)
    raw = json.dumps(p, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    os.makedirs(os.path.dirname(a.out_mobile), exist_ok=True)
    with open(a.out_mobile, "wb") as fo:
        with gzip.GzipFile(fileobj=fo, mode="wb", compresslevel=9, mtime=0) as g:
            g.write(raw)
    print(f"raw {len(raw):,} B -> gz {os.path.getsize(a.out_mobile):,} B; "
          f"cases {len(p['cases'])}, colls {len(p['colls'])}, knives {len(p['knives'])}, gloves {len(p['gloves'])}")


if __name__ == "__main__":
    main()
