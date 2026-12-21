import json, os, sys, tempfile, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cs_arb_core as core


class ConfigMigration(unittest.TestCase):
    def _load(self, data):
        d = tempfile.mkdtemp()
        p = os.path.join(d, "config.json")
        with open(p, "w", encoding="utf-8") as f:
            json.dump(data, f)
        old = core.config_path
        core.config_path = lambda: p
        try:
            return core.load_config()
        finally:
            core.config_path = old

    def test_default_is_100(self):
        self.assertEqual(core.DEFAULT_CONFIG["direct_discount"], 100.0)

    def test_old_85_migrates(self):
        c = self._load({"currency": "TWD", "direct_discount": 85.0})
        self.assertEqual(c["direct_discount"], 100.0)
        self.assertEqual(c["config_version"], 2)

    def test_other_value_kept(self):
        self.assertEqual(self._load({"currency": "TWD", "direct_discount": 95.0})["direct_discount"], 95.0)

    def test_marked_85_kept(self):
        c = self._load({"currency": "TWD", "direct_discount": 85.0, "config_version": 2})
        self.assertEqual(c["direct_discount"], 85.0)


if __name__ == "__main__":
    unittest.main()
