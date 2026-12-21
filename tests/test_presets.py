# -*- coding: utf-8 -*-
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import cs_presets as cp  # noqa: E402

MINI = {
    "cases": ["Chroma Case", "Dreams & Nightmares Case"],
    "knife_vanilla": [["Karambit", "★ Karambit", "★ StatTrak™ Karambit"], ["Bayonet", "★ Bayonet", "★ StatTrak™ Bayonet"]],
    "knives": {"Karambit": {"zh": "爪子刀", "skins": [
        ["★ Karambit | Fade", "01", "01"], ["★ Karambit | Night Stripe", "1234", ""]]}},
    "gloves": {"Driver Gloves": {"zh": "駕駛手套", "skins": [["★ Driver Gloves | Lunar Weave", "01234", ""]]}},
    "colls": [{"n": "The Test Collection", "zh": "測試", "skins": [
        ["AK-47 | Redline", "234", "234"], ["P250 | Sand Dune", "01234", "01234"], ["MAC-10 | Lapis", "0", ""]]}],
}


class Names(unittest.TestCase):
    def test_st_prefix(self):
        self.assertEqual(cp.with_st("AK-47 | Redline"), "StatTrak™ AK-47 | Redline")
        self.assertEqual(cp.with_st("★ Karambit | Fade"), "★ StatTrak™ Karambit | Fade")

    def test_skin_names_respect_existing_wears(self):
        s = ["AK-47 | Redline", "234", "234"]
        self.assertEqual(cp.skin_names(s, "012"), ["AK-47 | Redline (Field-Tested)"])
        self.assertEqual(cp.skin_names(s, "4", True),
                         ["AK-47 | Redline (Battle-Scarred)", "StatTrak™ AK-47 | Redline (Battle-Scarred)"])
        self.assertEqual(cp.skin_names(["MAC-10 | Lapis", "0", ""], "01234", True), ["MAC-10 | Lapis (Factory New)"])

    def test_picker_knife(self):
        n = cp.picker_names(MINI, "knife", ["Karambit"], "0", stattrak=True, vanilla=True)
        self.assertEqual(n, ["★ Karambit | Fade (Factory New)", "★ StatTrak™ Karambit | Fade (Factory New)",
                             "★ Karambit", "★ StatTrak™ Karambit"])
        self.assertEqual(cp.picker_names(MINI, "knife", ["Karambit"], "1"),
                         ["★ Karambit | Fade (Minimal Wear)", "★ Karambit | Night Stripe (Minimal Wear)"])

    def test_picker_coll_and_glove(self):
        n = cp.picker_names(MINI, "coll", ["The Test Collection"], "02")
        self.assertEqual(n, ["AK-47 | Redline (Field-Tested)", "P250 | Sand Dune (Factory New)",
                             "P250 | Sand Dune (Field-Tested)", "MAC-10 | Lapis (Factory New)"])
        self.assertEqual(cp.picker_names(MINI, "glove", ["Driver Gloves"], "3", True),
                         ["★ Driver Gloves | Lunar Weave (Well-Worn)"])
        self.assertEqual(cp.picker_names(MINI, "coll", ["nope"], "0"), [])

    def test_simple_presets(self):
        d = {k: v for k, _l, v in cp.simple_presets(MINI)}
        self.assertEqual(d["cases"], MINI["cases"])
        self.assertEqual(d["knife_vanilla"], ["★ Karambit", "★ Bayonet"])
        self.assertNotIn("souvenir_packages", d)


class Build(unittest.TestCase):
    def test_build_from_raw(self):
        def ng(sid, name, wear, st=False, souv=False, cat="Rifles", wp="AK-47"):
            mh = (cp.with_st(name) if st else name) + f" ({wear})"
            return {"skin_id": sid, "name": name, "market_hash_name": mh, "stattrak": st, "souvenir": souv,
                    "wear": {"name": wear}, "category": {"name": cat}, "weapon": {"name": wp}}
        skins = [{"id": "s1", "name": "AK-47 | Redline", "category": {"name": "Rifles"}, "weapon": {"name": "AK-47"},
                  "collections": [{"id": "c1", "name": "The Phoenix Collection"}]}]
        ng_ = [ng("s1", "AK-47 | Redline", w) for w in ("Field-Tested", "Well-Worn")]
        ng_ += [ng("s1", "AK-47 | Redline", "Field-Tested", st=True), ng("s1", "AK-47 | Redline", "Well-Worn", souv=True)]
        crates = [{"type": "Case", "market_hash_name": "Chroma Case"}, {"type": "Souvenir", "market_hash_name": "X Package"},
                  {"type": "Sticker Capsule", "market_hash_name": "S Capsule"}]
        p = cp.build_presets(skins, ng_, crates)
        self.assertEqual(p["colls"][0]["skins"], [["AK-47 | Redline", "23", "2"]])
        self.assertEqual(p["cases"], ["Chroma Case"])
        self.assertEqual(p["souvenir_packages"], ["X Package"])
        self.assertEqual(p["_unverified"], 0)


class Dedupe(unittest.TestCase):
    def test_append_to_text(self):
        t, n = cp.append_to_text("# c\nChroma Case\n", ["Chroma Case", "Gamma Case", "Gamma Case", " X "])
        self.assertEqual((t, n), ("# c\nChroma Case\nGamma Case\nX\n", 2))
        self.assertEqual(cp.append_to_text("A\nB", ["B"]), ("A\nB", 0))
        self.assertEqual(cp.append_to_text("", ["A"]), ("A\n", 1))

    def test_comment_line_does_not_count_as_present(self):
        self.assertEqual(cp.count_new("# Gamma Case\nA", ["Gamma Case", "A"]), 1)

    def test_dedupe_append_list(self):
        self.assertEqual(cp.dedupe_append(["a", "b"], ["b", "c", "c"]), (["a", "b", "c"], 1))


class RealData(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        p = os.path.join(ROOT, "presets.json")
        if not os.path.exists(p):
            raise unittest.SkipTest("presets.json missing")
        cls.p = cp.load(p)

    def test_build_is_verified(self):
        self.assertEqual(self.p.get("_unverified"), 0)

    def test_known_names(self):
        self.assertIn("Dreams & Nightmares Case", self.p["cases"])
        self.assertGreaterEqual(len(self.p["cases"]), 40)
        self.assertEqual(len(self.p["knife_vanilla"]), 20)
        k = cp.picker_names(self.p, "knife", ["Karambit"], "0", True)
        self.assertIn("★ Karambit | Fade (Factory New)", k)
        self.assertIn("★ StatTrak™ Karambit | Fade (Factory New)", k)
        allc = {n for d in self.p["colls"] for n in cp.skins_names(d["skins"], "01234", True)}
        self.assertIn("AK-47 | Redline (Field-Tested)", allc)
        self.assertIn("StatTrak™ AK-47 | Redline (Field-Tested)", allc)
        self.assertNotIn("AK-47 | Redline (Factory New)", allc)       # Redline min float 0.10 -> no FN

    def test_no_names_outside_wear_ranges(self):
        for d in self.p["colls"]:
            for s in d["skins"]:
                self.assertTrue(s[1])
                self.assertTrue(set(s[2]) <= set(s[1]) or not s[2])

    def test_all_unique(self):
        for kind in ("knife", "glove", "coll"):
            keys = [k for k, _ in cp.picker_items(self.p, kind)]
            n = cp.picker_names(self.p, kind, keys, "01234", True, True)
            self.assertEqual(len(n), len(set(n)))


if __name__ == "__main__":
    unittest.main()
