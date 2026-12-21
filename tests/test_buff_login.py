import json, os, sys, unittest
from http.cookies import SimpleCookie
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import buff_login as bl


def sc(name, value, domain):
    c = SimpleCookie(); c[name] = value; c[name]["domain"] = domain; return c


class T(unittest.TestCase):
    def test_header(self):
        cs = [sc("session", "abc", ".buff.market"), sc("csrf_token", "t=1", "buff.market"),
              sc("steam", "x", "steamcommunity.com"), {"name": "session", "value": "new", "domain": "api.buff.market"},
              sc("empty", "", "buff.market")]
        h = bl.build_cookie_header(cs)
        self.assertEqual(h, "session=new; csrf_token=t=1")
        self.assertEqual(bl.cookie_count(h), 2)

    def test_state(self):
        self.assertEqual(bl.parse_login_state('{"code":"OK","data":{"id":"1"}}'), "in")
        self.assertEqual(bl.parse_login_state('{"code":"OK","data":{}}'), "out")
        self.assertEqual(bl.parse_login_state('{"code":"Login Required"}'), "out")
        self.assertEqual(bl.parse_login_state('oops'), "unknown")
        self.assertEqual(bl.check_login("a=b", fetch=lambda u, h: '{"code":"OK","data":{"nickname":"n"}}'), "in")
        self.assertEqual(bl.check_login("", fetch=None), "out")
        def boom(u, h): raise OSError()
        self.assertEqual(bl.check_login("a=b", boom), "unknown")

    def test_subprocess_protocol(self):
        class FakeP:
            def __init__(self, cmd, **kw):
                self.cmd = cmd
                with open(cmd[-1], "w", encoding="utf-8") as f:
                    json.dump({"ok": True, "verified": True, "cookie": "a=b; c=d", "count": 2, "error": ""}, f)
            def wait(self): pass
        seen = []
        res = bl.login_via_subprocess(popen=lambda cmd, **kw: seen.append(cmd) or FakeP(cmd, **kw),
                                      cmd_fn=lambda out: ["x", bl.FLAG, out])
        self.assertTrue(res["ok"] and res["verified"]); self.assertEqual(res["count"], 2)
        self.assertFalse(os.path.exists(seen[0][-1]))          # 結果檔已刪

        class NoOut:
            def __init__(self, cmd, **kw): pass
            def wait(self): pass
        r = bl.login_via_subprocess(popen=NoOut, cmd_fn=lambda o: ["x", o])
        self.assertFalse(r["ok"])
        def bad(*a, **k): raise FileNotFoundError()
        self.assertFalse(bl.login_via_subprocess(popen=bad, cmd_fn=lambda o: ["x", o])["ok"])

    def test_launch_command(self):
        c = bl.launch_command("out.json")
        self.assertEqual(c[-2:], [bl.FLAG, "out.json"])


if __name__ == "__main__":
    unittest.main()
