# -*- coding: utf-8 -*-
"""在工具內登入 Buff 並取得 cookie。

pywebview 必須佔用主執行緒，而 GUI 是 tkinter，所以登入視窗跑在「另一個行程」：
GUI 以 `<exe> --buff-login <結果檔>` 啟動自己，子行程開 WebView2 讓使用者登入，
登入成功（或使用者關窗）後把 JSON 寫到結果檔，GUI 讀完立刻刪檔。
cookie 值不會印到 stdout / log。
"""
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse

BUFF_HOME = "https://buff.market/"
USER_INFO_URL = "https://api.buff.market/account/api/user/info"
FLAG = "--buff-login"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/126.0.0.0 Safari/537.36")


# ---------- 純函式（可單元測試）----------
def cookie_pairs(cookies):
    """把 pywebview get_cookies() 的結果（SimpleCookie / dict / (name,value)）攤平成 [(name, value, domain)]。
    只保留 buff.market 網域；同名保留最後一個。"""
    out = {}
    for c in cookies or []:
        items = []
        if hasattr(c, "items") and hasattr(c, "output"):          # http.cookies.SimpleCookie
            for k, m in c.items():
                items.append((k, m.value, m["domain"] if "domain" in m.keys() else ""))
        elif isinstance(c, dict):
            items.append((c.get("name", ""), c.get("value", ""), c.get("domain", "")))
        elif isinstance(c, (tuple, list)) and len(c) >= 2:
            items.append((c[0], c[1], c[2] if len(c) > 2 else ""))
        for name, value, domain in items:
            if not name or value in (None, ""):
                continue
            d = (domain or "").lstrip(".").lower()
            if d and not (d == "buff.market" or d.endswith(".buff.market")):
                continue
            out[name] = (str(value), d)
    return [(k, v[0], v[1]) for k, v in out.items()]


def build_cookie_header(cookies):
    return "; ".join(f"{n}={v}" for n, v, _ in cookie_pairs(cookies))


def cookie_count(header):
    return sum(1 for p in (header or "").split(";") if "=" in p.strip())


def parse_login_state(body):
    """'in' 已登入 / 'out' 未登入 / 'unknown'。與 Android 版 parseLoginState 相同規則。"""
    if not body:
        return "unknown"
    try:
        d = json.loads(body)
    except (ValueError, TypeError):
        return "unknown"
    if not isinstance(d, dict):
        return "unknown"
    code = str(d.get("code"))
    if code == "OK":
        data = d.get("data")
        if isinstance(data, dict) and (data.get("id") is not None or data.get("nickname") is not None):
            return "in"
        return "out"
    if "login" in code.lower():
        return "out"
    return "unknown"


def check_login(header, fetch=None):
    """用 cookie 呼叫 Buff 的使用者資訊端點。fetch(url, headers) -> str，可注入假的。"""
    if not header:
        return "out"
    if fetch is None:
        import cs_arb_core as core
        fetch = lambda u, h: core.http_get(u, headers=h, timeout=8, retries=1)
    try:
        return parse_login_state(fetch(USER_INFO_URL, {"Cookie": header, "User-Agent": UA}))
    except Exception:
        return "unknown"


# ---------- 子行程：登入視窗 ----------
def run_login_window(out_path):
    import webview  # 只在子行程載入

    result = {"ok": False, "verified": False, "cookie": "", "count": 0, "error": ""}
    state = {"header": "", "verified": False, "done": False}
    lock = threading.Lock()

    def write_result():
        with lock:
            hdr = state["header"]
            result.update(ok=bool(hdr), verified=state["verified"], cookie=hdr, count=cookie_count(hdr))
            with open(out_path, "w", encoding="utf-8") as f:
                json.dump(result, f)

    def poll(window):
        time.sleep(3)
        while not state["done"]:
            try:
                url = window.get_current_url() or ""
                host = urllib.parse.urlparse(url).hostname or ""
                # get_cookies 只回傳「目前頁面」的 cookie，所以只在 buff.market 頁面時更新
                if host == "buff.market" or host.endswith(".buff.market"):
                    hdr = build_cookie_header(window.get_cookies())
                    if hdr:
                        st = check_login(hdr)
                        with lock:
                            state["header"] = hdr
                            state["verified"] = st == "in"
                        if st == "in":
                            state["done"] = True
                            write_result()
                            window.destroy()
                            return
            except Exception:
                pass
            time.sleep(2.5)

    window = webview.create_window("登入 Buff（登入成功後會自動關閉；也可手動關閉）", BUFF_HOME,
                                   width=1000, height=760)

    def on_closed():
        if not state["done"]:
            state["done"] = True
            write_result()

    window.events.closed += on_closed
    # Buff 用 window.open 開 Steam 登入；pywebview 預設把新視窗丟給系統瀏覽器，
    # 登入就跑到外面、這個視窗收不到。改成在同一個視窗載入（與 Android WebView 行為一致）。
    webview.settings["OPEN_EXTERNAL_LINKS_IN_BROWSER"] = False
    try:
        webview.start(poll, window, user_agent=UA, private_mode=True)
    except Exception as e:
        result["error"] = f"{type(e).__name__}"
        write_result()
        return 1
    if not os.path.exists(out_path):
        write_result()
    print(f"已取得 cookie（{result['count']} 個）")
    return 0


# ---------- GUI 端 ----------
def launch_command(out_path):
    if getattr(sys, "frozen", False):
        return [sys.executable, FLAG, out_path]
    here = os.path.dirname(os.path.abspath(__file__))
    return [sys.executable, os.path.join(here, "gui.py"), FLAG, out_path]


def read_result(out_path):
    """讀取並刪除結果檔。回傳 dict，失敗回傳 None。"""
    try:
        with open(out_path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None
    finally:
        try:
            os.remove(out_path)
        except OSError:
            pass


def login_via_subprocess(popen=subprocess.Popen, cmd_fn=launch_command):
    """阻塞直到子行程結束。回傳 {ok, verified, cookie, count, error}。popen 可注入假的。"""
    fd, out_path = tempfile.mkstemp(prefix="csarb_login_", suffix=".json")
    os.close(fd)
    os.remove(out_path)
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        p = popen(cmd_fn(out_path), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                  stdin=subprocess.DEVNULL, creationflags=flags)
        p.wait()
    except Exception as e:
        return {"ok": False, "verified": False, "cookie": "", "count": 0, "error": type(e).__name__}
    res = read_result(out_path)
    if res is None:
        return {"ok": False, "verified": False, "cookie": "", "count": 0, "error": "沒有取得結果（視窗可能被直接結束）"}
    return res
