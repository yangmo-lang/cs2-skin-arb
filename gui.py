# -*- coding: utf-8 -*-
"""CS2 比價工具 圖形介面（tkinter，深色主題）。核心邏輯在 cs_arb_core.py。"""
import ctypes
import os
import queue
import sys
import threading
import time
import tkinter as tk
import webbrowser
from concurrent.futures import ThreadPoolExecutor
from tkinter import filedialog, font as tkfont, messagebox, ttk

from PIL import Image, ImageTk

import buff_login
import cs_arb_core as core
import cs_names
import cs_presets
import gui_presets

# ---------- 色彩 ----------
BG = "#15171c"
PANEL = "#1e2128"
BORDER = "#2b2f38"
FG = "#e6e8eb"
MUTED = "#9aa0aa"
ACCENT = "#2dd4bf"
ACCENT_DK = "#14b8a6"
ACCENT_FG = "#062a26"
GOOD = "#22c55e"
BAD = "#ef4444"
FIELD = "#15171c"
ROW_A = "#1e2128"
ROW_B = "#23272f"
GOOD_A, GOOD_B = "#173a2a", "#1a4230"
BAD_A, BAD_B = "#3d2025", "#442529"
SEL = "#2f4a57"

COLS = [  # (key, 標題, 寬度, 對齊)；前 7 欄為主要檢視，其餘為「詳細欄位」
    ("name", "飾品", 240, "w"), ("best_disc", "最佳折數", 72, "e"), ("save_pct", "比直充省 %", 84, "e"),
    ("best", "最佳平台", 78, "center"), ("best_price", "最低買入 (NT$)", 108, "e"),
    ("steam_net", "Steam 實拿 (NT$)", 114, "e"), ("steam_volume", "24h 量", 58, "e"),
    ("en", "英文名稱", 250, "w"),
    ("cm_price", "CS.MONEY (NT$)", 116, "e"), ("buff_price", "Buff (NT$)", 88, "e"),
    ("steam_buyer", "Steam 買價 (NT$)", 118, "e"),
    ("cm_disc", "CS.M 折數", 76, "e"), ("buff_disc", "Buff 折數", 76, "e"), ("steam_src", "來源", 54, "center"),
]
MAIN_COLS = [c[0] for c in COLS[:7]]
METHODS = {"card": "刷卡", "crypto": "加密貨幣"}
METHOD_KEYS = {v: k for k, v in METHODS.items()}
FEE_FIELDS = [("deposit_usd", "每次儲值金額"), ("cm_card_pct", "CS.MONEY 刷卡費 %"), ("cm_card_fixed", "CS.MONEY 刷卡固定費"),
              ("cm_crypto_pct", "CS.MONEY 加密貨幣費 %"), ("buff_card_pct", "Buff 刷卡費 %"),
              ("buff_card_fixed", "Buff 刷卡固定費"), ("buff_crypto_pct", "Buff 加密貨幣費 %")]
PLAT_FILTER = ("全部", "CS.MONEY", "Buff")
ALL_COLS = [c[0] for c in COLS]
SRC = {"priceoverview": "總覽", "search": "搜尋≈"}
TWD_KEYS = {"best_price", "steam_net", "cm_price", "buff_price", "steam_buyer"}
NUMERIC = TWD_KEYS | {"cm_disc", "buff_disc", "best_disc", "save_pct", "steam_volume"}
TITLES = {c[0]: c[1] for c in COLS}


def fmt(key, v):
    if v is None:
        return ""
    if key in TWD_KEYS or key == "steam_volume":
        return f"{int(round(v)):,}"
    if key in NUMERIC:
        return f"{float(v):.2f}"
    return str(v)


def enable_dpi():
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("CS2 飾品比價工具")
        self.configure(bg=BG)
        try:
            self.iconbitmap(core.resource_path("app.ico"))
        except Exception:
            pass
        self.scale = max(1.0, self.winfo_fpixels("1i") / 96.0)
        sh = self.winfo_screenheight()
        gw, gh = min(int(1320 * self.scale), self.winfo_screenwidth() - 20), min(int(940 * self.scale), sh - 90)
        self.geometry(f"{gw}x{gh}+{max(0, (self.winfo_screenwidth() - gw) // 2)}+{max(0, (sh - gh) // 2 - 20)}")
        self.minsize(int(1150 * self.scale), min(int(760 * self.scale), sh - 120))
        self.cfg = core.load_config()
        self.q = queue.Queue()
        self.cancel = threading.Event()
        self.worker = None
        self.rows = []          # 完整資料（含排序）
        self.view = []          # 目前顯示（已套用篩選）
        self.row_by_iid = {}
        self.iid_by_hash = {}
        self.thumbs, self.prev_pil, self.prev_tk = {}, {}, {}
        self.img_req = set()
        self.img_pool = ThreadPoolExecutor(max_workers=4)
        self.th = int(38 * self.scale)           # 縮圖高度
        self.pv = int(200 * self.scale)          # 預覽圖邊長
        self.last_html = None
        self.sort_key = None
        self.sort_rev = False
        self.t0 = 0.0
        self.log_open = True
        self._fx_setting = False
        self._pick_fonts()
        self._style()
        self._build()
        self.after(100, self._poll)
        threading.Thread(target=self._names_boot, daemon=True).start()
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    # ---------- 字型 / 樣式 ----------
    def _pick_fonts(self):
        fams = set(tkfont.families())
        fam = next((f for f in ("Microsoft JhengHei UI", "Microsoft JhengHei") if f in fams),
                   tkfont.nametofont("TkDefaultFont").actual("family"))
        self.F = fam
        self.f_title = (fam, 16, "bold")
        self.f_head = (fam, 11, "bold")
        self.f_body = (fam, 10)
        self.f_small = (fam, 9)
        self.f_big = (fam, 14, "bold")
        self.f_mono = ("Consolas", 9)

    def _style(self):
        s = ttk.Style(self)
        s.theme_use("clam")
        F = self.f_body
        s.configure(".", background=BG, foreground=FG, font=F, bordercolor=BORDER,
                    lightcolor=BORDER, darkcolor=BORDER, troughcolor=BG, focuscolor=PANEL)
        s.configure("TFrame", background=BG)
        s.configure("Card.TFrame", background=PANEL)
        s.configure("TLabel", background=BG, foreground=FG)
        s.configure("Card.TLabel", background=PANEL, foreground=FG)
        s.configure("Muted.Card.TLabel", background=PANEL, foreground=MUTED, font=self.f_small)
        s.configure("Heading.Card.TLabel", background=PANEL, foreground=FG, font=self.f_head)
        s.configure("Err.TLabel", background=BG, foreground=BAD, font=self.f_small)
        s.configure("Status.TLabel", background=PANEL, foreground=MUTED, font=self.f_small)

        for st in ("TEntry", "TSpinbox"):
            s.configure(st, fieldbackground=FIELD, foreground=FG, insertcolor=FG, padding=(6, 3),
                        bordercolor=BORDER, lightcolor=BORDER, darkcolor=BORDER, arrowcolor=MUTED,
                        background=PANEL)
            s.map(st, bordercolor=[("focus", ACCENT)], lightcolor=[("focus", ACCENT)],
                  darkcolor=[("focus", ACCENT)], fieldbackground=[("disabled", PANEL)],
                  foreground=[("disabled", MUTED)])
            s.configure("Err." + st, fieldbackground="#2a1a1d", bordercolor=BAD, lightcolor=BAD,
                        darkcolor=BAD, foreground=FG, insertcolor=FG, padding=(6, 3))
            s.map("Err." + st, bordercolor=[("focus", BAD)], lightcolor=[("focus", BAD)],
                  darkcolor=[("focus", BAD)])

        for st in ("Card.TCheckbutton", "Card.TRadiobutton"):
            s.configure(st, background=PANEL, foreground=FG, indicatorbackground=FIELD,
                        indicatorforeground=ACCENT, bordercolor=MUTED, lightcolor=FIELD, darkcolor=FIELD,
                        focuscolor=PANEL, padding=(2, 2))
            s.map(st, background=[("active", PANEL)], foreground=[("disabled", "#5b616c")],
                  indicatorbackground=[("selected", ACCENT), ("disabled", PANEL)],
                  indicatorforeground=[("selected", ACCENT_FG)])

        s.configure("TButton", background="#2b2f38", foreground=FG, bordercolor="#2b2f38",
                    lightcolor="#2b2f38", darkcolor="#2b2f38", padding=(12, 6), relief="flat", focuscolor="#2b2f38")
        s.map("TButton", background=[("disabled", PANEL), ("pressed", "#3a3f4a"), ("active", "#353a45")],
              foreground=[("disabled", "#5b616c")], bordercolor=[("disabled", PANEL)],
              lightcolor=[("disabled", PANEL)], darkcolor=[("disabled", PANEL)])
        s.configure("Small.TButton", padding=(8, 3), font=self.f_small)
        s.configure("Primary.TButton", background=ACCENT, foreground=ACCENT_FG, bordercolor=ACCENT,
                    lightcolor=ACCENT, darkcolor=ACCENT, font=(self.F, 11, "bold"), padding=(12, 8))
        s.map("Primary.TButton", background=[("disabled", "#24423f"), ("pressed", ACCENT_DK), ("active", "#5eead4")],
              foreground=[("disabled", "#5f8a85")], bordercolor=[("disabled", "#24423f")],
              lightcolor=[("disabled", "#24423f")], darkcolor=[("disabled", "#24423f")])

        s.configure("Horizontal.TProgressbar", background=ACCENT, troughcolor=BORDER, bordercolor=PANEL,
                    lightcolor=ACCENT, darkcolor=ACCENT, thickness=6)
        for o in ("Vertical", "Horizontal"):
            s.configure(f"{o}.TScrollbar", background="#2f343d", troughcolor=BG, bordercolor=BG,
                        lightcolor="#2f343d", darkcolor="#2f343d", arrowcolor=MUTED, gripcount=0)
            s.map(f"{o}.TScrollbar", background=[("active", "#444b57"), ("pressed", ACCENT)])

        s.configure("TCombobox", fieldbackground=FIELD, background=PANEL, foreground=FG, arrowcolor=MUTED,
                    bordercolor=BORDER, lightcolor=BORDER, darkcolor=BORDER, padding=(6, 3),
                    selectbackground=FIELD, selectforeground=FG)
        s.map("TCombobox", fieldbackground=[("readonly", FIELD)], foreground=[("readonly", FG), ("disabled", MUTED)],
              selectbackground=[("readonly", FIELD)], selectforeground=[("readonly", FG)],
              bordercolor=[("focus", ACCENT)], arrowcolor=[("hover", ACCENT)])
        self.option_add("*TCombobox*Listbox.background", PANEL)
        self.option_add("*TCombobox*Listbox.foreground", FG)
        self.option_add("*TCombobox*Listbox.selectBackground", SEL)
        self.option_add("*TCombobox*Listbox.selectForeground", "#ffffff")
        rh = int(46 * self.scale)
        s.configure("Treeview", background=ROW_A, fieldbackground=ROW_A, foreground=FG, rowheight=rh,
                    bordercolor=BORDER, lightcolor=BORDER, darkcolor=BORDER, borderwidth=0, font=F)
        s.map("Treeview", background=[("selected", SEL)], foreground=[("selected", "#ffffff")])
        s.configure("Treeview.Heading", background="#272b34", foreground=MUTED, font=(self.F, 9, "bold"),
                    relief="flat", padding=(6, 7), bordercolor=BORDER, lightcolor="#272b34", darkcolor="#272b34")
        s.map("Treeview.Heading", background=[("active", "#323744")], foreground=[("active", FG)])
        s.layout("Treeview", [("Treeview.treearea", {"sticky": "nswe"})])

        s.configure("TNotebook", background=BG, borderwidth=0)
        s.configure("TNotebook.Tab", background=PANEL, foreground=MUTED, padding=(12, 6))
        s.map("TNotebook.Tab", background=[("selected", BG)], foreground=[("selected", FG)])

    # ---------- 版面 ----------
    def _card(self, parent, title, row):
        outer = tk.Frame(parent, bg=PANEL, highlightthickness=1, highlightbackground=BORDER)
        outer.grid(row=row, column=0, sticky="ew", pady=(0, 6))
        ttk.Label(outer, text=title, style="Heading.Card.TLabel").pack(anchor="w", padx=12, pady=(8, 2))
        body = ttk.Frame(outer, style="Card.TFrame")
        body.pack(fill="x", padx=12, pady=(0, 10))
        return body

    def _entry(self, parent, key, width=8, spin=None):
        v = tk.StringVar(value=str(self.cfg[key]))
        if spin:
            e = ttk.Spinbox(parent, textvariable=v, width=width, from_=spin[0], to=spin[1], increment=spin[2])
        else:
            e = ttk.Entry(parent, textvariable=v, width=width)
        self.vars[key] = v
        self.entries[key] = e
        v.trace_add("write", lambda *a, k=key: self._clear_err(k))
        return e

    def _build(self):
        self.vars, self.entries = {}, {}
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)

        # 標題列
        hdr = tk.Frame(self, bg=PANEL, highlightthickness=0)
        hdr.grid(row=0, column=0, sticky="ew")
        tk.Frame(hdr, bg=ACCENT, width=4).pack(side="left", fill="y")
        hi = tk.Frame(hdr, bg=PANEL)
        hi.pack(side="left", padx=16, pady=10)
        tk.Label(hi, text="CS2 飾品比價工具", bg=PANEL, fg=FG, font=self.f_title).pack(anchor="w")
        tk.Label(hi, text="Buff / CS.MONEY → Steam 餘額　｜　只讀公開價格，不登入、不買賣",
                 bg=PANEL, fg=MUTED, font=self.f_small).pack(anchor="w")
        self.lbl_rate = tk.Label(hdr, text="", bg=PANEL, fg=ACCENT, font=self.f_body)
        self.lbl_rate.pack(side="right", padx=16)
        tk.Frame(self, bg=BORDER, height=1).grid(row=0, column=0, sticky="sew")

        body = ttk.Frame(self)
        body.grid(row=1, column=0, sticky="nsew", padx=16, pady=(8, 4))
        body.columnconfigure(1, weight=1)
        body.rowconfigure(0, weight=1)

        left = ttk.Frame(body)
        left.grid(row=0, column=0, sticky="ns", padx=(0, 12))
        left.columnconfigure(0, weight=1)
        right = ttk.Frame(body)
        right.grid(row=0, column=1, sticky="nsew")
        right.columnconfigure(0, weight=1)
        right.rowconfigure(1, weight=1)
        self._build_left(left)
        self._build_right(right)
        self._build_status()
        self._sync_mode()
        self.lbl_rate.config(text=f"1 USD = {float(self.cfg['fx_rate']):.4f} TWD　（已儲存值）")
        self.lbl_fx.config(text="已儲存值" if not self.cfg["fx_auto"] else "啟動時自動更新中…")
        if self.cfg["fx_auto"]:
            self.after(300, self._refresh_fx)

    def _build_left(self, left):
        W = int(364 * self.scale)
        left.config(width=W)
        left.grid_propagate(False)
        left.rowconfigure(0, weight=1)
        left.columnconfigure(0, weight=1)
        # 可捲動的設定區（canvas + 捲軸），操作按鈕固定在下方
        self.cv = tk.Canvas(left, bg=BG, highlightthickness=0, borderwidth=0)
        sb = ttk.Scrollbar(left, orient="vertical", command=self.cv.yview)
        self.cv.configure(yscrollcommand=sb.set)
        self.cv.grid(row=0, column=0, sticky="nsew")
        sb.grid(row=0, column=1, sticky="ns")
        inner = ttk.Frame(self.cv)
        inner.columnconfigure(0, weight=1)
        win = self.cv.create_window(0, 0, window=inner, anchor="nw")
        inner.bind("<Configure>", lambda e: self.cv.configure(scrollregion=self.cv.bbox("all")))
        self.cv.bind("<Configure>", lambda e: self.cv.itemconfigure(win, width=e.width))

        def wheel(e):
            if inner.winfo_reqheight() > self.cv.winfo_height():
                self.cv.yview_scroll(int(-e.delta / 120) or (-1 if e.delta > 0 else 1), "units")
        self.bind_all("<MouseWheel>", lambda e: wheel(e) if self._over_left(e) else None)
        self._left_inner = inner
        self._left_build_cards(inner, W)
        act = ttk.Frame(left)
        act.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(6, 0))
        for i in range(2):
            act.columnconfigure(i, weight=1)
        self.b_start = ttk.Button(act, text="▶  開始比價", style="Primary.TButton", command=self._start)
        self.b_start.grid(row=0, column=0, sticky="ew", padx=(0, 4))
        self.b_cancel = ttk.Button(act, text="取消", command=self._cancel, state="disabled")
        self.b_cancel.grid(row=0, column=1, sticky="ew", padx=(4, 0))

    def _over_left(self, e):
        try:
            w = self.winfo_containing(e.x_root, e.y_root)
        except Exception:
            return False
        while w is not None:
            if w is self.cv:
                return True
            w = getattr(w, "master", None)
        return False

    def _left_build_cards(self, left, W):
        # --- 模式 ---
        c = self._card(left, "模式", 0)
        c.columnconfigure(0, weight=1)
        self.v_mode = tk.StringVar(value=self.cfg["mode"])
        mf = ttk.Frame(c, style="Card.TFrame")
        mf.grid(row=0, column=0, sticky="w")
        self.r_list = ttk.Radiobutton(mf, text="清單模式", value="list", variable=self.v_mode, style="Card.TRadiobutton")
        self.r_buff = ttk.Radiobutton(mf, text="Buff 登入模式", value="buff", variable=self.v_mode, style="Card.TRadiobutton")
        self.r_list.pack(side="left")
        self.r_buff.pack(side="left", padx=(14, 0))
        ttk.Label(c, text="Buff Cookie（僅登入模式需要）", style="Muted.Card.TLabel").grid(row=1, column=0, sticky="w", pady=(8, 2))
        cf = ttk.Frame(c, style="Card.TFrame")
        cf.grid(row=2, column=0, sticky="ew")
        cf.columnconfigure(0, weight=1)
        self.v_cookie = tk.StringVar(value=self.cfg["cookie"])
        self.e_cookie = ttk.Entry(cf, textvariable=self.v_cookie, show="•")
        self.e_cookie.grid(row=0, column=0, sticky="ew")
        self.b_show = ttk.Button(cf, text="顯示", style="Small.TButton", command=self._toggle_cookie, width=5)
        self.b_show.grid(row=0, column=1, padx=(6, 0))
        self.b_login = ttk.Button(cf, text="登入 Buff", style="Small.TButton", command=self._buff_login)
        self.b_login.grid(row=0, column=2, padx=(6, 0))
        self.v_cookie.trace_add("write", lambda *a: self._sync_mode())
        ttk.Label(c, text="Cookie 等同登入憑證，請勿分享。",
                  style="Muted.Card.TLabel", wraplength=W - 80).grid(row=3, column=0, sticky="w", pady=(4, 0))

        ttk.Label(c, text="飾品清單（一行一個，與 Steam 名稱完全一致）", style="Muted.Card.TLabel",
                  wraplength=W - 80).grid(row=4, column=0, sticky="w", pady=(8, 2))
        tf = tk.Frame(c, bg=BORDER, padx=1, pady=1)
        tf.grid(row=5, column=0, sticky="ew")
        self.t_names = tk.Text(tf, height=3, width=10, wrap="none", bg=FIELD, fg=FG, insertbackground=FG, relief="flat",
                               font=self.f_body, selectbackground=SEL, padx=6, pady=4, borderwidth=0)
        self.t_names.insert("1.0", self.cfg["names_text"])
        self.t_names.pack(fill="both", expand=True)
        bf = ttk.Frame(c, style="Card.TFrame")
        bf.grid(row=6, column=0, sticky="ew", pady=(6, 0))
        ttk.Button(bf, text="匯入 .txt", style="Small.TButton", command=self._import).pack(side="left")
        ttk.Button(bf, text="載入範例", style="Small.TButton", command=self._load_sample).pack(side="left", padx=6)
        self.b_presets = ttk.Button(bf, text="匯入分類 ▾", style="Small.TButton")
        self.m_presets = gui_presets.build_menu(self, self.b_presets)
        self.b_presets.configure(command=lambda: self.m_presets.tk_popup(
            self.b_presets.winfo_rootx(), self.b_presets.winfo_rooty() + self.b_presets.winfo_height()))
        self.b_presets.pack(side="left", padx=(0, 6))
        ttk.Button(bf, text="清除", style="Small.TButton",
                   command=lambda: self.t_names.delete("1.0", "end")).pack(side="left")

        # --- 篩選 ---
        c = self._card(left, "篩選", 1)
        c.columnconfigure(1, weight=1)
        c.columnconfigure(4, weight=1)
        ttk.Label(c, text="買入價區間 (NT$)", style="Card.TLabel").grid(row=0, column=0, sticky="w")
        pr = ttk.Frame(c, style="Card.TFrame")
        pr.grid(row=0, column=1, columnspan=4, sticky="e")
        self._entry(pr, "min_price", 7).pack(side="left")
        ttk.Label(pr, text="～", style="Muted.Card.TLabel").pack(side="left", padx=6)
        self._entry(pr, "max_price", 7).pack(side="left")
        ttk.Label(c, text="最少在售數", style="Card.TLabel").grid(row=1, column=0, sticky="w", pady=(8, 0))
        self._entry(c, "min_listings", 6, spin=(0, 100000, 1)).grid(row=1, column=1, sticky="w", padx=(8, 0), pady=(8, 0))
        ttk.Label(c, text="Buff 頁數", style="Card.TLabel").grid(row=1, column=3, sticky="e", padx=(8, 0), pady=(8, 0))
        self._entry(c, "buff_pages", 5, spin=(1, 50, 1)).grid(row=1, column=4, sticky="e", padx=(8, 0), pady=(8, 0))
        ttk.Label(c, text="Buff 最多查幾件", style="Card.TLabel").grid(row=2, column=0, sticky="w", pady=(8, 0))
        self._entry(c, "max_items", 6, spin=(1, 5000, 10)).grid(row=2, column=1, sticky="w", padx=(8, 0), pady=(8, 0))

        # --- 比較基準 ---
        c = self._card(left, "比較基準", 2)
        ttk.Label(c, text="比較基準（直充=100折）", style="Card.TLabel").grid(row=0, column=0, sticky="w")
        self._entry(c, "direct_discount", 7).grid(row=0, column=1, sticky="w", padx=(10, 6))
        ttk.Label(c, text="折", style="Muted.Card.TLabel").grid(row=0, column=2, sticky="w")
        ttk.Label(c, text="填 100 = 直接儲值原價；若你能用折扣買到餘額，填那個折數", style="Muted.Card.TLabel",
                  wraplength=int(300 * self.scale)).grid(row=99, column=0, columnspan=3, sticky="w", pady=(8, 0))
        c.columnconfigure(2, weight=1)
        ttk.Label(c, text="匯率 (USD→TWD)", style="Card.TLabel").grid(row=1, column=0, sticky="w", pady=(8, 0))
        self._entry(c, "fx_rate", 8).grid(row=1, column=1, sticky="w", padx=(10, 6), pady=(8, 0))
        self.b_fx = ttk.Button(c, text="更新", style="Small.TButton", width=5, command=self._refresh_fx)
        self.b_fx.grid(row=1, column=2, sticky="e", pady=(8, 0))
        fr = ttk.Frame(c, style="Card.TFrame")
        fr.grid(row=2, column=0, columnspan=3, sticky="ew", pady=(2, 0))
        self.v_fx_auto = tk.BooleanVar(value=bool(self.cfg["fx_auto"]))
        ttk.Checkbutton(fr, text="自動取得", variable=self.v_fx_auto, style="Card.TCheckbutton").pack(side="left")
        self.lbl_fx = ttk.Label(fr, text="", style="Muted.Card.TLabel")
        self.lbl_fx.pack(side="left", padx=(8, 0))
        ttk.Label(c, text="銀行海外刷卡費 %", style="Card.TLabel").grid(row=3, column=0, sticky="w", pady=(8, 0))
        self._entry(c, "card_fee", 8).grid(row=3, column=1, sticky="w", padx=(10, 6), pady=(8, 0))
        ttk.Label(c, text="僅刷卡時計入", style="Muted.Card.TLabel").grid(row=3, column=2, columnspan=2, sticky="w", pady=(8, 0))
        ttk.Label(c, text="Steam 手續費 %", style="Card.TLabel").grid(row=4, column=0, sticky="w", pady=(8, 0))
        self._entry(c, "steam_fee_pct", 8).grid(row=4, column=1, sticky="w", padx=(10, 6), pady=(8, 0))
        ttk.Label(c, text="賣出實拿用", style="Muted.Card.TLabel").grid(row=4, column=2, sticky="w", pady=(8, 0))
        ttk.Label(c, text="CS2 手續費 %", style="Card.TLabel").grid(row=5, column=0, sticky="w", pady=(8, 0))
        self._entry(c, "cs2_fee_pct", 8).grid(row=5, column=1, sticky="w", padx=(10, 6), pady=(8, 0))
        ttk.Label(c, text="預設 5 + 10", style="Muted.Card.TLabel").grid(row=5, column=2, sticky="w", pady=(8, 0))
        self.vars["fx_rate"].trace_add("write", self._fx_edited)

        # --- 儲值手續費 ---
        c = self._card(left, "儲值手續費", 3)
        ttk.Label(c, text="每次儲值金額 (USD)", style="Card.TLabel").grid(row=0, column=0, sticky="w")
        self._entry(c, "deposit_usd", 8).grid(row=0, column=1, sticky="w", padx=(10, 6))
        ttk.Label(c, text="固定費攤在此金額上", style="Muted.Card.TLabel").grid(row=0, column=2, sticky="w")
        self.v_method, self.fee_ent = {}, {}
        for i, (plat, label) in enumerate((("cm", "CS.MONEY"), ("buff", "Buff"))):
            base = 1 + i * 3
            ttk.Label(c, text=label, style="Heading.Card.TLabel").grid(row=base, column=0, sticky="w", pady=(10, 0))
            var = tk.StringVar(value=METHODS.get(self.cfg.get(plat + "_method"), "刷卡"))
            cb = ttk.Combobox(c, textvariable=var, values=list(METHODS.values()), state="readonly", width=10)
            cb.grid(row=base, column=1, columnspan=2, sticky="w", padx=(10, 0), pady=(10, 0))
            self.v_method[plat] = var
            f1 = ttk.Frame(c, style="Card.TFrame")
            f1.grid(row=base + 1, column=0, columnspan=3, sticky="w", pady=(4, 0))
            ttk.Label(f1, text="刷卡 %", style="Card.TLabel").pack(side="left")
            e1 = self._entry(f1, plat + "_card_pct", 5)
            e1.pack(side="left", padx=(6, 8))
            ttk.Label(f1, text="+ US$", style="Card.TLabel").pack(side="left")
            e2 = self._entry(f1, plat + "_card_fixed", 5)
            e2.pack(side="left", padx=(6, 0))
            f2 = ttk.Frame(c, style="Card.TFrame")
            f2.grid(row=base + 2, column=0, columnspan=3, sticky="w", pady=(4, 0))
            ttk.Label(f2, text="加密貨幣 %", style="Card.TLabel").pack(side="left")
            e3 = self._entry(f2, plat + "_crypto_pct", 5)
            e3.pack(side="left", padx=(6, 0))
            self.fee_ent[plat] = (e1, e2, e3)
            var.trace_add("write", lambda *a, p=plat: self._sync_fee(p))
            self._sync_fee(plat)

        # --- 進階 ---
        c = self._card(left, "進階", 4)
        c.columnconfigure(0, weight=1)
        r = ttk.Frame(c, style="Card.TFrame")
        r.grid(row=0, column=0, sticky="ew")
        ttk.Label(r, text="請求間隔(秒)", style="Card.TLabel").pack(side="left")
        self._entry(r, "steam_interval", 5, spin=(1, 60, 0.5)).pack(side="left", padx=(6, 10))
        self.v_cm = tk.BooleanVar(value=self.cfg["use_csmoney"])
        self.v_buff = tk.BooleanVar(value=self.cfg["use_buff"])
        ttk.Checkbutton(r, text="CS.MONEY", variable=self.v_cm, style="Card.TCheckbutton").pack(side="left")
        ttk.Checkbutton(r, text="Buff", variable=self.v_buff, style="Card.TCheckbutton").pack(side="left", padx=(8, 0))
        ttk.Label(c, text="輸出資料夾", style="Card.TLabel").grid(row=2, column=0, sticky="w", pady=(6, 2))
        of = ttk.Frame(c, style="Card.TFrame")
        of.grid(row=3, column=0, sticky="ew")
        of.columnconfigure(0, weight=1)
        self.v_out = tk.StringVar(value=core.rel_path(core.output_dir(self.cfg)))
        ttk.Entry(of, textvariable=self.v_out).grid(row=0, column=0, sticky="ew")
        ttk.Button(of, text="選擇", style="Small.TButton", command=self._pick_out, width=5).grid(row=0, column=1, padx=(6, 0))


    def _sync_fee(self, plat):
        crypto = METHOD_KEYS.get(self.v_method[plat].get(), "card") == "crypto"
        e1, e2, e3 = self.fee_ent[plat]
        for e in (e1, e2):
            e.config(state="disabled" if crypto else "normal")
        e3.config(state="normal" if crypto else "disabled")

    def _set_err(self, text):
        self.lbl_err.config(text=text)
        if text:
            self.lbl_err.pack(side="left", padx=(16, 0), before=self.lbl_prog)
        else:
            self.lbl_err.pack_forget()

    def _build_right(self, right):
        right.rowconfigure(1, weight=0)
        right.rowconfigure(2, weight=1)
        # 摘要列
        sm = ttk.Frame(right)
        sm.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        self.tiles = {}
        for i, (k, t) in enumerate((("n", "顯示件數"), ("good", "比直充划算"), ("best", "最佳折數"), ("time", "耗時"))):
            sm.columnconfigure(i, weight=2 if k in ("best", "n") else 1, uniform="t" if k not in ("best", "n") else "")
            f = tk.Frame(sm, bg=PANEL, highlightthickness=1, highlightbackground=BORDER)
            f.grid(row=0, column=i, sticky="ew", padx=(0 if i == 0 else 8, 0))
            tk.Label(f, text=t, bg=PANEL, fg=MUTED, font=self.f_small).pack(anchor="w", padx=12, pady=(8, 0))
            v = tk.Label(f, text="—", bg=PANEL, fg=FG, font=self.f_big, anchor="w")
            v.pack(anchor="w", padx=12)
            sub = tk.Label(f, text=" ", bg=PANEL, fg=MUTED, font=self.f_small, anchor="w")
            sub.pack(anchor="w", padx=12, pady=(0, 8), fill="x")
            self.tiles[k] = (v, sub)

        # 篩選列
        fb = tk.Frame(right, bg=PANEL, highlightthickness=1, highlightbackground=BORDER)
        fb.grid(row=1, column=0, sticky="ew", pady=(0, 8))
        fi = ttk.Frame(fb, style="Card.TFrame")
        fi.pack(fill="x", padx=12, pady=7)
        self.v_good = tk.BooleanVar(value=False)
        ttk.Checkbutton(fi, text="只顯示比直充划算", variable=self.v_good, style="Card.TCheckbutton",
                        command=self._apply_filter).pack(side="left")
        ttk.Label(fi, text="搜尋", style="Card.TLabel").pack(side="left", padx=(18, 6))
        self.v_search = tk.StringVar()
        self.v_search.trace_add("write", lambda *a: self._apply_filter())
        ttk.Entry(fi, textvariable=self.v_search, width=24).pack(side="left")
        ttk.Label(fi, text="最佳平台", style="Card.TLabel").pack(side="left", padx=(18, 6))
        self.v_plat = tk.StringVar(value=PLAT_FILTER[0])
        cb = ttk.Combobox(fi, textvariable=self.v_plat, values=PLAT_FILTER, state="readonly", width=10)
        cb.pack(side="left")
        cb.bind("<<ComboboxSelected>>", lambda e: self._apply_filter())
        ttk.Button(fi, text="清除篩選", style="Small.TButton", command=self._clear_filter).pack(side="right")
        ttk.Button(fi, text="划算項目全加入清單", style="Small.TButton",
                   command=self._add_good_to_list).pack(side="right", padx=(0, 8))

        # 結果表
        box = tk.Frame(right, bg=PANEL, highlightthickness=1, highlightbackground=BORDER)
        box.grid(row=2, column=0, sticky="nsew")
        box.rowconfigure(0, weight=1)
        box.columnconfigure(0, weight=1)
        self.show_detail = False
        self.tree = ttk.Treeview(box, columns=ALL_COLS, displaycolumns=MAIN_COLS, show="tree headings", selectmode="browse")
        self.tree.heading("#0", text="")
        self.tree.column("#0", width=int(60 * self.scale), minwidth=int(60 * self.scale), stretch=False, anchor="center")
        for key, title, w, anc in COLS:
            self.tree.heading(key, text=title, anchor="e" if key in NUMERIC else ("w" if anc == "w" else "center"),
                              command=lambda k=key: self._sort(k))
            self.tree.column(key, width=int(w * self.scale), anchor=anc, stretch=(key == "name"), minwidth=int((180 if key == "name" else 50) * self.scale))
        for g, a, b_ in (("good", GOOD_A, GOOD_B), ("bad", BAD_A, BAD_B), ("none", ROW_A, ROW_B)):
            self.tree.tag_configure(g + "0", background=a)
            self.tree.tag_configure(g + "1", background=b_)
        self.tree.tag_configure("good0", foreground="#d7f7e3")
        self.tree.tag_configure("good1", foreground="#d7f7e3")
        self.tree.tag_configure("bad0", foreground="#f3c4c8")
        self.tree.tag_configure("bad1", foreground="#f3c4c8")
        vs = ttk.Scrollbar(box, orient="vertical", command=self.tree.yview)
        hs = self.hs = ttk.Scrollbar(box, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=vs.set, xscrollcommand=hs.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        vs.grid(row=0, column=1, sticky="ns")
        hs.grid(row=1, column=0, sticky="ew")
        hs.grid_remove()
        self.empty = tk.Label(box, text="尚無結果\n在左側輸入飾品清單後按「開始比價」\n綠色列 = 比直充划算　紅色列 = 不如直充　雙擊列開啟 Steam 頁面",
                              bg=ROW_A, fg=MUTED, font=self.f_body, justify="center")
        self.empty.place(relx=0.5, rely=0.5, anchor="center")
        self.tree.bind("<Double-1>", self._open_steam)
        self.row_menu = tk.Menu(self.tree, tearoff=0)
        self.row_menu.add_command(label="加入清單", command=self._add_selected_to_list)
        self.row_menu.add_command(label="開啟 Steam 頁面", command=lambda: self._open_steam(None))
        self.row_menu.add_command(label="複製英文名稱", command=self._copy_selected_name)
        self.tree.bind("<Button-3>", self._row_menu)
        self.tree.bind("<<TreeviewSelect>>", self._on_select)
        ph = Image.new("RGBA", (self.th, self.th), (48, 53, 63, 255))
        self.thumb_ph = ImageTk.PhotoImage(ph)

        # 記錄列
        lh = ttk.Frame(right)
        lh.grid(row=3, column=0, sticky="ew", pady=(8, 2))
        self.b_log = ttk.Button(lh, text="▼ 記錄", style="Small.TButton", command=self._toggle_log)
        self.b_log.pack(side="left")
        self.b_detail = ttk.Button(lh, text="顯示詳細欄位", style="Small.TButton", command=self._toggle_detail)
        self.b_detail.pack(side="left", padx=(8, 0))
        ttk.Button(lh, text="輸出資料夾", style="Small.TButton", command=self._open_out).pack(side="right")
        self.b_html = ttk.Button(lh, text="開啟 HTML 報告", style="Small.TButton", command=self._open_html, state="disabled")
        self.b_html.pack(side="right", padx=(0, 6))

        # 下方：詳細資料（左）＋ 記錄（右）
        bot = ttk.Frame(right)
        bot.grid(row=4, column=0, sticky="ew")
        bot.columnconfigure(1, weight=1)
        bot.rowconfigure(0, weight=1)
        self._build_detail(bot)
        self.lf = tk.Frame(bot, bg=BORDER, padx=1, pady=1)
        self.lf.grid(row=0, column=1, sticky="nsew", padx=(8, 0))
        self.lf.columnconfigure(0, weight=1)
        self.lf.rowconfigure(0, weight=1)
        self.t_log = tk.Text(self.lf, height=6, state="disabled", wrap="word", bg=FIELD, fg=MUTED,
                             font=self.f_mono, relief="flat", borderwidth=0, padx=8, pady=6, selectbackground=SEL)
        self.t_log.grid(row=0, column=0, sticky="nsew")
        ls = ttk.Scrollbar(self.lf, command=self.t_log.yview)
        ls.grid(row=0, column=1, sticky="ns")
        self.t_log.config(yscrollcommand=ls.set)

    def _build_detail(self, parent):
        H = self.pv + int(24 * self.scale)
        self.det = tk.Frame(parent, bg=PANEL, highlightthickness=1, highlightbackground=BORDER,
                            width=int(560 * self.scale), height=H)
        self.det.grid(row=0, column=0, sticky="ns")
        self.det.grid_propagate(False)
        self.det.pack_propagate(False)
        pf = tk.Frame(self.det, bg=ROW_A, width=self.pv, height=self.pv)
        pf.pack(side="left", padx=12, pady=12)
        pf.pack_propagate(False)
        self.lbl_prev = tk.Label(pf, text="", bg=ROW_A, fg=MUTED, font=self.f_small)
        self.lbl_prev.pack(fill="both", expand=True)
        tx = tk.Frame(self.det, bg=PANEL)
        tx.pack(side="left", fill="both", expand=True, padx=(0, 12), pady=12)
        self.lbl_zh = tk.Label(tx, text="點選結果列查看詳細資料", bg=PANEL, fg=FG, font=self.f_head, anchor="w",
                               justify="left", wraplength=int(300 * self.scale))
        self.lbl_zh.pack(anchor="w", fill="x")
        self.lbl_en = tk.Label(tx, text="", bg=PANEL, fg=MUTED, font=self.f_small, anchor="w", justify="left",
                               wraplength=int(300 * self.scale))
        self.lbl_en.pack(anchor="w", fill="x", pady=(2, 8))
        self.det_rows = tk.Frame(tx, bg=PANEL)
        self.det_rows.pack(anchor="w", fill="x")
        self.det_r = 0
        self.b_addlist = ttk.Button(tx, text="＋ 加入清單", style="Small.TButton", command=self._add_selected_to_list,
                                    state="disabled")
        self.b_addlist.pack(anchor="w", pady=(8, 0))

    def _show_detail(self, r):
        self.b_addlist.config(state="normal")
        self.lbl_zh.config(text=core.display_name(r))
        self.lbl_en.config(text=r["name"])
        for w in self.det_rows.winfo_children():
            w.destroy()
        self.det_r = 0

        def line(label, price, extra, url):
            rr = self.det_r
            tk.Label(self.det_rows, text=label, bg=PANEL, fg=MUTED, font=self.f_small, width=11, anchor="w").grid(row=rr, column=0, sticky="w")
            tk.Label(self.det_rows, text=price, bg=PANEL, fg=FG, font=self.f_body, anchor="w").grid(row=rr, column=1, sticky="w", padx=(0, 8))
            tk.Label(self.det_rows, text=extra, bg=PANEL, fg=MUTED, font=self.f_small, anchor="w").grid(row=rr, column=2, sticky="w", padx=(0, 8))
            if url:
                l = tk.Label(self.det_rows, text="開啟", bg=PANEL, fg=ACCENT, font=(self.F, 9, "underline"), cursor="hand2")
                l.grid(row=rr, column=3, sticky="w")
                l.bind("<Button-1>", lambda e, u=url: webbrowser.open(u))
            self.det_r += 1

        def money(v):
            return f"NT$ {int(round(v)):,}" if v is not None else "—"
        line("Steam 買家價", money(r["steam_buyer"]), f"實拿 {money(r['steam_net'])}", core.steam_listing_url(r["name"]))
        d = r["cm_disc"]
        line("CS.MONEY", money(r["cm_price"]), f"折數 {d:.2f}" if d is not None else "無報價", core.cm_url(r["name"]))
        d = r["buff_disc"]
        line("Buff", money(r["buff_price"]), f"折數 {d:.2f}" if d is not None else "無報價",
             f"https://buff.market/market/goods/{r['buff_id']}" if r.get("buff_id") else None)
        if r["best_disc"] is not None:
            tk.Label(self.det_rows, text=f"最佳：{r['best']}　{r['best_disc']:.2f} 折　比直充省 {r['save_pct']:.1f}%",
                     bg=PANEL, fg=GOOD if r["verdict"] == "good" else BAD, font=self.f_body).grid(
                row=self.det_r, column=0, columnspan=4, sticky="w", pady=(8, 0))
        h = r["name"]
        if h in self.prev_pil:
            if h not in self.prev_tk:
                self.prev_tk[h] = ImageTk.PhotoImage(self.prev_pil[h])
            self.lbl_prev.config(image=self.prev_tk[h], text="")
        else:
            self.lbl_prev.config(image="", text="載入中…")
            self._want_img(r)

    def _build_status(self):
        sb = tk.Frame(self, bg=PANEL)
        sb.grid(row=2, column=0, sticky="ew")
        tk.Frame(sb, bg=BORDER, height=1).pack(fill="x")
        inner = tk.Frame(sb, bg=PANEL)
        inner.pack(fill="x", padx=16, pady=6)
        self.lbl_status = ttk.Label(inner, text="就緒", style="Status.TLabel")
        self.lbl_status.pack(side="left")
        self.lbl_err = tk.Label(inner, text="", bg=PANEL, fg="#f87171", font=(self.F, 9, "bold"))
        self.lbl_prog = ttk.Label(inner, text="", style="Status.TLabel")
        self.lbl_prog.pack(side="right")
        self.lbl_names = ttk.Label(inner, text="", style="Status.TLabel")
        self.lbl_names.pack(side="right", padx=(0, 16))
        self.pb = ttk.Progressbar(inner, mode="determinate", length=int(220 * self.scale))
        self.pb.pack(side="right", padx=12)

    def _toggle_detail(self):
        self.show_detail = not self.show_detail
        self.tree.configure(displaycolumns=ALL_COLS if self.show_detail else MAIN_COLS)
        if self.show_detail:
            self.hs.grid()
        else:
            self.hs.grid_remove()
        self.b_detail.config(text="隱藏詳細欄位" if self.show_detail else "顯示詳細欄位")

    def _on_select(self, _e):
        sel = self.tree.selection()
        if not sel:
            return
        r = self.row_by_iid.get(sel[0])
        if not r:
            return
        self._show_detail(r)
        if self.worker and self.worker.is_alive():
            return
        f = lambda v: f"{int(round(v)):,}" if v is not None else "—"
        self.lbl_status.config(text=f"{core.display_name(r)} ／ {r['name']}　｜　最佳 {r['best'] or '—'}　買入 NT$ {f(r.get('best_price'))}"
                                    f"　實拿 NT$ {f(r['steam_net'])}　折數 {core._f(r['best_disc'], 2) or '—'}")

    def _toggle_log(self):
        self.log_open = not self.log_open
        if self.log_open:
            self.lf.grid()
            self.b_log.config(text="▼ 記錄")
        else:
            self.lf.grid_remove()
            self.b_log.config(text="▶ 記錄")

    # ---------- 匯率 ----------
    def _fx_edited(self, *a):
        if not self._fx_setting:  # 使用者手動改匯率 -> 關閉自動
            self.v_fx_auto.set(False)
            self.lbl_fx.config(text="使用手動匯率")

    def _set_fx(self, rate, src):
        self._fx_setting = True
        self.vars["fx_rate"].set(f"{rate:.4f}")
        self._fx_setting = False
        self.lbl_fx.config(text=f"來源：{src}")
        self.lbl_rate.config(text=f"1 USD = {rate:.4f} TWD　{src}")

    def _refresh_fx(self):
        self.b_fx.config(state="disabled")
        self.lbl_fx.config(text="取得中…")

        def go():
            rate, src = core.fetch_fx_rate(lambda m: None)
            self.q.put(("fx_manual", rate, src))
        threading.Thread(target=go, daemon=True).start()

    # ---------- 小功能 ----------
    def _toggle_cookie(self):
        shown = self.e_cookie.cget("show") == ""
        self.e_cookie.config(show="•" if shown else "")
        self.b_show.config(text="顯示" if shown else "隱藏")

    def _buff_login(self):
        if getattr(self, "_login_busy", False):
            return
        self._login_busy = True
        self.b_login.config(state="disabled", text="登入中…")

        def go():
            res = buff_login.login_via_subprocess()
            self.after(0, lambda: self._buff_login_done(res))
        threading.Thread(target=go, daemon=True).start()

    def _buff_login_done(self, res):
        self._login_busy = False
        self.b_login.config(state="normal", text="登入 Buff")
        if not res.get("ok"):
            msg = res.get("error") or "沒有取得 cookie（尚未登入就關閉視窗）"
            messagebox.showinfo("登入 Buff", msg)
            return
        if not res.get("verified"):
            if not messagebox.askyesno("登入 Buff", "無法確認已登入 Buff，仍要使用取得的 cookie 嗎？", default="no"):
                return
        self.v_cookie.set(res["cookie"])
        self.v_mode.set("buff")
        try:
            cfg = self._read_cfg_silent()
            if cfg:
                core.save_config(cfg)
        except Exception:
            pass
        self.log(f"已取得 cookie（{res.get('count', 0)} 個）")
        messagebox.showinfo("登入 Buff", f"已取得 cookie（{res.get('count', 0)} 個），已切換到 Buff 登入模式。")

    def _sync_mode(self):
        has = bool(self.v_cookie.get().strip())
        self.r_buff.config(state="normal" if has else "disabled")
        if not has:
            self.v_mode.set("list")

    def _import(self):
        p = filedialog.askopenfilename(title="匯入清單", filetypes=[("文字檔", "*.txt"), ("全部", "*.*")])
        if not p:
            return
        try:
            with open(p, encoding="utf-8-sig") as f:
                txt = f.read()
        except UnicodeDecodeError:
            with open(p, encoding="cp950", errors="replace") as f:
                txt = f.read()
        self.t_names.delete("1.0", "end")
        self.t_names.insert("1.0", txt)
        self.v_mode.set("list")

    def _load_sample(self):
        try:
            with open(core.resource_path("清單範例.txt"), encoding="utf-8-sig") as f:
                txt = f.read()
        except OSError:
            self._err("找不到 清單範例.txt")
            return
        self.t_names.delete("1.0", "end")
        self.t_names.insert("1.0", txt)

    def _pick_out(self):
        d = filedialog.askdirectory(title="選擇輸出資料夾")
        if d:
            self.v_out.set(core.rel_path(d))

    def _open_path(self, p):
        try:
            os.startfile(p)
        except Exception as e:
            self._err(f"無法開啟：{e}")

    def _open_html(self):
        if self.last_html and os.path.exists(self.last_html):
            self._open_path(self.last_html)

    def _open_out(self):
        d = core.output_dir({"output_dir": self.v_out.get()})
        os.makedirs(d, exist_ok=True)
        self._open_path(d)

    def log(self, msg):
        self.q.put(("log", msg))

    # ---------- 驗證 ----------
    def _err(self, msg, keys=()):
        self._set_err(("⚠ " + msg) if msg else "")
        for k, e in self.entries.items():
            base = "TSpinbox" if isinstance(e, ttk.Spinbox) else "TEntry"
            e.config(style=("Err." + base) if k in keys else base)

    def _clear_err(self, key):
        e = self.entries.get(key)
        if e is not None and str(e.cget("style")).startswith("Err."):
            e.config(style="TSpinbox" if isinstance(e, ttk.Spinbox) else "TEntry")
        if not any(str(x.cget("style")).startswith("Err.") for x in self.entries.values()):
            self._set_err("")

    def _read_cfg(self):
        cfg = dict(self.cfg)
        cfg["cookie"] = self.v_cookie.get().strip()
        cfg["mode"] = self.v_mode.get()
        spec = [("direct_discount", "比較基準", float), ("min_price", "最低價", float), ("max_price", "最高價", float),
                ("fx_rate", "匯率", float), ("card_fee", "刷卡手續費", float),
                ("steam_fee_pct", "Steam 手續費", float), ("cs2_fee_pct", "CS2 手續費", float), ("min_listings", "最少在售數", int), ("buff_pages", "Buff 頁數", int),
                ("max_items", "最多查幾件", int), ("steam_interval", "Steam 請求間隔", float)]
        spec += [(k, lb, float) for k, lb in FEE_FIELDS]
        bad = []
        for k, label, typ in spec:
            try:
                x = float(self.vars[k].get().strip())
                cfg[k] = int(x) if typ is int else x
            except ValueError:
                bad.append((k, label))
        if bad:
            self._err("請輸入有效數字：" + "、".join(b[1] for b in bad), [b[0] for b in bad])
            return None
        if cfg["direct_discount"] <= 0:
            self._err("比較基準必須大於 0（100 代表直充原價）", ["direct_discount"])
            return None
        if cfg["min_price"] < 0 or cfg["max_price"] < 0:
            self._err("價格不能為負數", ["min_price", "max_price"])
            return None
        if cfg["min_price"] > cfg["max_price"]:
            self._err("最低價不能大於最高價", ["min_price", "max_price"])
            return None
        if cfg["fx_rate"] <= 0:
            self._err("匯率必須大於 0", ["fx_rate"])
            return None
        if not 0 <= cfg["card_fee"] <= 30:
            self._err("刷卡手續費請輸入 0～30 之間的數字", ["card_fee"])
            return None
        for k, label in (("steam_fee_pct", "Steam 手續費"), ("cs2_fee_pct", "CS2 手續費")):
            if not 0 <= cfg[k] <= 50:
                self._err(f"{label} 請輸入 0～50 之間的數字", [k])
                return None
        if cfg["deposit_usd"] <= 0:
            self._err("每次儲值金額必須大於 0", ["deposit_usd"])
            return None
        for k, label in FEE_FIELDS[1:]:
            if not 0 <= cfg[k] <= (1000 if k.endswith("fixed") else 30):
                self._err(f"{label} 請輸入 {'0 以上的美元金額' if k.endswith('fixed') else '0～30 之間的數字'}", [k])
                return None
        for plat in ("cm", "buff"):
            cfg[plat + "_method"] = METHOD_KEYS.get(self.v_method[plat].get(), "card")
        cfg["fx_auto"] = bool(self.v_fx_auto.get())
        cfg["currency"] = "TWD"
        if cfg["steam_interval"] <= 0:
            self._err("Steam 請求間隔必須大於 0 秒", ["steam_interval"])
            return None
        cfg["use_csmoney"] = self.v_cm.get()
        cfg["use_buff"] = self.v_buff.get()
        out = self.v_out.get().strip()
        cfg["output_dir"] = "" if core.output_dir({"output_dir": out}) == core.output_dir({"output_dir": ""}) else out
        cfg["names_text"] = self.t_names.get("1.0", "end").strip()
        return cfg

    # ---------- 執行 ----------
    def _start(self):
        self._err("")
        self._set_err("")
        cfg = self._read_cfg()
        if cfg is None:
            return
        login = cfg["mode"] == "buff" and cfg["cookie"]
        names = core.parse_names(cfg["names_text"])
        if not login and not names:
            self._err("清單是空的：請輸入飾品名稱、匯入 .txt，或按「載入範例」。")
            return
        db = cs_names.get_db()
        if not login and not db.ready and any(cs_names.has_cjk(n) for n in names):
            self._err("中文名稱資料還在下載，請稍候再試，或先改用英文名稱。" if db.loading else
                      "尚未取得中文名稱資料（可能是離線），請改用英文名稱。")
            return
        if not cfg["use_csmoney"] and not cfg["use_buff"]:
            self._err("至少要勾選一個平台（CS.MONEY 或 Buff）。")
            return
        try:
            core.save_config(cfg)
        except OSError as e:
            self.log(f"無法儲存設定: {e}")
        self.cfg = cfg
        self.cancel.clear()
        self.tree.delete(*self.tree.get_children())
        self.empty.place_forget()
        self.rows, self.view = [], []
        self.row_by_iid, self.iid_by_hash = {}, {}
        self.last_html = None
        self.t0 = time.time()
        for k in self.tiles:
            self.tiles[k][0].config(text="…", fg=MUTED)
            self.tiles[k][1].config(text=" ")
        self.b_html.config(state="disabled")
        self.b_start.config(state="disabled", text="執行中…")
        self.b_cancel.config(state="normal")
        self.pb.config(value=0, maximum=max(1, len(names)))
        self.lbl_status.config(text="執行中…")
        self.lbl_prog.config(text="")
        self.worker = threading.Thread(target=self._work, args=(cfg, names), daemon=True)
        self.worker.start()

    def _cancel(self):
        self.cancel.set()
        self.lbl_status.config(text="取消中…")

    def _work(self, cfg, names):
        try:
            cfg.pop("_fx_rate", None)
            rate, src = core.resolve_fx(cfg, self.log)
            cfg["_fx_rate"], cfg["_fx_src"] = rate, src
            if cfg.get("fx_auto") and src.endswith("即時"):
                cfg["fx_rate"] = rate
            self.q.put(("fx", rate, src))
            rows = core.run_scan(cfg, names, log=self.log,
                                 progress=lambda d, t, s: self.q.put(("progress", d, t, s)),
                                 cancel=self.cancel)
            pc = ph = None
            if rows:
                pc, ph = core.write_reports(rows, cfg)
            self.q.put(("done", rows, pc, ph))
        except core.Cancelled:
            self.q.put(("cancelled",))
        except core.BuffAuthError:
            self.q.put(("error", "Cookie 無效或過期：Buff 回應 Login Required。請重新複製你的 Buff Cookie。"))
        except Exception as e:  # noqa
            self.q.put(("error", f"發生錯誤：{e!r}"))

    def _poll(self):
        try:
            while True:
                m = self.q.get_nowait()
                k = m[0]
                if k == "log":
                    self.t_log.config(state="normal")
                    self.t_log.insert("end", m[1] + "\n")
                    self.t_log.see("end")
                    self.t_log.config(state="disabled")
                elif k == "names":
                    self.lbl_names.config(text=m[1])
                elif k == "img":
                    self._on_img(m[1], m[2], m[3])
                elif k == "fx":
                    self._set_fx(m[1], m[2])
                elif k == "fx_manual":
                    self.b_fx.config(state="normal")
                    if m[1]:
                        self._set_fx(m[1], m[2] + " 即時")
                        self.v_fx_auto.set(True)
                    else:
                        self.lbl_fx.config(text="自動取得失敗，沿用目前數值")
                elif k == "progress":
                    _, d, t, s = m
                    self.pb.config(maximum=max(1, t), value=d)
                    self.lbl_status.config(text=f"執行中：{s}")
                    self.lbl_prog.config(text=f"{d} / {t}")
                elif k == "done":
                    _, rows, pc, ph = m
                    self.rows = rows
                    self._fill(rows)
                    self.last_html = ph
                    self._summary(rows)
                    self._update_count()
                    try:
                        core.save_config(self.cfg)
                    except OSError:
                        pass
                    self._finish("完成" + (f"，已輸出 {os.path.basename(ph)}" if ph else "，沒有符合條件的結果"))
                    if ph:
                        self.b_html.config(state="normal")
                        self.log(f"CSV : {core.rel_path(pc)}\nHTML: {core.rel_path(ph)}")
                elif k == "cancelled":
                    self._finish("已取消")
                    self._reset_tiles()
                    self.log("已取消")
                elif k == "error":
                    self._finish("失敗")
                    self._reset_tiles()
                    self.log(m[1])
                    self._err(m[1])
        except queue.Empty:
            pass
        self.after(100, self._poll)

    def _finish(self, text):
        self.lbl_status.config(text=text)
        self.b_start.config(state="normal", text="▶  開始比價")
        self.b_cancel.config(state="disabled")
        if not self.tree.get_children() and not self.rows:
            self.empty.place(relx=0.5, rely=0.5, anchor="center")

    def _reset_tiles(self):
        for k in self.tiles:
            self.tiles[k][0].config(text="—", fg=FG)
            self.tiles[k][1].config(text=" ")

    def _summary(self, rows):
        el = time.time() - self.t0
        good = [r for r in rows if r.get("verdict") == "good"]
        scored = [r for r in rows if r.get("best_disc") is not None]
        self.tiles["good"][0].config(text=str(len(good)), fg=GOOD if good else FG)
        self.tiles["good"][1].config(text=f"優於直充 {self.cfg['direct_discount']:g} 折")
        if scored:
            b = min(scored, key=lambda r: r["best_disc"])
            col = GOOD if b.get("verdict") == "good" else BAD
            self.tiles["best"][0].config(text=f"{b['best_disc']:.2f} 折", fg=col)
            nm = core.display_name(b)
            self.tiles["best"][1].config(text=nm if len(nm) <= 34 else nm[:33] + "…")
        else:
            self.tiles["best"][0].config(text="—", fg=FG)
            self.tiles["best"][1].config(text="無可比較資料")
        self.tiles["time"][0].config(text=f"{int(el // 60)}:{int(el % 60):02d}" if el >= 60 else f"{el:.1f} 秒", fg=FG)
        self.tiles["time"][1].config(text="分:秒" if el >= 60 else " ")

    # ---------- 結果表 ----------
    @staticmethod
    def _sort_val(r, key):
        if key == "name":
            return core.display_name(r).lower()
        if key == "en":
            return r["name"].lower()
        v = r.get(key)
        return v.lower() if isinstance(v, str) else v

    def _fill(self, rows):
        """載入新結果：self.rows 保留完整資料與排序；篩選只影響 self.view。"""
        self.rows = list(rows)
        self.sort_key = None
        self.prev_pil.clear()
        self.prev_tk.clear()
        self._apply_filter()

    def _filtered(self):
        q = self.v_search.get().strip().lower()
        good = self.v_good.get()
        plat = self.v_plat.get()
        out = []
        for r in self.rows:
            if good and r.get("verdict") != "good":
                continue
            if plat != PLAT_FILTER[0] and r.get("best") != plat:
                continue
            if q and q not in (core.display_name(r) + " " + r["name"]).lower():
                continue
            out.append(r)
        return out

    def _apply_filter(self):
        self.view = self._filtered()
        self._render()
        self._update_count()

    def _clear_filter(self):
        self.v_good.set(False)
        self.v_plat.set(PLAT_FILTER[0])
        self.v_search.set("")
        self._apply_filter()

    def _update_count(self):
        self.tiles["n"][0].config(text=f"顯示 {len(self.view)} / 共 {len(self.rows)} 件" if self.rows else "—", fg=FG)
        flt = self.v_good.get() or self.v_search.get().strip() or self.v_plat.get() != PLAT_FILTER[0]
        self.tiles["n"][1].config(text="已套用篩選" if (flt and self.rows) else " ")

    def _render(self):
        sel_h = None
        cur = self.tree.selection()
        if cur and cur[0] in self.row_by_iid:
            sel_h = self.row_by_iid[cur[0]]["name"]
        self.tree.delete(*self.tree.get_children())
        self.row_by_iid, self.iid_by_hash = {}, {}
        new_sel = None
        for i, r in enumerate(self.view):
            vals = []
            for key, _t, _w, _a in COLS:
                if key == "name":
                    vals.append(core.display_name(r))
                elif key == "en":
                    vals.append(r["name"])
                else:
                    v = r.get(key)
                    vals.append(SRC.get(v, v) if key == "steam_src" else fmt(key, v))
            iid = str(i)
            self.tree.insert("", "end", iid=iid, values=vals, image=self.thumbs.get(r["name"], self.thumb_ph),
                             tags=((r["verdict"] or "none") + str(i % 2),))
            self.row_by_iid[iid] = r
            self.iid_by_hash[r["name"]] = iid
            if r["name"] not in self.thumbs:
                self._want_img(r)
            if r["name"] == sel_h:
                new_sel = iid
        if self.view:
            self.empty.place_forget()
        elif self.rows:
            self.empty.config(text="沒有符合篩選條件的項目\n調整上方篩選或按「清除篩選」")
            self.empty.place(relx=0.5, rely=0.5, anchor="center")
        if new_sel:
            self.tree.selection_set(new_sel)
        self._update_headings()

    def _update_headings(self):
        for key, title in TITLES.items():
            arrow = ""
            if key == self.sort_key:
                arrow = " ▼" if self.sort_rev else " ▲"
            self.tree.heading(key, text=title + arrow)

    def _sort(self, key):
        if not self.rows:
            return
        self.sort_rev = (not self.sort_rev) if self.sort_key == key else False
        self.sort_key = key
        full = [r for r in self.rows if self._sort_val(r, key) not in (None, "")]
        empty = [r for r in self.rows if self._sort_val(r, key) in (None, "")]
        full.sort(key=lambda r: self._sort_val(r, key), reverse=self.sort_rev)
        self.rows = full + empty          # 空值永遠放最後；排序存在完整資料上，篩選不會破壞它
        self._apply_filter()

    # ---------- 圖片 ----------
    def _want_img(self, r):
        h = r["name"]
        if h in self.img_req:
            return
        self.img_req.add(h)
        try:
            self.img_pool.submit(self._load_img, h, r.get("img"))
        except RuntimeError:
            pass

    def _load_img(self, h, base):
        try:
            url = None
            if base:
                if not base.startswith("http"):
                    base = cs_names.IMG_PREFIX + base
                url = cs_names.NameDB.sized(base, 360)
            else:
                url = cs_names.steam_icon_fallback(h)
            path = cs_names.fetch_image_file(url)
            if not path:
                self.q.put(("img", h, None, None))
                return
            im = Image.open(path).convert("RGBA")
            w, hh = im.size
            tw = max(1, int(w * self.th / hh))
            thumb = im.resize((tw, self.th), Image.LANCZOS)
            k = min(self.pv / w, self.pv / hh)
            prev = im.resize((max(1, int(w * k)), max(1, int(hh * k))), Image.LANCZOS)
            self.q.put(("img", h, thumb, prev))
        except Exception:  # noqa
            self.q.put(("img", h, None, None))

    def _on_img(self, h, thumb, prev):
        sel = self.tree.selection()
        is_sel = bool(sel and self.row_by_iid.get(sel[0], {}).get("name") == h)
        if thumb is None:
            if is_sel:
                self.lbl_prev.config(image="", text="（無圖片）")
            return
        self.thumbs[h] = ImageTk.PhotoImage(thumb)
        self.prev_pil[h] = prev
        iid = self.iid_by_hash.get(h)
        if iid:
            self.tree.item(iid, image=self.thumbs[h])
        if is_sel:
            self.prev_tk[h] = ImageTk.PhotoImage(prev)
            self.lbl_prev.config(image=self.prev_tk[h], text="")

    # ---------- 名稱資料庫 ----------
    def _names_boot(self):
        db = cs_names.get_db()
        try:
            if db.load_cache():
                age = db.age_days()
                self.q.put(("names", f"中文名稱：{len(db.items):,} 筆（{age:.1f} 天前更新）" if age is not None else "中文名稱：已載入"))
            if db.stale():
                self.q.put(("names", f"中文名稱：更新中…（先用 {len(db.items):,} 筆快取）" if db.ready else "中文名稱：下載中…（首次約需數分鐘）"))
                ok = db.refresh(lambda m: self.q.put(("log", m)), force=True)
                if ok:
                    self.q.put(("names", f"中文名稱：{len(db.items):,} 筆（剛更新）"))
                elif db.ready:
                    self.q.put(("names", f"中文名稱：沿用快取 {len(db.items):,} 筆（更新失敗）"))
                else:
                    self.q.put(("names", "中文名稱：無法取得，使用英文名稱"))
            if cs_names.presets_stale() or not cs_names.load_presets():
                cs_names.refresh_presets(lambda m: self.q.put(("log", m)))
        except Exception as e:  # noqa
            self.q.put(("names", "中文名稱：失敗，使用英文名稱"))
            self.q.put(("log", f"[名稱] 錯誤：{e!r}"))

    # ---------- 清單：從結果加入 / 匯入分類 ----------
    def toast(self, text, ms=4000):
        """狀態列顯示一則短訊息，幾秒後自動清除（只在它還在顯示時才清）。"""
        self.lbl_status.config(text=text)
        self._toast_text = text
        self.after(ms, lambda: self.lbl_status.config(text="就緒")
                   if getattr(self, "_toast_text", None) == text and self.lbl_status.cget("text") == text else None)

    def add_names_to_list(self, names, prefix=None):
        """把 market_hash_name 清單去重後接到清單文字框尾端。回傳新增件數。"""
        cur = self.t_names.get("1.0", "end")
        new_text, added = cp_append(cur, names)
        if added:
            self.t_names.delete("1.0", "end")
            self.t_names.insert("1.0", new_text.rstrip("\n"))
            self.t_names.see("end")
            self.v_mode.set("list")
        skipped = len(names) - added
        if prefix:
            self.toast(f"{prefix}：新增 {added} 件" + (f"，{skipped} 件已在清單中" if skipped else ""))
        return added

    def _selected_row(self):
        sel = self.tree.selection()
        return self.row_by_iid.get(sel[0]) if sel else None

    def _add_selected_to_list(self):
        r = self._selected_row()
        if not r:
            return
        added = self.add_names_to_list([r["name"]])
        self.toast("已加入清單：" + core.display_name(r) if added else "已在清單中：" + core.display_name(r))

    def _add_good_to_list(self):
        rows = [r for r in self.view if r.get("verdict") == "good"]
        if not rows:
            self.toast("目前顯示的項目中沒有比直充划算的")
            return
        names = [r["name"] for r in rows]
        added = self.add_names_to_list(names)
        self.toast(f"已加入清單：{added} 件" + (f"（{len(names) - added} 件已在清單中）" if added < len(names) else "")
                   if added else f"已在清單中：這 {len(names)} 件都已在清單")

    def _copy_selected_name(self):
        r = self._selected_row()
        if r:
            self.clipboard_clear()
            self.clipboard_append(r["name"])
            self.toast("已複製：" + r["name"])

    def _row_menu(self, e):
        iid = self.tree.identify_row(e.y)
        if not iid:
            return
        self.tree.selection_set(iid)
        try:
            self.row_menu.tk_popup(e.x_root, e.y_root)
        finally:
            self.row_menu.grab_release()

    def _open_steam(self, _e):
        sel = self.tree.selection()
        if sel and sel[0] in self.row_by_iid:
            webbrowser.open(core.steam_listing_url(self.row_by_iid[sel[0]]["name"]))

    def _on_close(self):
        try:
            cfg = self._read_cfg_silent()
            if cfg:
                core.save_config(cfg)
        except Exception:
            pass
        self.cancel.set()
        self.img_pool.shutdown(wait=False, cancel_futures=True)
        self.destroy()

    def _read_cfg_silent(self):
        try:
            cfg = dict(self.cfg)
            cfg["cookie"] = self.v_cookie.get().strip()
            cfg["mode"] = self.v_mode.get()
            for k in ("direct_discount", "min_price", "max_price", "steam_interval", "fx_rate", "card_fee", "steam_fee_pct", "cs2_fee_pct") + tuple(k for k, _ in FEE_FIELDS):
                cfg[k] = float(self.vars[k].get())
            for plat in ("cm", "buff"):
                cfg[plat + "_method"] = METHOD_KEYS.get(self.v_method[plat].get(), "card")
            cfg["fx_auto"] = bool(self.v_fx_auto.get())
            cfg["currency"] = "TWD"
            for k in ("min_listings", "buff_pages", "max_items"):
                cfg[k] = int(float(self.vars[k].get()))
            cfg["use_csmoney"], cfg["use_buff"] = self.v_cm.get(), self.v_buff.get()
            out = self.v_out.get().strip()
            cfg["output_dir"] = "" if core.output_dir({"output_dir": out}) == core.output_dir({"output_dir": ""}) else out
            cfg["names_text"] = self.t_names.get("1.0", "end").strip()
            return cfg
        except ValueError:
            return None


def cp_append(text, names):
    return cs_presets.append_to_text(text, names)


def main():
    if len(sys.argv) >= 3 and sys.argv[1] == buff_login.FLAG:   # 登入視窗子行程（不啟動 tkinter）
        sys.exit(buff_login.run_login_window(sys.argv[2]))
    enable_dpi()
    App().mainloop()


if __name__ == "__main__":
    main()
