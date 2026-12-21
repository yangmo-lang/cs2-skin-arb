# -*- coding: utf-8 -*-
"""「匯入分類」選單與選擇視窗（刀 / 手套 / 收藏系列）。邏輯在 cs_presets.py。"""
import tkinter as tk
from tkinter import messagebox, ttk

import cs_names
import cs_presets as cp


def confirm_add(app, label, names, parent=None):
    """顯示『將新增 N 件』確認（>100 件加警告），確認後加入清單。回傳是否已加入。"""
    if not names:
        messagebox.showinfo("匯入分類", "這個條件沒有任何項目。", parent=parent or app)
        return False
    cur = app.t_names.get("1.0", "end")
    new = cp.count_new(cur, names)
    if new == 0:
        messagebox.showinfo("匯入分類", f"「{label}」共 {len(names)} 件，全部都已在清單中。", parent=parent or app)
        return False
    msg = f"「{label}」共 {len(names)} 件，其中 {new} 件不在清單中。\n\n要把這 {new} 件加到清單末端嗎？"
    if new > cp.BIG_WARN:
        msg += f"\n\n⚠ 超過 {cp.BIG_WARN} 件：每件 Steam 查詢約 3 秒，整份清單比價約需 {new * 3 // 60 + 1} 分鐘以上。"
    if not messagebox.askyesno("匯入分類", msg, parent=parent or app):
        return False
    app.add_names_to_list(names, f"已匯入「{label}」")
    return True


def build_menu(app, parent_button):
    """回傳 (menu)。選單項目在按下時才讀 presets，所以資料更新後不用重建。"""
    m = tk.Menu(parent_button, tearoff=0)

    def fill(_e=None):
        m.delete(0, "end")
        p = cs_names.load_presets()
        if not p:
            m.add_command(label="（尚無分類資料，請稍後再試）", state="disabled")
            return
        for key, label, names in cp.simple_presets(p):
            m.add_command(label=f"{label}（{len(names)} 件）",
                          command=lambda l=label, n=names: confirm_add(app, l, n))
        m.add_separator()
        for kind, label in cp.PICKER_KINDS.items():
            m.add_command(label=label + "…", command=lambda k=kind: show_picker(app, k))

    m.configure(postcommand=fill)
    return m


def show_picker(app, kind):
    p = cs_names.load_presets()
    if not p:
        messagebox.showinfo("匯入分類", "尚無分類資料。", parent=app)
        return
    items = cp.picker_items(p, kind)
    keys = [k for k, _ in items]
    win = tk.Toplevel(app)
    win.title(cp.PICKER_KINDS[kind].split(" – ")[0] + " 匯入")
    win.transient(app)
    win.configure(bg="#15171c")
    win.geometry(f"{int(560 * app.scale)}x{int(560 * app.scale)}")
    top = ttk.Frame(win, padding=10)
    top.pack(fill="both", expand=True)
    ttk.Label(top, text="可複選（Ctrl / Shift 點選）；下方選磨損後按「加入清單」").pack(anchor="w")
    lf = ttk.Frame(top)
    lf.pack(fill="both", expand=True, pady=6)
    lb = tk.Listbox(lf, selectmode="extended", exportselection=False, bg="#15171c", fg="#e6e8eb",
                    selectbackground="#2f4a57", relief="flat", highlightthickness=1, highlightbackground="#2b2f38",
                    activestyle="none")
    sb = ttk.Scrollbar(lf, command=lb.yview)
    lb.config(yscrollcommand=sb.set)
    lb.pack(side="left", fill="both", expand=True)
    sb.pack(side="left", fill="y")
    for _k, txt in items:
        lb.insert("end", txt)

    wf = ttk.Frame(top)
    wf.pack(fill="x")
    wv = []
    for i, (n, zh) in enumerate(zip(cp.WEAR_NAMES, cp.WEAR_ZH)):
        v = tk.BooleanVar(value=(i == 2))
        wv.append(v)
        ttk.Checkbutton(wf, text=f"{zh} ({''.join(w[0] for w in n.replace('-', ' ').split())})",
                        variable=v).pack(side="left", padx=(0, 8))
    of = ttk.Frame(top)
    of.pack(fill="x", pady=(4, 0))
    stv = tk.BooleanVar(value=False)
    ttk.Checkbutton(of, text="含 StatTrak™", variable=stv).pack(side="left", padx=(0, 12))
    vav = tk.BooleanVar(value=False)
    if kind == "knife":
        ttk.Checkbutton(of, text="含原版（無花紋）", variable=vav).pack(side="left")
    info = ttk.Label(top, text="")
    info.pack(anchor="w", pady=(6, 0))

    def names():
        sel = [keys[i] for i in lb.curselection()]
        codes = [str(i) for i, v in enumerate(wv) if v.get()]
        return cp.picker_names(p, kind, sel, codes, stv.get(), vav.get())

    def upd(*_a):
        n = names()
        new = cp.count_new(app.t_names.get("1.0", "end"), n)
        txt = f"共 {len(n)} 件，其中 {new} 件不在清單中"
        if new > cp.BIG_WARN:
            txt += f"　⚠ 超過 {cp.BIG_WARN} 件，比價會很久"
        info.config(text=txt)

    lb.bind("<<ListboxSelect>>", upd)
    for v in wv + [stv, vav]:
        v.trace_add("write", upd)

    bf = ttk.Frame(top)
    bf.pack(fill="x", pady=(8, 0))

    def go():
        n = names()
        if confirm_add(app, cp.PICKER_KINDS[kind].split(" – ")[0], n, parent=win):
            win.destroy()

    ttk.Button(bf, text="加入清單", command=go).pack(side="right")
    ttk.Button(bf, text="關閉", command=win.destroy).pack(side="right", padx=6)
    upd()
