# -*- coding: utf-8 -*-
"""Re-Filing — 审计底稿链接归集（界面框架）

本文件只搭界面：主窗口参数区 + 扫描后的「链接归集清单」大窗口。
扫描 / 改写 / 备份引擎尚未接入，扫描按钮以内置示例数据填充大窗口，
用于确认布局、列宽与交互；示例数据在界面与日志里都明确标注。
"""

import copy
import ctypes
import os
import sys
import tempfile
import time
import tkinter as tk
from tkinter import filedialog, font as tkfont, messagebox, scrolledtext, ttk

try:
    from PIL import Image, ImageDraw, ImageTk
except ImportError:
    Image = ImageDraw = ImageTk = None

VERSION = "0.0.0"
APP_NAME = "Re-Filing"
DEMO_FOLDER = r"D:\审计项目\2025年度\底稿"


# ---------- 工作区矩形（最大化用） ----------
class _WorkArea(ctypes.Structure):
    _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long),
                ("right", ctypes.c_long), ("bottom", ctypes.c_long)]


# ---------- 应用图标 ----------
_ICON_PATH = {}
_ICON_KEEPALIVE = {}


def _render_app_icon(px):
    """蓝底圆角 + 白色双环链条。1024 画布超采样，小尺寸不毛边。"""
    size = 1024
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((24, 24, size - 24, size - 24), radius=224, fill="#2563EB")
    w = 62
    d.ellipse((176, 336, 560, 688), outline="#FFFFFF", width=w)
    d.ellipse((464, 336, 848, 688), outline="#FFFFFF", width=w)
    return img.resize((px, px), Image.LANCZOS)


def _app_icon_path():
    if "ico" in _ICON_PATH:
        return _ICON_PATH["ico"]
    path = None
    try:
        fd, path = tempfile.mkstemp(suffix=".ico", prefix="ReFiling_")
        os.close(fd)
        _render_app_icon(256).save(
            path, format="ICO",
            sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    except Exception:
        path = None
    _ICON_PATH["ico"] = path
    return path


def _set_window_icon(win):
    path = _app_icon_path()
    if not path:
        return
    try:
        win.iconbitmap(default=path)
    except Exception:
        pass


def _apply_taskbar_identity(root):
    """把无边框根窗口登记成任务栏窗口，并设上大小两号图标。

    overrideredirect 每次变化都会重建 HWND，扩展样式与图标随之丢失，
    所以最小化 / 还原之后都要再调一次。
    """
    if os.name != "nt":
        return
    try:
        user32 = ctypes.windll.user32
        user32.GetAncestor.restype = ctypes.c_void_p
        user32.GetAncestor.argtypes = [ctypes.c_void_p, ctypes.c_uint]
        hwnd = user32.GetAncestor(ctypes.c_void_p(root.winfo_id()), 2)
        if not hwnd:
            return
        GWL_EXSTYLE = -20
        WS_EX_APPWINDOW = 0x00040000
        WS_EX_TOOLWINDOW = 0x00000080
        style = user32.GetWindowLongW(ctypes.c_void_p(hwnd), GWL_EXSTYLE)
        style = (style | WS_EX_APPWINDOW) & ~WS_EX_TOOLWINDOW
        user32.SetWindowLongW(ctypes.c_void_p(hwnd), GWL_EXSTYLE, style)
        img = _render_app_icon(32)
        hicon = ctypes.windll.user32.CreateIconIndirect  # 占位，实际用 PhotoImage 转 ico
        del hicon
        WM_SETICON, ICON_SMALL, ICON_BIG = 0x0080, 0, 1
        path = _app_icon_path()
        if not path:
            return
        LR_LOADFROMFILE, IMAGE_ICON = 0x0010, 1
        for which, px in ((ICON_SMALL, 16), (ICON_BIG, 32)):
            key = (path, px)
            handle = _ICON_KEEPALIVE.get(key)
            if handle is None:
                handle = user32.LoadImageW(None, path, IMAGE_ICON, px, px, LR_LOADFROMFILE)
                _ICON_KEEPALIVE[key] = handle
            if handle:
                user32.SendMessageW(ctypes.c_void_p(hwnd), WM_SETICON, which, handle)
    except Exception:
        pass


# ---------- 自绘滚动条 ----------
class _ZScrollbar(tk.Canvas):
    """水槽 + 滑块，无箭头按钮；颜色只认主题色板。"""

    def __init__(self, master, command=None, width=10, trough=None, thumb=None, **kw):
        super().__init__(master, width=width, highlightthickness=0, bd=0,
                         takefocus=0, bg=trough, **kw)
        self._command = command
        self._thumb_color = thumb
        self._first, self._last = 0.0, 1.0
        self._drag_first = None
        self._drag_y = 0
        self.bind("<Button-1>", self._press)
        self.bind("<B1-Motion>", self._drag)
        self.bind("<ButtonRelease-1>", self._release)
        self.bind("<Configure>", lambda _e: self._redraw())

    def set(self, first, last):
        self._first, self._last = float(first), float(last)
        self._redraw()

    def _thumb_geom(self):
        h = self.winfo_height()
        if h <= 0 or self._last - self._first >= 1.0:
            return None
        top = int(self._first * h)
        return top, max(int(self._last * h), top + 24)

    def _redraw(self):
        self.delete("all")
        geom = self._thumb_geom()
        if geom is None:
            return
        top, bottom = geom
        w = self.winfo_width()
        self.create_oval(1, top, w - 1, bottom, fill=self._thumb_color, outline="")

    def _moveto(self, fraction):
        if self._command:
            self._command("moveto", max(0.0, min(1.0, fraction)))

    def _press(self, e):
        geom = self._thumb_geom()
        if geom is not None and geom[0] <= e.y <= geom[1]:
            self._drag_first, self._drag_y = self._first, e.y
        else:
            h = self.winfo_height()
            if h > 0:
                span = self._last - self._first
                self._moveto(e.y / h - span / 2)

    def _drag(self, e):
        if self._drag_first is None:
            return
        h = self.winfo_height()
        if h > 0:
            self._moveto(self._drag_first + (e.y - self._drag_y) / h)

    def _release(self, _e):
        self._drag_first = None


# ---------- 示例数据（扫描引擎未接入时的占位） ----------
DEMO_FILES = [
    ("底稿A.docx", [
        dict(src="第 2 页", display="报销附件.pdf", attach="报销附件.pdf", keep="—",
             custom="", final="—", refs="1",
             status="可归集", state="ok", target="附件\\报销附件.pdf", check=True),
        dict(src="第 5 页", display="2025预算表", attach="预算.xlsx", keep="显示名称",
             custom="", final="2025预算表.xlsx", refs="1", picked=True,
             status="可归集", state="ok", target="附件\\2025预算表.xlsx", check=True),
    ]),
    ("底稿B.xlsx", [
        dict(src="明细表!B7", display="合同扫描件", attach="合同.pdf", keep="自定义",
             custom="2025_合同_甲.pdf", final="2025_合同_甲.pdf", picked=True,
             refs="1", status="可归集", state="ok",
             target="附件\\2025_合同_甲.pdf", check=True),
        dict(src="明细表!D12", display="验收单扫描件", attach="验收单.pdf", keep="—", custom="",
             final="—", refs="—", status="断链", state="broken", target="—", check=False,
             hash="9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08",
             origin_dir=r"D:\审计项目\2025年度\底稿\来源"),
    ]),
    ("底稿C.xlsx", [
        dict(src="合同索引!A2", display="合同.pdf", attach="合同.pdf", keep="—", custom="",
             final="—", refs="3", status="同内容合并 3→1",
             state="merged", target="附件\\合同.pdf", check=True),
    ]),
    ("底稿D.docx", [
        dict(src="第 3 页", display="合同.pdf", attach="合同_最终版.pdf", keep="—", custom="",
             final="—", refs="同组", status="异名同内容合并",
             state="merged", target="附件\\合同.pdf", check=True),
    ]),
    ("底稿E.docx", [
        dict(src="第 7 页", display="合同.pdf", attach="合同.pdf", keep="—", custom="",
             final="—", refs="1", status="同名异内容",
             state="warn", target="附件\\合同_1.pdf", check=True),
    ]),
    ("底稿F.docx", [
        dict(src="第 9 页", display="合同.pdf", attach="合同.pdf", keep="—", custom="",
             final="—", refs="1", status="同名异内容",
             state="warn", target="附件\\合同_2.pdf", check=True),
    ]),
    ("底稿G.docx", [
        dict(src="第 12 页", display="财务报表.pdf", attach="财务报表.pdf", keep="—", custom="",
             final="—", refs="1", status="局域网 · 仅复制",
             state="warn", target="附件\\财务报表.pdf", check=True),
    ]),
    ("底稿I.docx", [
        dict(src="第 1 页", display="已归档发票", attach="已归档发票.pdf", keep="—", custom="",
             final="—", refs="1", status="正常",
             state="normal", target="附件\\已归档发票.pdf", check=False),
    ]),
    ("底稿J.docx", [
        dict(src="第 4 页", display="情况说明.pdf", attach="情况说明.pdf", keep="—", custom="",
             final="—", refs="—", status="断链 · 未登记 hash", state="broken", target="—",
             check=False, origin_dir=r"D:\审计项目\2025年度\底稿\资料"),
    ]),
    ("底稿K.docx", [
        dict(src="第 8 页", display="项目计划.pdf", attach="项目计划_终版.pdf", keep="—", custom="",
             final="—", refs="1", status="断链 · 源文件已改名", state="renamed",
             target="附件\\项目计划_终版.pdf",
             check=True, hash="b94d27b9934d3e08a52e52d7da7dabfac484efe37a5380ee9088f7ace2efcde9",
             found="项目计划_终版.pdf", orig_attach="项目计划.pdf",
             origin_dir=r"D:\审计项目\2025年度\底稿\来源"),
    ]),
    ("底稿H.docx", [
        dict(src="第 6 页", display="工资表", attach="工资表.xlsx", keep="—", custom="",
             final="—", refs="—", status="扫描范围外 · 默认不选",
             state="off", target="—", check=False),
    ]),
    ("汇总.pptx", [
        dict(src="第 2 张", display="公司官网", attach="https://…", keep="—", custom="",
             final="—", refs="—", status="跳过", state="off",
             target="—", check=False),
    ]),
    ("底稿L.docx", [
        dict(src="第 3 页", display="审计底稿文件夹", attach="项目资料", keep="—", custom="",
             final="—", refs="1", status="文件夹 · 名称不可改",
             state="folder", target=r"C:\Users\404\Desktop\项目资料",
             check=True),
    ]),
]


def _ellipsis_middle(text, limit):
    """超长路径取中段截断：保住头尾（盘符与文件名），中间用 … 代替。"""
    text = str(text)
    if len(text) <= limit:
        return text
    half = max(4, (limit - 1) // 2)
    return text[:half] + "…" + text[-half:]


def _pick_cell(text, with_box=True):
    """链接显示文字 / 源文件名列左侧留出勾选框位置；自定义列整格可编辑，不留位。"""
    return ("   " if with_box else "") + str(text)


class RefilingApp:
    ROW_HEIGHT = 26
    TITLEBAR_H = 32
    WIN_BTN_W = 44
    BTN_H = 28
    BTN_R = 6
    BTN_PADX = 14
    BAR_W = 160
    BAR_H = 12
    EDGE = 5
    _EDGE_CURSORS = {"n": "size_ns", "s": "size_ns", "e": "size_we",
                     "w": "size_we", "ne": "size_ne_sw", "sw": "size_ne_sw",
                     "nw": "size_nw_se", "se": "size_nw_se"}

    def __init__(self, root):
        self.root = root
        self.FONT = self._pick_font()
        self._apply_theme()
        self.root.overrideredirect(True)
        self.root.title(f"{APP_NAME} v{VERSION}")
        w, h = 1080, 720
        sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        self.root.geometry("%dx%d+%d+%d" % (w, h, (sw - w) // 2, max(0, (sh - h) // 3)))
        self.root.state("normal")
        self.root.minsize(1080, 640)
        _set_window_icon(self.root)
        self.root.update_idletasks()
        _apply_taskbar_identity(self.root)

        self._restore_frameless = False
        self._maximized = False
        self._pre_max_geo = None
        self._pre_min_geo = None
        self._resize_zone = None
        self._activated = False
        self.root.bind("<Map>", self._on_root_map)
        self.root.bind("<Motion>", self._edge_motion)
        self.root.bind("<Button-1>", self._edge_press)
        self.root.bind("<B1-Motion>", self._edge_drag)
        self.root.bind("<ButtonRelease-1>", self._edge_release)

        self.folder_var = tk.StringVar()
        self.backup_var = tk.BooleanVar(value=True)
        self.backup_path_var = tk.StringVar(value="附件\\_history")
        self.subdir_var = tk.BooleanVar(value=True)
        self.copy_var = tk.BooleanVar(value=True)
        self.skip_web_var = tk.BooleanVar(value=True)
        self.keep_tip_var = tk.BooleanVar(value=True)
        self.gather_dir_var = tk.StringVar(value="附件")
        self.link_type_var = tk.StringVar(value="全部文件链接")
        self.file_type_choices = ("docx", "xlsx", "pptx", "xlsm")
        self.file_type_on = {name: True for name in self.file_type_choices}

        self.demo_files = copy.deepcopy(DEMO_FILES)

        self.log_visible = False
        self.preview_window = None
        self._repair_win = None
        self._pending_broken_filter = False
        self._has_result = False
        self.tree = None
        self._row_state = {}
        self.log_notes = []

        self.setup_ui()

    # ---------- 基础 ----------
    def _pick_font(self):
        try:
            families = set(tkfont.families(self.root))
        except tk.TclError:
            families = set()
        for name in ("Microsoft YaHei UI", "Microsoft YaHei", "Segoe UI"):
            if name in families:
                return name
        return "TkDefaultFont"

    def _apply_theme(self):
        self.BG = "#CECECE"
        self.SURFACE = "#F8FAFC"
        self.PANEL = "#DDDDDD"
        self.ZEBRA = "#F1F4F8"
        self.LINE = "#DDDDDD"
        self.BORDER = "#808080"
        self.HEAD_BG = "#D5DFE9"
        self.SEL_BG = "#DCE7F5"
        self.HOVER_BG = "#E3EDF9"
        self.TXT = "#111111"
        self.TXT_DIM = "#555555"
        self.DANGER_FG = "#CC2222"
        self.INFO_FG = "#224488"
        self.WARN_FG = "#854F0B"
        self.OK_FG = "#3B6D11"
        self.ACCENT = "#2563EB"
        self.ACCENT_HOVER = "#1D4ED8"
        self.ACCENT_FG = "#FFFFFF"
        self.BTN_BG = "#DDDDDD"
        self.BTN_HOVER_BG = "#CFCFCF"
        self.BTN_BD = "#9A9A9A"
        self.BTN_BD_HOVER = "#6E6E6E"
        self.BTN_OFF_BG = "#CECECE"
        self.BTN_OFF_FG = "#888888"
        self.BTN_OFF_BD = "#AAAAAA"
        self.TITLE_HOVER = "#DCDCDC"
        self.CLOSE_HOVER = "#C42B1C"
        self.BAR_TROUGH = "#F8FAFC"
        self.BAR_EDGE = "#808080"
        self.BAR_FILL = "#2563EB"

    def _setup_style(self):
        style = ttk.Style(master=self.root)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure("LC.Treeview", background=self.SURFACE, foreground=self.TXT,
                        fieldbackground=self.SURFACE, bordercolor=self.BORDER,
                        lightcolor=self.SURFACE, darkcolor=self.BORDER,
                        rowheight=self.ROW_HEIGHT, font=(self.FONT, 9))
        style.map("LC.Treeview", background=[("selected", self.SEL_BG)],
                  foreground=[("selected", self.TXT)])
        style.configure("LC.Treeview.Heading", background=self.HEAD_BG,
                        foreground=self.TXT_DIM, relief="flat",
                        font=(self.FONT, 9, "bold"))
        style.map("LC.Treeview.Heading", background=[("active", "#CBD8E6")])
        style.configure("LC.Small.Treeview", background=self.SURFACE, foreground=self.TXT,
                        fieldbackground=self.SURFACE, bordercolor=self.BORDER,
                        lightcolor=self.SURFACE, darkcolor=self.BORDER,
                        rowheight=23, font=(self.FONT, 9))
        style.map("LC.Small.Treeview", background=[("selected", self.SEL_BG)],
                  foreground=[("selected", self.TXT)])
        style.configure("LC.Small.Treeview.Heading", background=self.HEAD_BG,
                        foreground=self.TXT_DIM, relief="flat",
                        font=(self.FONT, 9, "bold"))
        style.configure("LC.TEntry", fieldbackground=self.SURFACE,
                        bordercolor=self.BORDER, foreground=self.TXT,
                        lightcolor=self.BORDER, darkcolor=self.BORDER,
                        font=(self.FONT, 9), relief="flat", borderwidth=1,
                        padding=(5, 4))
        style.configure("LC.TCombobox", fieldbackground=self.SURFACE,
                        background=self.BTN_BG, foreground=self.TXT,
                        bordercolor=self.BORDER, arrowcolor=self.TXT_DIM,
                        font=(self.FONT, 9), padding=(4, 3))
        style.map("LC.TCombobox", fieldbackground=[("readonly", self.SURFACE)],
                  foreground=[("readonly", self.TXT)])
        style.configure("LC.Horizontal.TScrollbar", troughcolor=self.SURFACE,
                        background=self.BTN_BG, bordercolor=self.BORDER,
                        arrowcolor=self.TXT_DIM)
        style.map("LC.Horizontal.TScrollbar",
                  background=[("active", self.BTN_HOVER_BG),
                              ("pressed", self.BTN_BD_HOVER)])
        self.root.option_add("*TCombobox*Listbox.background", self.SURFACE)
        self.root.option_add("*TCombobox*Listbox.foreground", self.TXT)
        self.root.option_add("*TCombobox*Listbox.font", (self.FONT, 9))

    def _btn_font(self, bold=False):
        attr = "_btn_font_bold_cache" if bold else "_btn_font_cache"
        f = getattr(self, attr, None)
        if f is None:
            f = tkfont.nametofont("TkDefaultFont").copy()
            f.configure(family=self.FONT, size=9)
            if bold:
                f.configure(weight="bold")
            setattr(self, attr, f)
        return f

    def _note_font(self):
        f = getattr(self, "_note_font_cache", None)
        if f is None:
            f = tkfont.nametofont("TkDefaultFont").copy()
            f.configure(family=self.FONT, size=8)
            self._note_font_cache = f
        return f

    # ---------- 界面 ----------
    def setup_ui(self):
        tkfont.nametofont("TkDefaultFont").configure(family=self.FONT, size=9)
        self._setup_style()
        self._build_titlebar()
        self._build_toolbar()
        self._build_folder_bar()
        self._build_status_bar()
        self._build_log_panel()
        self._build_body()
        self.update_status()
        if self.log_notes:
            for msg in self.log_notes:
                self.log(msg)
            if not self.log_visible:
                self.toggle_log()

    def _build_titlebar(self):
        bar = tk.Frame(self.root, bg=self.BG, height=self.TITLEBAR_H)
        bar.pack(fill="x", side="top")
        bar.pack_propagate(False)
        self._titlebar_frame = bar
        self._title_label = tk.Label(bar, text=f"{APP_NAME} v{VERSION}", bg=self.BG,
                                     fg=self.TXT_DIM, anchor="center")
        self._title_label.place(relx=0.5, rely=0.5, anchor="center")
        for w in (bar, self._title_label):
            w.bind("<Button-1>", self._titlebar_press)
            w.bind("<B1-Motion>", self._titlebar_drag)
            w.bind("<Double-Button-1>", lambda _e: self._toggle_maximize())
        for i, (kind, cmd) in enumerate((("close", self.on_closing),
                                         ("max", self._toggle_maximize),
                                         ("min", self._minimize_window))):
            self._make_window_button(bar, kind, cmd).place(
                relx=1.0, x=-(i + 1) * self.WIN_BTN_W, y=0,
                width=self.WIN_BTN_W, height=self.TITLEBAR_H)
        tk.Frame(self.root, bg=self.LINE, height=1).pack(fill="x", side="top")

    def _make_window_button(self, parent, kind, command):
        hover_bg = self.CLOSE_HOVER if kind == "close" else self.TITLE_HOVER
        btn = tk.Button(parent, command=command, relief="flat", bd=0,
                        highlightthickness=0, takefocus=0, bg=self.BG,
                        activebackground=hover_bg)
        btn._img = self._symbol_image(kind, self.TXT_DIM, self.BG)
        btn._img_hover = self._symbol_image(
            kind, "#FFFFFF" if kind == "close" else self.TXT, hover_bg)
        btn.configure(image=btn._img)
        btn.bind("<Enter>", lambda _e: btn.configure(bg=hover_bg, image=btn._img_hover))
        btn.bind("<Leave>", lambda _e: btn.configure(bg=self.BG, image=btn._img))
        return btn

    @staticmethod
    def _symbol_image(kind, fg, bg):
        size, ss = 10, 4
        big = size * ss
        img = Image.new("RGB", (big, big), bg)
        d = ImageDraw.Draw(img)
        lo, hi = ss, big - ss - 1
        if kind == "min":
            d.line([(lo, big // 2), (hi, big // 2)], fill=fg, width=ss)
        elif kind == "max":
            d.rectangle([lo, lo, hi, hi], outline=fg, width=ss)
        else:
            d.line([(lo, lo), (hi, hi)], fill=fg, width=ss)
            d.line([(hi, lo), (lo, hi)], fill=fg, width=ss)
        return ImageTk.PhotoImage(img.resize((size, size), Image.LANCZOS))

    def _titlebar_press(self, e):
        self._drag_x, self._drag_y = e.x_root, e.y_root

    def _titlebar_drag(self, e):
        dx, dy = e.x_root - self._drag_x, e.y_root - self._drag_y
        if not (dx or dy):
            return
        if self._maximized:
            self._unmaximize()
            self.root.geometry("+%d+%d" % (e.x_root - self.root.winfo_width() // 2,
                                           e.y_root - self.TITLEBAR_H // 2))
        else:
            self.root.geometry("+%d+%d" % (self.root.winfo_x() + dx,
                                           self.root.winfo_y() + dy))
        self._drag_x, self._drag_y = e.x_root, e.y_root

    def _toggle_maximize(self):
        if self._maximized:
            self._unmaximize()
            return
        self._pre_max_geo = self.root.geometry()
        rect = _WorkArea()
        ctypes.windll.user32.SystemParametersInfoW(0x30, 0, ctypes.byref(rect), 0)
        self.root.geometry("%dx%d+%d+%d" % (rect.right - rect.left,
                                            rect.bottom - rect.top,
                                            rect.left, rect.top))
        self._maximized = True

    def _unmaximize(self):
        if self._pre_max_geo:
            self.root.geometry(self._pre_max_geo)
        self._maximized = False

    def _minimize_window(self):
        self._pre_min_geo = self.root.geometry()
        self.root.overrideredirect(False)
        _apply_taskbar_identity(self.root)
        self.root.iconify()
        self._restore_frameless = True

    def _on_root_map(self, e):
        if e.widget is not self.root:
            return
        if self.root.state() == "iconic":
            return
        _apply_taskbar_identity(self.root)
        if not self._activated:
            self._activated = True
            self.root.after(30, self._activate_window)
        if not self._restore_frameless:
            return
        self._restore_frameless = False
        if not self.root.overrideredirect():
            self.root.overrideredirect(True)
            _apply_taskbar_identity(self.root)
        if self._pre_min_geo:
            self.root.geometry(self._pre_min_geo)

    def _activate_window(self):
        if os.name != "nt":
            return
        try:
            user32 = ctypes.windll.user32
            kernel32 = ctypes.windll.kernel32
            user32.GetAncestor.restype = ctypes.c_void_p
            user32.GetAncestor.argtypes = [ctypes.c_void_p, ctypes.c_uint]
            hwnd = user32.GetAncestor(ctypes.c_void_p(self.root.winfo_id()), 2)
            if not hwnd:
                return
            self.root.focus_force()
            user32.GetWindowThreadProcessId.restype = ctypes.c_uint32
            fg = user32.GetForegroundWindow()
            if fg == hwnd:
                return
            tid_fg = user32.GetWindowThreadProcessId(ctypes.c_void_p(fg), None)
            tid_me = kernel32.GetCurrentThreadId()
            attached = bool(tid_fg) and tid_fg != tid_me
            if attached:
                user32.AttachThreadInput(tid_me, tid_fg, True)
            try:
                user32.SetForegroundWindow(ctypes.c_void_p(hwnd))
            finally:
                if attached:
                    user32.AttachThreadInput(tid_me, tid_fg, False)
        except Exception:
            pass

    # ---------- 边缘缩放 ----------
    def _edge_hit(self, e):
        if e.widget is not self.root and not isinstance(e.widget, tk.Frame):
            return None
        ox, oy = self.root.winfo_rootx(), self.root.winfo_rooty()
        x, y = e.x_root - ox, e.y_root - oy
        w, h = self.root.winfo_width(), self.root.winfo_height()
        if y <= self.TITLEBAR_H:
            return None
        parts = []
        if x <= self.EDGE:
            parts.append("w")
        elif x >= w - self.EDGE:
            parts.append("e")
        if y >= h - self.EDGE:
            parts.append("s")
        elif y <= self.TITLEBAR_H + self.EDGE:
            parts.append("n")
        return "".join(parts) or None

    def _edge_motion(self, e):
        self.root.configure(cursor=self._EDGE_CURSORS.get(self._edge_hit(e) or "", ""))

    def _edge_press(self, e):
        zone = self._edge_hit(e)
        self._resize_zone = zone
        if zone:
            self._resize_x, self._resize_y = e.x_root, e.y_root
            self._resize_pos = (self.root.winfo_x(), self.root.winfo_y())
            self._resize_wh = (self.root.winfo_width(), self.root.winfo_height())

    def _edge_drag(self, e):
        zone = getattr(self, "_resize_zone", None)
        if not zone:
            return
        dx, dy = e.x_root - self._resize_x, e.y_root - self._resize_y
        x, y = self._resize_pos
        w, h = self._resize_wh
        if "e" in zone:
            w += dx
        if "w" in zone:
            w -= dx
            x += dx
        if "s" in zone:
            h += dy
        if "n" in zone:
            h -= dy
            y += dy
        min_w, min_h = 1080, 640
        if w < min_w:
            if "w" in zone:
                x -= min_w - w
            w = min_w
        if h < min_h:
            if "n" in zone:
                y -= min_h - h
            h = min_h
        self.root.geometry("%dx%d+%d+%d" % (w, h, x, y))

    def _edge_release(self, _e):
        self._resize_zone = None

    # ---------- 自绘控件 ----------
    @staticmethod
    def _aa_round_image(w, h, r, fill, border, master=None):
        s = 4
        img = Image.new("RGBA", (w * s, h * s), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        if border and border != fill:
            d.rounded_rectangle([0, 0, w * s - 1, h * s - 1], radius=r * s, fill=border)
            d.rounded_rectangle([s, s, w * s - 1 - s, h * s - 1 - s],
                                radius=max(0, (r - 1) * s), fill=fill)
        else:
            d.rounded_rectangle([0, 0, w * s - 1, h * s - 1], radius=r * s, fill=fill)
        return ImageTk.PhotoImage(img.resize((w, h), Image.LANCZOS), master=master)

    def _check_icon(self, checked, disabled=False):
        s, size = 4, 16
        img = Image.new("RGBA", (size * s, size * s), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        if disabled:
            d.rounded_rectangle([0, 0, size * s - 1, size * s - 1], radius=4 * s,
                                fill=self.BTN_OFF_BG, outline=self.BTN_OFF_BD, width=s)
        elif checked:
            d.rounded_rectangle([0, 0, size * s - 1, size * s - 1], radius=4 * s,
                                fill=self.ACCENT)
            d.line([(int(size * s * 0.24), int(size * s * 0.52)),
                    (int(size * s * 0.43), int(size * s * 0.72)),
                    (int(size * s * 0.76), int(size * s * 0.30))],
                   fill=self.ACCENT_FG, width=2 * s, joint="curve")
        else:
            d.rounded_rectangle([0, 0, size * s - 1, size * s - 1], radius=4 * s,
                                fill=self.SURFACE, outline=self.BORDER, width=s)
        master = self.root if isinstance(getattr(self, "root", None), tk.Misc) else None
        return ImageTk.PhotoImage(img.resize((size, size), Image.LANCZOS), master=master)

    def _check_image(self, checked, disabled=False):
        cache = "_check_icons_off" if disabled else "_check_icons"
        icons = getattr(self, cache, None)
        if icons is None:
            if disabled:
                icons = (self._check_icon(False, disabled=True),)
            else:
                icons = (self._check_icon(True), self._check_icon(False))
            setattr(self, cache, icons)
            _ICON_KEEPALIVE.setdefault("check", []).extend(icons)
        return icons[0] if disabled else (icons[0] if checked else icons[1])

    def _make_check(self, parent, text, var, command=None):
        holder = tk.Frame(parent, bg=parent.cget("bg"))
        cv = tk.Canvas(holder, width=16, height=16, bg=parent.cget("bg"),
                       highlightthickness=0, bd=0, cursor="hand2")
        cv.pack(side="left")
        lbl = tk.Label(holder, text=text, bg=parent.cget("bg"), fg=self.TXT, cursor="hand2")
        lbl.pack(side="left", padx=(6, 0))

        def repaint(*_a):
            try:
                cv.delete("all")
                cv._img = self._check_image(bool(var.get()))
                cv.create_image(0, 0, anchor="nw", image=cv._img)
            except tk.TclError:
                pass

        def toggle(_e=None):
            var.set(not var.get())
            if command is not None:
                command()
            repaint()

        for w in (cv, lbl):
            w.bind("<Button-1>", toggle)
        var.trace_add("write", repaint)
        repaint()
        return holder

    def _make_radio(self, parent, text, var, value, command=None):
        """自绘单选：Canvas 圆环 + 内点，整块可点。"""
        holder = tk.Frame(parent, bg=parent.cget("bg"))
        cv = tk.Canvas(holder, width=16, height=16, bg=parent.cget("bg"),
                       highlightthickness=0, bd=0, cursor="hand2")
        cv.pack(side="left")
        lbl = tk.Label(holder, text=text, bg=parent.cget("bg"), fg=self.TXT, cursor="hand2")
        lbl.pack(side="left", padx=(6, 0))

        def repaint(*_a):
            try:
                cv.delete("all")
                on = var.get() == value
                cv.create_oval(1, 1, 15, 15, outline=self.ACCENT if on else self.BORDER,
                               width=1, fill=self.SURFACE)
                if on:
                    cv.create_oval(5, 5, 11, 11, outline="", fill=self.ACCENT)
            except tk.TclError:
                pass

        def pick(_e=None):
            var.set(value)
            if command is not None:
                command()

        for w in (cv, lbl):
            w.bind("<Button-1>", pick)
        var.trace_add("write", repaint)
        repaint()
        return holder

    def _round_button(self, parent, text, command, kind="outline", bold=False):
        f = self._btn_font(bold)
        cv = tk.Canvas(parent, height=self.BTN_H, bg=parent.cget("bg"),
                       highlightthickness=0, bd=0, cursor="hand2")
        cv._br_kind = kind
        cv._br_text = text
        cv._br_cmd = command
        cv._br_enabled = True
        cv._br_hover = False

        def repaint():
            w = f.measure(cv._br_text) + self.BTN_PADX * 2
            cv.configure(width=w)
            cv.delete("all")
            if not cv._br_enabled:
                bg, fg, bd = self.BTN_OFF_BG, self.BTN_OFF_FG, self.BTN_OFF_BD
            elif kind == "accent":
                bg = self.ACCENT_HOVER if cv._br_hover else self.ACCENT
                fg, bd = self.ACCENT_FG, bg
            else:
                bg = self.BTN_HOVER_BG if cv._br_hover else self.BTN_BG
                fg = self.TXT
                bd = self.BTN_BD_HOVER if cv._br_hover else self.BTN_BD
            cv._br_img = self._aa_round_image(w, self.BTN_H, self.BTN_R, bg, bd, master=cv)
            cv.create_image(w // 2, self.BTN_H // 2, image=cv._br_img)
            cv.create_text(w // 2, self.BTN_H // 2, text=cv._br_text, fill=fg, font=f)

        cv._br_repaint = repaint
        cv.bind("<Enter>", lambda _e: (setattr(cv, "_br_hover", True), repaint()))
        cv.bind("<Leave>", lambda _e: (setattr(cv, "_br_hover", False), repaint()))
        cv.bind("<Button-1>", lambda _e: cv._br_enabled and command())
        repaint()
        return cv

    def _outline_btn(self, parent, text, command, bold=False):
        return self._round_button(parent, text, command, "outline", bold)

    def _accent_btn(self, parent, text, command):
        return self._round_button(parent, text, command, "accent", True)

    def _set_enabled(self, btn, enabled):
        btn._br_enabled = enabled
        btn._br_repaint()

    def _label(self, parent, text, fg=None, font=None):
        return tk.Label(parent, text=text, bg=parent.cget("bg"),
                        fg=fg or self.TXT_DIM, font=font)

    # ---------- 工具条 ----------
    def _build_toolbar(self):
        bar = tk.Frame(self.root, bg=self.BG)
        bar.pack(fill="x", side="top")
        self.pick_btn = self._outline_btn(bar, "＋ 选择文件夹", self.select_folder, bold=True)
        self.pick_btn.pack(side="left", padx=(8, 2), pady=5)
        self.refresh_btn = self._outline_btn(bar, "刷新", self.refresh_folder)
        self.refresh_btn.pack(side="left", padx=2, pady=5)
        self.clear_btn = self._outline_btn(bar, "清空", self.clear_all)
        self.clear_btn.pack(side="left", padx=2, pady=5)
        tk.Frame(bar, bg=self.LINE, width=1).pack(side="left", fill="y", padx=8, pady=6)
        self.scan_btn = self._accent_btn(bar, "\u25b6  扫描链接", self.start_scan)
        self.scan_btn.pack(side="left", padx=2, pady=4)

        self.settings_btn = self._outline_btn(bar, "设置", self.on_settings)
        self.settings_btn.pack(side="right", padx=(2, 8), pady=5)
        self.about_badge = self._make_badge(bar, "i", self.on_about)
        self.about_badge.pack(side="right", padx=(2, 6), pady=5)
        tk.Frame(self.root, bg=self.LINE, height=1).pack(fill="x", side="top")

    def _make_badge(self, parent, symbol, command):
        cv = tk.Canvas(parent, width=18, height=18, bg=parent.cget("bg"),
                       highlightthickness=0, bd=0, cursor="hand2")
        cv.create_oval(1, 1, 17, 17, outline=self.BORDER, fill=self.SURFACE)
        cv.create_text(9, 9, text=symbol, fill=self.TXT_DIM,
                       font=(self.FONT, 9, "italic"))
        cv.bind("<Button-1>", lambda _e: command())
        cv.bind("<Enter>", lambda _e: cv.configure(cursor="hand2"))
        return cv

    # ---------- 路径栏 ----------
    def _build_folder_bar(self):
        bar = tk.Frame(self.root, bg=self.PANEL)
        bar.pack(fill="x", side="top")
        self._label(bar, "底稿文件夹").pack(side="left", padx=(10, 6), pady=6)
        self.folder_entry = ttk.Entry(bar, textvariable=self.folder_var,
                                      style="LC.TEntry", state="readonly")
        self.folder_entry.pack(side="left", fill="x", expand=True, pady=6)
        self.open_btn = self._outline_btn(bar, "打开文件夹", self.open_folder)
        self.open_btn.pack(side="left", padx=(6, 10), pady=6)

        self.backup_check = self._make_check(bar, "自动备份", self.backup_var,
                                             self.update_status)
        self.backup_check.pack(side="left", padx=(0, 6), pady=6)
        self.backup_entry = ttk.Entry(bar, textvariable=self.backup_path_var,
                                      style="LC.TEntry", width=14)
        self.backup_entry.pack(side="left", pady=6)
        self.rollback_btn = self._outline_btn(bar, "回溯", self.on_rollback)
        self.rollback_btn.pack(side="left", padx=(6, 10), pady=6)
        tk.Frame(self.root, bg=self.LINE, height=1).pack(fill="x", side="top")

    # ---------- 主体：参数 / 过滤 / 引导 ----------
    def _build_body(self):
        self.body = tk.Frame(self.root, bg=self.BG)
        self.body.pack(fill="both", expand=True, side="top")
        self.body.grid_propagate(False)
        self.body.columnconfigure(0, weight=1)
        self.body.rowconfigure(2, weight=1)
        self._build_param_bar()
        self._build_filter_bar()
        self._build_guide()

    def _build_param_bar(self):
        bar = tk.Frame(self.body, bg=self.BG)
        bar.grid(row=0, column=0, sticky="ew")

        self._make_check(bar, "包含子文件夹", self.subdir_var).pack(
            side="left", padx=(10, 10), pady=4)
        self.mode_var = tk.StringVar(value="copy")
        self._make_radio(bar, "复制", self.mode_var, "copy",
                         self.update_status).pack(side="left")
        move = self._make_radio(bar, "移动", self.mode_var, "move", self.update_status)
        move.pack(side="left", padx=(8, 0))
        self.move_holder = move
        self.move_note = self._label(bar, "（含局域网源文件时禁用）", self.BTN_OFF_FG,
                                     self._note_font())
        self.move_note.pack(side="left", padx=(2, 14))
        self._make_check(bar, "跳过网页/邮件链接", self.skip_web_var).pack(side="left")
        self._make_check(bar, "保留屏幕提示", self.keep_tip_var).pack(
            side="left", padx=(10, 8))

    def _build_filter_bar(self):
        bar = tk.Frame(self.body, bg=self.PANEL)
        bar.grid(row=1, column=0, sticky="ew")
        self._label(bar, "链接类型").pack(side="left", padx=(10, 4), pady=6)
        ttk.Combobox(bar, textvariable=self.link_type_var, style="LC.TCombobox",
                     state="readonly", width=10,
                     values=("全部文件链接", "仅外部附件", "仅文件夹链接",
                             "仅单元格链接", "仅断链")).pack(side="left")
        self._build_file_type_button(bar).pack(side="left", padx=(10, 0))
        self._label(bar, "归集目录").pack(side="left", padx=(10, 4))
        ttk.Entry(bar, textvariable=self.gather_dir_var, style="LC.TEntry",
                  width=5).pack(side="left", padx=(0, 10))

    # ---------- 文件类型：按钮 + 选择对话框 ----------
    def _build_file_type_button(self, parent):
        self._file_type_btn = self._outline_btn(
            parent, self._file_type_text(), self.open_file_type_dialog)
        return self._file_type_btn

    def _file_type_text(self):
        chosen = [n for n in self.file_type_choices if self.file_type_on[n]]
        total = len(self.file_type_choices)
        if not chosen:
            return "未选类型 ▾"
        if len(chosen) == total:
            return "全部类型 ▾"
        if len(chosen) <= 2:
            return " / ".join(chosen) + " ▾"
        return "已选 %d 项 ▾" % len(chosen)

    def _refresh_file_type_button(self):
        btn = getattr(self, "_file_type_btn", None)
        if btn is None:
            return
        btn._br_text = self._file_type_text()
        btn._br_repaint()

    def open_file_type_dialog(self):
        dlg = tk.Toplevel(self.root)
        dlg.title("文件类型")
        dlg.transient(self.root)
        dlg.configure(bg=self.BG)
        dlg.resizable(False, False)
        dlg.bind("<Escape>", lambda _e: dlg.destroy())

        body = tk.Frame(dlg, bg=self.BG)
        body.pack(fill="both", expand=True, padx=18, pady=(14, 10))
        vars_ = {}
        for name in self.file_type_choices:
            var = tk.BooleanVar(value=self.file_type_on[name])
            vars_[name] = var
            self._make_check(body, name, var).pack(anchor="w", pady=4)

        tk.Frame(dlg, bg=self.LINE, height=1).pack(fill="x")
        foot = tk.Frame(dlg, bg=self.BG)
        foot.pack(fill="x", padx=18, pady=(10, 12))

        def apply_and_close():
            for name, var in vars_.items():
                self.file_type_on[name] = bool(var.get())
            self._refresh_file_type_button()
            dlg.destroy()

        self._outline_btn(foot, "取消", dlg.destroy).pack(side="right")
        self._accent_btn(foot, "确定", apply_and_close).pack(side="right", padx=(0, 8))

        dlg.update_idletasks()
        w = max(248, dlg.winfo_reqwidth())
        h = dlg.winfo_reqheight()
        x = self.root.winfo_rootx() + (self.root.winfo_width() - w) // 2
        y = self.root.winfo_rooty() + (self.root.winfo_height() - h) // 2
        dlg.geometry("%dx%d+%d+%d" % (w, h, x, y))
        dlg.grab_set()
        dlg.focus_force()

    def _build_guide(self):
        wrap = tk.Frame(self.body, bg=self.BG)
        wrap.grid(row=2, column=0, sticky="nsew", padx=8, pady=(4, 6))

        # 空态引导
        self.guide = tk.Frame(wrap, bg=self.SURFACE, highlightbackground="#C8C8C8",
                              highlightthickness=1)
        inner = tk.Frame(self.guide, bg=self.SURFACE)
        inner.place(relx=0.5, rely=0.5, anchor="center")

        self.guide_icon = tk.Label(inner, bg=self.SURFACE)
        self.guide_icon.pack()
        self._guide_img = self._make_guide_icon()
        self.guide_icon.configure(image=self._guide_img)
        self.guide_title = tk.Label(inner, text="尚未选择底稿文件夹", bg=self.SURFACE,
                                    fg=self.TXT_DIM, font=(self.FONT, 10))
        self.guide_title.pack(pady=(10, 4))
        self.guide_note = tk.Label(
            inner, text="扫描会跳过 _history 与归集目录；局域网源文件默认只识别、不访问",
            bg=self.SURFACE, fg="#8A8A8A", font=self._note_font())
        self.guide_note.pack()
        self.guide_btn = self._accent_btn(inner, "打开链接清单", self.open_preview)
        self.guide_btn.pack(pady=(14, 0))
        for w in (self.guide, inner, self.guide_icon, self.guide_title, self.guide_note):
            w.configure(cursor="hand2")
            w.bind("<Button-1>", lambda _e: self.open_preview())

        # 处理结果明细面板（扫描后替换空态引导）
        self.summary = tk.Frame(wrap, bg=self.SURFACE, highlightbackground="#C8C8C8",
                                highlightthickness=1)
        # 顶部标题行（先占上）
        s_top = tk.Frame(self.summary, bg=self.SURFACE)
        s_top.pack(fill="x", side="top", padx=12, pady=(7, 4))
        tk.Label(s_top, text="处理结果", bg=self.SURFACE, fg=self.TXT,
                 font=(self.FONT, 10, "bold")).pack(side="left")
        self.summary_time = tk.Label(s_top, text="—", bg=self.SURFACE,
                                     fg=self.TXT_DIM, font=self._note_font())
        self.summary_time.pack(side="left", padx=(10, 0))
        self.summary_demo = tk.Label(s_top, text="示例数据 · 扫描引擎未接入", bg="#FDF0D5",
                                     fg=self.WARN_FG, font=self._note_font(), padx=6)
        self.summary_demo.pack(side="right")

        # 底部说明与入口（先占下，避免被 expand 的表格挤出）
        s_bottom = tk.Frame(self.summary, bg=self.SURFACE)
        s_bottom.pack(fill="x", side="bottom", padx=12, pady=(2, 8))
        self.summary_note = tk.Label(
            s_bottom, text="双击「断链」行可打开修复面板 · 归集结果将在此逐行更新",
            bg=self.SURFACE, fg="#8A8A8A", font=self._note_font())
        self.summary_note.pack(side="left")
        self.summary_btn = self._accent_btn(s_bottom, "打开链接清单", self.open_preview)
        self.summary_btn.pack(side="right")

        # 中间明细表（最后占满剩余空间）
        tbl = tk.Frame(self.summary, bg=self.SURFACE)
        tbl.pack(fill="both", expand=True, side="top", padx=12, pady=(0, 2))
        scols = ("loc", "display", "final", "action", "status")
        self.summary_tree = ttk.Treeview(tbl, columns=scols, show="headings",
                                         selectmode="browse", style="LC.Small.Treeview",
                                         height=8)
        shead = {"loc": "链接所在位置", "display": "链接显示文字", "final": "归档用名",
                 "action": "执行情况", "status": "状态"}
        swidth = {"loc": 232, "display": 156, "final": 176, "action": 268, "status": 118}
        for c in scols:
            self.summary_tree.heading(c, text=shead[c], anchor="w")
            self.summary_tree.column(c, width=swidth[c], anchor="w", minwidth=50,
                                     stretch=(c in ("loc", "action")))
        for state, fg in (("ok", self.TXT), ("merged", self.OK_FG),
                          ("warn", self.WARN_FG), ("normal", self.TXT_DIM),
                          ("broken", self.DANGER_FG), ("renamed", self.INFO_FG),
                          ("off", "#8A8A8A")):
            self.summary_tree.tag_configure(state, foreground=fg)
        syscroll = _ZScrollbar(tbl, command=self.summary_tree.yview,
                               trough=self.SURFACE, thumb=self.BORDER)
        self.summary_tree.configure(yscrollcommand=syscroll.set)
        self.summary_tree.pack(side="left", fill="both", expand=True)
        syscroll.pack(side="right", fill="y")
        self.summary_tree.bind("<Double-Button-1>", self._on_summary_double_click)
        self._summary_items = {}

        self.guide.pack(fill="both", expand=True)

    def show_summary(self, stats=None):
        self.guide.pack_forget()
        self.summary.pack(fill="both", expand=True)
        self.summary_time.configure(text=time.strftime("%Y-%m-%d %H:%M:%S"))
        self._populate_summary()
        self._update_stats(stats)

    def _open_from_summary(self, broken_only=False):
        win = getattr(self, "preview_window", None)
        if win is not None:
            try:
                win.lift()
                win.focus_force()
                if broken_only and hasattr(self, "only_broken_var"):
                    self.only_broken_var.set(True)
                    self._apply_filter()
                self._pending_broken_filter = False
                return
            except tk.TclError:
                self.preview_window = None
        self._pending_broken_filter = broken_only
        self.open_preview()

    # ---------- 改名作用范围 ----------
    def _rename_scope_text(self):
        if self.rename_scope_var.get():
            return "当前：源文件和归档文件一起改名"
        return "当前：只改归档文件，源文件不动"

    def _refresh_rename_scope_label(self):
        label = getattr(self, "rename_scope_label", None)
        if label is None:
            return
        on = self.rename_scope_var.get()
        label.configure(text=self._rename_scope_text(),
                        fg=self.OK_FG if on else self.INFO_FG)

    def _on_rename_scope_change(self):
        self._refresh_rename_scope_label()
        self.log("[改名范围] " + self._rename_scope_text())

    # ---------- 处理结果明细表 ----------
    def _summary_action(self, row):
        state, final = row["state"], row["final"]
        target = str(row.get("target") or "")
        landed = target.replace("/", "\\").split("\\")[-1] if target not in ("", "—") else ""
        landed = landed or row["attach"]
        if row.get("repaired"):
            return "已重指 → " + landed
        if state == "broken":
            return "断链 · 双击修复"
        if state == "renamed":
            base = "源文件已改名 → " + row.get("found", "同 hash 文件")
            return base + " · 名称统一为「%s」" % final if row.get("picked") else base
        if state == "off":
            return "范围外 · 跳过"
        if state == "folder":
            return "文件夹 · 不改名称"
        if state == "normal":
            return "仅改名 → " + final if row.get("picked") else "保持原样"
        if state == "merged":
            return "同内容合并 → " + landed
        if "局域网" in row["status"]:
            return "局域网 · 仅复制"
        if state == "warn":
            return "同名异内容 → " + landed
        if row.get("picked"):
            return "名称统一为「%s」" % final
        return "归集附件 → " + landed

    def _short_status(self, row):
        state = row["state"]
        if state == "ok":
            return "可归集"
        if state == "broken":
            return "断链"
        if state == "renamed":
            return "断链 · 源文件已改名"
        if state == "normal":
            return "正常"
        if state == "merged":
            return "同内容合并"
        if state == "off":
            return "跳过"
        if "局域网" in row["status"]:
            return "局域网"
        return "同名异内容"

    def _populate_summary(self):
        tree = self.summary_tree
        if tree is None:
            return
        for iid in tree.get_children():
            tree.delete(iid)
        self._summary_items = {}
        for fname, rows in self.demo_files:
            for row in rows:
                iid = tree.insert(
                    "", "end",
                    values=("%s · %s" % (fname, row["src"]), row["display"],
                            row["final"], self._summary_action(row),
                            self._short_status(row)),
                    tags=(row["state"],))
                self._summary_items[iid] = (fname, row)

    def _on_summary_double_click(self, event):
        tree = self.summary_tree
        if tree is None:
            return
        item = self._summary_items.get(tree.identify_row(event.y))
        if item and item[1]["state"] in ("broken", "renamed"):
            row = item[1]
            prefill = (os.path.join(row["origin_dir"], row["found"])
                       if row.get("found") else None)
            self.open_repair_dialog(item[0], row, prefill)

    def _update_stats(self, stats=None):
        if not hasattr(self, "stat_labels"):
            return
        if stats is None:
            rows = [r for _f, rs in self.demo_files for r in rs]
            stats = {
                "match": len(rows),
                "attach": len({r["attach"] for r in rows
                               if r["state"] not in ("broken", "off")}),
                "broken": sum(1 for r in rows if r["state"] in ("broken", "renamed")),
                "lan": sum(1 for r in rows if "局域网" in r["status"]),
                "done": sum(1 for r in rows if r["state"] == "normal"),
            }
        for key, (lbl, label) in self.stat_labels.items():
            lbl.configure(text="%s %s" % (label, stats.get(key, "—")))

    # ---------- 断链修复 ----------
    def open_repair_dialog(self, fname, row, prefill=None):
        if getattr(self, "_repair_win", None) is not None:
            try:
                self._repair_win.lift()
                self._repair_win.focus_force()
                return
            except tk.TclError:
                self._repair_win = None
        win = tk.Toplevel(self.root)
        win.title("断链修复")
        win.configure(bg=self.BG)
        win.transient(self.root)
        win.resizable(False, False)
        win.bind("<Escape>", lambda _e: win.destroy())
        win.bind("<Destroy>", self._on_repair_destroyed, add="+")
        self._repair_win = win

        head = tk.Frame(win, bg=self.BG)
        head.pack(fill="x", padx=16, pady=(12, 6))
        tk.Label(head, text="断链修复", bg=self.BG, fg=self.TXT,
                 font=(self.FONT, 12, "bold")).pack(anchor="w")
        tk.Label(head, text="%s · %s" % (fname, row["src"]), bg=self.BG,
                 fg=self.TXT_DIM, font=self._note_font()).pack(anchor="w", pady=(2, 0))

        info = tk.Frame(win, bg=self.SURFACE, highlightbackground="#D5D5D5",
                        highlightthickness=1)
        info.pack(fill="x", padx=16, pady=(0, 8))
        hash_txt = (row["hash"][:16] + "…") if row.get("hash") else "未登记"
        for k, v in (("源文件", row.get("orig_attach", row["attach"])),
                     ("链接显示文字", row["display"]),
                     ("登记 hash", hash_txt),
                     ("源文件夹", row.get("origin_dir") or DEMO_FOLDER)):
            line = tk.Frame(info, bg=self.SURFACE)
            line.pack(fill="x", padx=10, pady=2)
            tk.Label(line, text=k, bg=self.SURFACE, fg=self.TXT_DIM, width=12,
                     anchor="w", font=self._note_font()).pack(side="left")
            tk.Label(line, text=v, bg=self.SURFACE, fg=self.TXT, anchor="w",
                     font=self._note_font()).pack(side="left")

        # 方式一：按 hash 双路径搜索
        sec1 = tk.Frame(win, bg=self.SURFACE, highlightbackground="#D5D5D5",
                        highlightthickness=1)
        sec1.pack(fill="x", padx=16, pady=(2, 6))
        tk.Label(sec1, text="方式一　按 hash 自动搜索（源文件夹 + 附件文件夹）",
                 bg=self.SURFACE, fg=self.INFO_FG, font=(self.FONT, 9, "bold"),
                 anchor="w").pack(fill="x", padx=10, pady=(6, 2))
        tk.Label(sec1, text="未登记 hash：先按文件名找回源文件并现场补全 hash；"
                            "找不到才降级为「文件名+大小」候选（标注未校验）",
                 bg=self.SURFACE, fg=self.TXT_DIM,
                 font=self._note_font(), anchor="w").pack(fill="x", padx=10)
        for caption, default in (("源文件夹", row.get("origin_dir") or DEMO_FOLDER),
                                 ("附件文件夹", os.path.join(DEMO_FOLDER, "附件"))):
            r = tk.Frame(sec1, bg=self.SURFACE)
            r.pack(fill="x", padx=10, pady=2)
            tk.Label(r, text=caption, bg=self.SURFACE, fg=self.TXT_DIM,
                     width=10, anchor="w", font=self._note_font()).pack(side="left")
            var = tk.StringVar(value=default)
            ttk.Entry(r, textvariable=var, style="LC.TEntry").pack(
                side="left", padx=6, fill="x", expand=True)
            self._outline_btn(r, "浏览…", lambda v=var: self._pick_dir(v)).pack(side="left")
            if caption == "源文件夹":
                scope1_var = var
            else:
                scope2_var = var

        r2 = tk.Frame(sec1, bg=self.SURFACE)
        r2.pack(fill="x", padx=10, pady=(2, 4))
        res_tree = ttk.Treeview(sec1, columns=("source", "name", "size", "hit"),
                                show="headings", height=4, style="LC.Treeview",
                                selectmode="browse")
        for c, t, w in (("source", "来源", 108), ("name", "候选文件", 210),
                        ("size", "大小", 74), ("hit", "hash 比对", 118)):
            res_tree.heading(c, text=t, anchor="w")
            res_tree.column(c, width=w, anchor="w", minwidth=50)
        res_tree.tag_configure("hit", foreground=self.OK_FG)
        res_tree.tag_configure("uncheck", foreground=self.WARN_FG)
        res_tree.full_paths = {}
        res_tree.pack(fill="x", padx=10, pady=(2, 4))
        self._accent_btn(
            r2, "按 hash 搜索",
            lambda: self._repair_hash_search(res_tree, row,
                                             scope1_var.get(), scope2_var.get())
        ).pack(side="left")
        tk.Label(r2, text="引擎未接入，返回示例候选", bg=self.SURFACE,
                 fg=self.WARN_FG, font=self._note_font()).pack(side="left", padx=(10, 0))

        # 方式二：手动指定
        sec2 = tk.Frame(win, bg=self.SURFACE, highlightbackground="#D5D5D5",
                        highlightthickness=1)
        sec2.pack(fill="x", padx=16, pady=(2, 6))
        tk.Label(sec2, text="方式二　手动指定文件", bg=self.SURFACE,
                 fg=self.INFO_FG, font=(self.FONT, 9, "bold"),
                 anchor="w").pack(fill="x", padx=10, pady=(6, 2))
        r3 = tk.Frame(sec2, bg=self.SURFACE)
        r3.pack(fill="x", padx=10, pady=(2, 8))
        path_var = tk.StringVar(value=prefill or "")
        ttk.Entry(r3, textvariable=path_var, style="LC.TEntry").pack(
            side="left", fill="x", expand=True)
        self._outline_btn(r3, "浏览…", lambda: self._pick_file(path_var)).pack(
            side="left", padx=6)

        def on_pick(_e):
            sel = res_tree.selection()
            if sel:
                path_var.set(res_tree.full_paths.get(sel[0], ""))
        res_tree.bind("<<TreeviewSelect>>", on_pick)

        foot = tk.Frame(win, bg=self.BG)
        foot.pack(fill="x", padx=16, pady=(4, 12))
        tk.Label(foot, text="修复只更新指向；附件随归集复制进「附件」夹，打包整个文件夹即完成归档",
                 bg=self.BG, fg=self.TXT_DIM, font=self._note_font()).pack(side="left")
        self._outline_btn(foot, "取消", win.destroy).pack(side="right")
        self._accent_btn(foot, "应用修复",
                         lambda: self._apply_repair(row, path_var.get(), win)).pack(
                             side="right", padx=(0, 8))

        win.update_idletasks()
        w, h = max(640, win.winfo_reqwidth()), win.winfo_reqheight()
        x = self.root.winfo_rootx() + (self.root.winfo_width() - w) // 2
        y = self.root.winfo_rooty() + (self.root.winfo_height() - h) // 3
        win.geometry("%dx%d+%d+%d" % (w, h, x, y))
        win.grab_set()
        win.focus_force()

    def _on_repair_destroyed(self, event):
        if event.widget is getattr(self, "_repair_win", None):
            self._repair_win = None

    def _pick_dir(self, var):
        d = filedialog.askdirectory(title="选择搜索范围")
        if d:
            var.set(d)

    def _pick_file(self, var):
        f = filedialog.askopenfilename(title="选择要重指的文件")
        if f:
            var.set(f)

    def _repair_hash_search(self, tree, row, scope1, scope2):
        for iid in tree.get_children():
            tree.delete(iid)
        if not hasattr(tree, "full_paths"):
            tree.full_paths = {}
        tree.full_paths.clear()
        roots = ((scope1.strip() or DEMO_FOLDER, "源文件夹"),
                 (scope2.strip() or os.path.join(DEMO_FOLDER, "附件"), "附件文件夹"))
        if row.get("found"):
            found = ((row["found"], "248 KB", "一致", "hit"),
                     (row.get("orig_attach", row["attach"]), "246 KB", "不一致", ""))
        elif row.get("hash"):
            found = (("验收单_补回.pdf", "248 KB", "一致", "hit"),
                     ("验收单.pdf", "246 KB", "不一致", ""))
        else:
            found = (("情况说明.pdf", "96 KB", "补全后一致", "hit"),
                     ("情况说明_旧版.pdf", "88 KB", "未经 hash 校验", "uncheck"))
        for (root, source), (name, size, hit, tag) in zip(roots, found):
            iid = tree.insert("", "end", values=(source, name, size, hit),
                              tags=(tag,) if tag else ())
            tree.full_paths[iid] = os.path.join(root, name)

    def _apply_repair(self, row, path, win):
        path = (path or "").strip()
        if not path:
            messagebox.showinfo(APP_NAME, "请先搜索或手动选择要重指的文件。", parent=win)
            return
        name = os.path.basename(path)
        row.update(attach=name, final="—", target="附件\\" + name,
                   keep="—", picked=False, custom="", refs="1", repaired=True,
                   status="已重指 · 可归集", state="ok", check=True)
        self._refresh_after_repair(row)
        win.destroy()
        self.log("[断链修复] %s → %s（示例，引擎未接入）" % (row["display"], name))

    def _refresh_after_repair(self, row):
        tree = getattr(self, "summary_tree", None)
        if tree is not None:
            for iid, (fname, r) in getattr(self, "_summary_items", {}).items():
                if r is row:
                    tree.item(iid,
                              values=("%s · %s" % (fname, row["src"]), row["display"],
                                      row["final"], self._summary_action(row),
                                      self._short_status(row)),
                              tags=(row["state"],))
        self._update_stats()
        ptree = self.tree
        if ptree is not None:
            for iid, st in self._row_state.items():
                if st["kind"] == "row" and st["row"] is row:
                    st["disabled"] = False
                    st["checked"] = True
                    ptree.item(iid,
                               values=(row["src"], _pick_cell(row["display"]),
                                       _pick_cell(row["attach"]), _pick_cell(row["custom"], False),
                                       row["final"],
                                       row["refs"], row["status"], row["target"]),
                               tags=(row["state"],))
            self._repaint_checks()
            self.update_checked()

    def _make_guide_icon(self):
        size, s = 48, 4
        img = Image.new("RGBA", (size * s, size * s), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        d.rounded_rectangle([0, 0, size * s - 1, size * s - 1], radius=12 * s,
                            fill="#E4EBF5")
        w = 3 * s
        d.ellipse([8 * s, 17 * s, 28 * s, 34 * s], outline=self.ACCENT, width=w)
        d.ellipse([20 * s, 17 * s, 40 * s, 34 * s], outline=self.ACCENT, width=w)
        return ImageTk.PhotoImage(img.resize((size, size), Image.LANCZOS), master=self.root)

    # ---------- 日志 ----------
    def _build_log_panel(self):
        self.log_panel = tk.Frame(self.root, bg=self.BG)
        self.log_panel.pack(fill="x", side="bottom")
        self.log_header = tk.Frame(self.log_panel, bg=self.BG, cursor="hand2")
        self.log_header.pack(fill="x", side="top")
        tk.Frame(self.log_header, bg=self.LINE, height=1).pack(fill="x", side="top")
        self.log_arrow = tk.Label(self.log_header, text="\u25b8  处理日志",
                                  bg=self.BG, fg=self.TXT_DIM, anchor="w", cursor="hand2")
        self.log_arrow.pack(side="left", padx=10, pady=3)
        for w in (self.log_header, self.log_arrow):
            w.bind("<Button-1>", lambda _e: self.toggle_log())
        self.log_body = tk.Frame(self.log_panel, bg=self.BG)
        self.log_text = scrolledtext.ScrolledText(self.log_body, height=4, state="disabled",
                                                  relief="flat", borderwidth=0,
                                                  bg=self.SURFACE, fg=self.TXT,
                                                  font=(self.FONT, 9))
        self.log_text.pack(fill="both", expand=True, padx=8, pady=(4, 6))

    def toggle_log(self):
        if self.log_visible:
            self.log_body.pack_forget()
        else:
            self.log_body.pack(fill="x", side="top")
        self.log_visible = not self.log_visible
        self.log_arrow.configure(
            text=("\u25be  处理日志" if self.log_visible else "\u25b8  处理日志"))

    def log(self, message):
        if not hasattr(self, "log_text"):
            self.log_notes.append(message)
            return
        self.log_text.configure(state="normal")
        self.log_text.insert("end", message + "\n")
        self.log_text.see("end")
        self.log_text.configure(state="disabled")

    # ---------- 状态栏 ----------
    def _build_status_bar(self):
        bar = tk.Frame(self.root, bg=self.BG)
        bar.pack(fill="x", side="bottom")
        tk.Frame(bar, bg=self.LINE, height=1).pack(fill="x", side="top")
        self.status_label = tk.Label(bar, text="待扫描", bg=self.BG, fg=self.DANGER_FG,
                                     anchor="w")
        self.status_label.pack(side="left", padx=10, pady=3)
        self.backup_label = tk.Label(bar, text="", bg=self.BG, fg=self.INFO_FG, anchor="w")
        self.backup_label.pack(side="left", padx=(0, 10), pady=3)
        self.mode_label = tk.Label(bar, text="", bg=self.BG, fg=self.INFO_FG, anchor="w")
        self.mode_label.pack(side="left", padx=(0, 10), pady=3)
        self.progress_canvas = tk.Canvas(bar, width=self.BAR_W, height=self.BAR_H,
                                         bg=self.BG, highlightthickness=0, bd=0)
        self.progress_canvas.pack(side="right", padx=10, pady=3)
        self.stats_frame = tk.Frame(bar, bg=self.BG)
        self.stats_frame.pack(side="right", padx=(0, 8))
        self.stat_labels = {}
        for i, (key, label, fg) in enumerate((
                ("match", "匹配", self.INFO_FG), ("attach", "源文件", self.INFO_FG),
                ("broken", "断链", self.DANGER_FG), ("lan", "局域网", self.WARN_FG),
                ("done", "已归集", self.OK_FG))):
            if i:
                tk.Label(self.stats_frame, text="·", bg=self.BG, fg=self.TXT_DIM,
                         font=self._note_font()).pack(side="left", padx=3)
            lbl = tk.Label(self.stats_frame, text="%s —" % label, bg=self.BG, fg=fg,
                           font=self._note_font())
            lbl.pack(side="left")
            self.stat_labels[key] = (lbl, label)
        bl, _ = self.stat_labels["broken"]
        bl.configure(cursor="hand2")
        bl.bind("<Button-1>", lambda _e: self._open_from_summary(True))
        self._draw_progress(0.0)

    def _draw_progress(self, ratio):
        cv = getattr(self, "progress_canvas", None)
        if cv is None:
            return
        pad = 1
        w, h = self.BAR_W - pad * 2, self.BAR_H - pad * 2
        try:
            cv.delete("all")
            cv.create_rectangle(pad, pad, pad + w, pad + h,
                                outline=self.BAR_EDGE, fill=self.BAR_TROUGH)
            ratio = max(0.0, min(1.0, ratio or 0.0))
            if ratio > 0:
                cv.create_rectangle(pad + 1, pad + 1, pad + 1 + int((w - 2) * ratio),
                                    pad + h - 1, outline="", fill=self.BAR_FILL)
        except tk.TclError:
            pass

    def update_status(self):
        if not hasattr(self, "status_label"):
            return
        has_folder = bool(self.folder_var.get().strip())
        if has_folder:
            self.status_label.configure(text="已就绪", fg=self.INFO_FG)
        elif getattr(self, "_has_result", False):
            self.status_label.configure(text="示例结果", fg=self.INFO_FG)
        else:
            self.status_label.configure(text="待扫描", fg=self.DANGER_FG)
        if not self.backup_var.get():
            self.backup_label.configure(text="备份关闭", fg=self.WARN_FG)
        elif not self.backup_path_var.get().strip():
            self.backup_label.configure(text="备份无路径", fg=self.DANGER_FG)
        else:
            self.backup_label.configure(text="备份开启", fg=self.INFO_FG)
        move = self.mode_var.get() == "move"
        self.mode_label.configure(text="当前：移动模式" if move else "当前：复制模式",
                                  fg=(self.WARN_FG if move else self.INFO_FG))
        self.move_note.configure(fg=(self.TXT_DIM if move else self.BTN_OFF_FG))

    # ---------- 动作 ----------
    def select_folder(self):
        path = filedialog.askdirectory(title="选择底稿文件夹", mustexist=True)
        if not path:
            return
        self.folder_var.set(os.path.normpath(path))
        self.guide_title.configure(text="已选择：" + self.folder_var.get(), fg=self.TXT)
        self.guide_note.configure(
            text="点击「▶ 扫描链接」，或下方按钮直接打开清单")
        self.log("底稿文件夹：" + self.folder_var.get())
        self.update_status()

    def open_folder(self):
        path = self.folder_var.get().strip()
        if not path or not os.path.isdir(path):
            messagebox.showinfo(APP_NAME, "尚未选择有效的底稿文件夹。", parent=self.root)
            return
        os.startfile(path)

    def refresh_folder(self):
        path = self.folder_var.get().strip()
        if not path:
            messagebox.showinfo(APP_NAME, "请先选择底稿文件夹。", parent=self.root)
            return
        self.log("已刷新：" + path)

    def clear_folder(self):
        if not self.folder_var.get():
            return
        self.folder_var.set("")
        self.guide_title.configure(text="尚未选择底稿文件夹", fg=self.TXT_DIM)
        self.guide_note.configure(
            text="扫描会跳过 _history 与归集目录；局域网源文件默认只识别、不访问")
        self.log("已移除底稿文件夹")
        self.update_status()

    def clear_all(self):
        self.clear_folder()
        self.log("已清空参数")

    def start_scan(self):
        if not self.folder_var.get().strip():
            self.log("[调试] 未选择文件夹，本次用示例路径打开清单。")
        else:
            self.log("底稿文件夹：" + self.folder_var.get().strip())
        self.log("[界面框架] 扫描引擎未接入，下列内容为内置示例数据。")
        self.log("示例：9 份底稿文件 / 11 条链接，用于确认列宽与交互。")
        self._has_result = True
        self.update_status()
        self.show_summary()
        self.open_preview()

    def on_rollback(self):
        messagebox.showinfo(APP_NAME,
                            "回溯依赖扫描批次记录，接入归集引擎后可用。\n\n"
                            "计划位置：" + (self.backup_path_var.get() or "附件\\_history"),
                            parent=self.root)

    def on_settings(self):
        messagebox.showinfo(APP_NAME, "设置面板将在后续版本接入。", parent=self.root)

    def on_about(self):
        messagebox.showinfo(
            f"关于 {APP_NAME}",
            f"{APP_NAME} v{VERSION}\n链接归集 · 审计底稿附件归档\n\n"
            "当前为界面框架版本：主窗口参数区与「链接归集清单」大窗口已就位，\n"
            "扫描、改写、备份引擎尚未接入。", parent=self.root)

    def on_closing(self):
        if self.preview_window is not None:
            try:
                self.preview_window.destroy()
            except tk.TclError:
                pass
        self.root.destroy()

    # ---------- 大窗口：链接归集清单 ----------
    def open_preview(self):
        if self.preview_window is not None:
            try:
                self.preview_window.lift()
                self.preview_window.focus_force()
                return
            except tk.TclError:
                self.preview_window = None

        win = tk.Toplevel(self.root)
        win.title("链接归集清单")
        win.geometry("1160x733")
        win.minsize(1080, 600)
        win.configure(bg=self.BG)
        win.transient(self.root)
        self.preview_window = win
        win.bind("<Destroy>", self._on_preview_destroyed, add="+")
        win.bind("<Escape>", lambda _e: win.destroy())
        try:
            win.grab_set()
        except tk.TclError:
            win.update()
            try:
                win.grab_release()
            except tk.TclError:
                pass
            win.grab_set()

        # 摘要条
        info = tk.Frame(win, bg=self.BG)
        info.pack(fill="x", side="top")
        tk.Label(info, text="扫描", bg=self.BG, fg=self.TXT_DIM).pack(
            side="left", padx=(10, 6), pady=5)
        shown_path = self.folder_var.get().strip()
        if not shown_path:
            shown_path = "示例路径：" + DEMO_FOLDER
        tk.Label(info, text=_ellipsis_middle(shown_path, 40),
                 bg=self.BG, fg=self.TXT, anchor="w").pack(side="left", pady=5)
        tk.Label(info, text="匹配 15 处 · 唯一源文件 7 个", bg=self.BG,
                 fg=self.INFO_FG).pack(side="right", padx=(10, 10), pady=5)
        tk.Label(info, text="局域网源文件 1 处 · 仅复制", bg=self.BG,
                 fg=self.WARN_FG).pack(side="right", pady=5)
        tk.Frame(win, bg=self.LINE, height=1).pack(fill="x", side="top")

        # 工具条
        bar = tk.Frame(win, bg=self.BG)
        bar.pack(fill="x", side="top")
        for text, cmd in (("全选", self.select_all), ("全不选", self.deselect_all),
                          ("全部展开", self.expand_all), ("全部折叠", self.collapse_all)):
            self._outline_btn(bar, text, cmd).pack(side="left", padx=(8, 2) if text == "全选" else 2,
                                                   pady=5)
        self._outline_btn(bar, "取消", win.destroy).pack(side="right", padx=(2, 8), pady=5)
        self.collect_close_btn = self._accent_btn(bar, "\u25b6\u25b6  归集并关闭",
                                                  self.on_collect_close)
        self.collect_close_btn.pack(side="right", padx=2, pady=4)
        self.collect_btn = self._accent_btn(bar, "\u25b6  归集勾选", self.on_collect)
        self.collect_btn.pack(side="right", padx=2, pady=4)

        rename_bar = tk.Frame(win, bg=self.BG)
        rename_bar.pack(fill="x", side="top")
        self.rename_scope_var = tk.BooleanVar(value=False)
        self._make_check(rename_bar, "改名也改源文件", self.rename_scope_var,
                         self._on_rename_scope_change).pack(side="left", padx=(10, 8), pady=(2, 4))
        self.rename_scope_label = tk.Label(rename_bar, bg=self.BG, fg=self.INFO_FG,
                                           anchor="w", font=self._note_font())
        self.rename_scope_label.pack(side="left", padx=(4, 8), pady=(2, 4))
        self._refresh_rename_scope_label()

        tk.Frame(win, bg=self.LINE, height=1).pack(fill="x", side="top")

        # 筛选行
        fbar = tk.Frame(win, bg=self.PANEL)
        fbar.pack(fill="x", side="top")
        self._label(fbar, "筛选").pack(side="left", padx=(10, 4), pady=4)
        self.list_filter_var = tk.StringVar()
        self.list_filter_var.trace_add("write", lambda *_a: self._apply_filter())
        self.filter_entry = ttk.Entry(fbar, textvariable=self.list_filter_var,
                                      style="LC.TEntry", width=18)
        self.filter_entry.pack(side="left", pady=4)
        self._outline_btn(fbar, "清除", self._clear_filter).pack(side="left", padx=4, pady=4)
        self.only_broken_var = tk.BooleanVar(value=False)
        self._make_check(fbar, "仅看断链", self.only_broken_var,
                         self._apply_filter).pack(side="left", padx=(4, 10))
        self.visible_label = self._label(fbar, "")
        self.visible_label.pack(side="left")
        tk.Frame(win, bg=self.LINE, height=1).pack(fill="x", side="top")

        # 操作提示条
        hint = tk.Frame(win, bg="#EDF3FB")
        hint.pack(fill="x", side="top")
        tk.Frame(hint, bg=self.ACCENT, width=3).pack(side="left", fill="y")
        tk.Label(hint,
                 text="点行首勾选归集　·　要统一名称：勾选链接显示文字 / 源文件名前的方框，或键入自定义名称　·　"
                      "未勾选 = 不改名字",
                 bg="#EDF3FB", fg=self.INFO_FG, anchor="w",
                 font=self._note_font()).pack(side="left", padx=8, pady=4)
        tk.Frame(win, bg="#C8C8C8", height=1).pack(fill="x", side="top")

        # 底部状态栏（先占底部）
        status = tk.Frame(win, bg=self.BG)
        status.pack(fill="x", side="bottom")
        tk.Frame(status, bg=self.LINE, height=1).pack(fill="x", side="top")
        self.checked_label = tk.Label(status, text="已选 0 项", bg=self.BG, fg=self.TXT,
                                      anchor="w")
        self.checked_label.pack(side="left", padx=10, pady=3)
        tk.Label(status, text="示例数据 · 扫描引擎未接入", bg="#FDF0D5",
                 fg=self.WARN_FG, padx=6).pack(side="left", padx=(8, 0), pady=3)
        tk.Label(status, text="链接所在位置列：双击 / 右键跳转", bg=self.BG,
                 fg=self.INFO_FG, anchor="e").pack(side="right", padx=10, pady=3)

        # 表格
        table_frame = tk.Frame(win, bg=self.BG)
        table_frame.pack(fill="both", expand=True, padx=8, pady=6)
        cols = ("src", "display", "attach", "custom", "final",
                "refs", "status", "target")
        tree = ttk.Treeview(table_frame, columns=cols, show="tree headings",
                            selectmode="browse", style="LC.Treeview")
        headings = {"#0": "勾选", "src": "链接所在位置", "display": "链接显示文字",
                    "attach": "源文件名", "custom": "自定义名称*",
                    "final": "归档用名", "refs": "被引用次数", "status": "状态",
                    "target": "归档文件名"}
        widths = {"#0": 44, "src": 152, "display": 134, "attach": 134,
                  "custom": 138, "final": 138, "refs": 78,
                  "status": 130, "target": 138}
        for col, text in headings.items():
            tree.heading(col, text=text, anchor="w" if col not in ("#0", "refs") else "center")
            tree.column(col, width=widths[col], anchor="w" if col not in ("#0", "refs") else "center",
                        minwidth=40, stretch=(col == "target"))
        tree.tag_configure("file", background=self.PANEL, foreground=self.TXT)
        tree.tag_configure("broken", foreground=self.DANGER_FG)
        tree.tag_configure("renamed", foreground=self.INFO_FG)
        tree.tag_configure("off", foreground="#8A8A8A")
        tree.tag_configure("folder", foreground=self.INFO_FG)
        tree.tag_configure("merged", foreground=self.OK_FG)
        tree.tag_configure("warn", foreground=self.WARN_FG)
        tree.tag_configure("ok", foreground=self.TXT)
        tree.tag_configure("normal", foreground=self.TXT_DIM)

        yscroll = _ZScrollbar(table_frame, command=tree.yview,
                              trough=self.SURFACE, thumb=self.BORDER)
        xscroll = ttk.Scrollbar(table_frame, orient="horizontal", command=tree.xview,
                                 style="LC.Horizontal.TScrollbar")
        tree.configure(
            yscrollcommand=lambda *a: (yscroll.set(*a), self._schedule_marks()),
            xscrollcommand=lambda *a: (xscroll.set(*a), self._schedule_marks()))
        tree.bind("<Configure>", lambda _e: self._schedule_marks())
        tree.bind("<<TreeviewOpen>>", lambda _e: self._schedule_marks())
        tree.bind("<<TreeviewClose>>", lambda _e: self._schedule_marks())
        self._pick_boxes = {}
        tree.grid(row=0, column=0, sticky="nsew")
        yscroll.grid(row=0, column=1, sticky="ns")
        xscroll.grid(row=1, column=0, sticky="ew")
        table_frame.rowconfigure(0, weight=1)
        table_frame.columnconfigure(0, weight=1)
        self.tree = tree
        self._populate_demo()

        tree.bind("<Button-1>", self._on_tree_click)
        tree.bind("<Double-Button-1>", self._on_tree_double_click)
        tree.bind("<Button-3>", self._on_tree_right_click)
        win.update_idletasks()
        sw, sh = win.winfo_screenwidth(), win.winfo_screenheight()
        x = self.root.winfo_rootx() + (self.root.winfo_width() - win.winfo_width()) // 2
        y = self.root.winfo_rooty() + (self.root.winfo_height() - win.winfo_height()) // 2
        win.geometry("+%d+%d" % (max(0, min(x, sw - win.winfo_width())),
                                 max(0, min(y, sh - win.winfo_height()))))
        win.lift()
        self._apply_filter()
        if self._pending_broken_filter:
            self._pending_broken_filter = False
            self.only_broken_var.set(True)
            self._apply_filter()
        self.update_checked()

    def _on_preview_destroyed(self, event):
        if event.widget is not getattr(self, "preview_window", None):
            return
        self.preview_window = None
        self._pending_broken_filter = False
        self._has_result = False
        self.tree = None
        self._row_state = {}
        self._pick_boxes = {}

    def _populate_demo(self):
        tree = self.tree
        self._row_state = {}
        for fi, (fname, rows) in enumerate(self.demo_files):
            parent = tree.insert("", "end", text="", open=True,
                                 values=(fname, "", "", "", "",
                                         "%d 处" % len(rows), "", ""),
                                 tags=("file",))
            self._row_state[parent] = {"kind": "file", "children": [], "checked": False,
                                       "index": fi, "visible": True, "attached": True}
            for ri, row in enumerate(rows):
                disabled = row["state"] in ("broken", "off")
                row.setdefault("picked", False)
                iid = tree.insert(parent, "end", text="",
                                  values=(row["src"], _pick_cell(row["display"]),
                                          _pick_cell(row["attach"]), _pick_cell(row["custom"], False),
                                          row["final"],
                                          row["refs"], row["status"], row["target"]),
                                  tags=(row["state"],))
                self._row_state[iid] = {"kind": "row", "row": row, "checked": bool(row["check"]),
                                        "disabled": disabled, "parent": parent,
                                        "index": ri, "visible": True, "attached": True}
                self._row_state[parent]["children"].append(iid)
        # 父行勾选态 = 子行全选
        for iid, st in list(self._row_state.items()):
            if st["kind"] != "file":
                continue
            eff = [c for c in st["children"] if not self._row_state[c]["disabled"]]
            st["checked"] = bool(eff) and all(self._row_state[c]["checked"] for c in eff)
        self._repaint_checks()
        for iid, st in self._row_state.items():
            if st["kind"] == "row":
                self._update_pick_boxes(iid)
        self._schedule_marks()

    def _row_icon(self, iid):
        st = self._row_state.get(iid)
        if st is None:
            return self._check_image(False, disabled=True)
        if st["kind"] == "file":
            if not st["children"]:
                return self._check_image(False, disabled=True)
            all_off = all(self._row_state[c]["disabled"] for c in st["children"])
            if all_off:
                return self._check_image(False, disabled=True)
            return self._check_image(bool(st["checked"]))
        if st["disabled"]:
            return self._check_image(False, disabled=True)
        return self._check_image(bool(st["checked"]))

    def _repaint_checks(self):
        tree = self.tree
        if tree is None:
            return
        for iid in self._row_state:
            try:
                tree.item(iid, image=self._row_icon(iid))
            except tk.TclError:
                return

    def _on_tree_click(self, event):
        tree = self.tree
        if tree is None:
            return
        iid = tree.identify_row(event.y)
        if not iid:
            return
        col = tree.identify_column(event.x)
        # Tk 把格子最左侧几像素判给前一列，按实际 bbox 重判，整格都能命中
        for c in ("#0", "#1", "#2", "#3", "#4", "#5", "#6", "#7", "#8"):
            b = tree.bbox(iid, c)
            if b and b[0] <= event.x < b[0] + b[2]:
                col = c
                break
        st = self._row_state.get(iid)
        if st is None:
            return
        if col == "#0":
            self._toggle_row_check(iid)
            return
        if st["kind"] != "row":
            return
        tree.selection_set(iid)
        if st["disabled"]:
            return
        if col in ("#2", "#3"):
            kind = {"#2": "显示名称", "#3": "附件名称"}[col]
            if self._in_pick_box(iid, col, event.x):
                self._pick_name(iid, kind)
        elif col == "#4":
            self._begin_custom_edit(iid, col)
        return

    def _toggle_row_check(self, iid):
        st = self._row_state.get(iid)
        if st is None:
            return
        if st["kind"] == "file":
            eff = [c for c in st["children"]
                   if not self._row_state[c]["disabled"] and self._row_state[c]["visible"]]
            if not eff:
                return
            target = not st["checked"]
            for c in eff:
                self._row_state[c]["checked"] = target
            st["checked"] = target
        else:
            if st["disabled"]:
                return
            st["checked"] = not st["checked"]
            p = self._row_state.get(st["parent"])
            if p:
                eff = [c for c in p["children"] if not self._row_state[c]["disabled"]]
                p["checked"] = bool(eff) and all(self._row_state[c]["checked"] for c in eff)
        self._repaint_checks()
        self.update_checked()

    # ---------- 名称决议：三选一与自定义编辑 ----------
    def _compute_final(self, row):
        if row.get("state") == "folder" or not row.get("picked"):
            return "—"
        keep = row.get("keep")
        if keep == "自定义":
            return row["custom"].strip() or "—"
        if keep == "显示名称":
            disp = row["display"].strip()
            ext = os.path.splitext(row["attach"])[1]
            if not os.path.splitext(disp)[1] and ext:
                return disp + ext
            return disp
        if keep == "附件名称":
            return row["attach"]
        return "—"

    def _refresh_row(self, iid):
        st = self._row_state[iid]
        row = st["row"]
        row["final"] = self._compute_final(row)
        self.tree.item(iid, values=(row["src"], _pick_cell(row["display"]),
                                    _pick_cell(row["attach"]), _pick_cell(row["custom"], False),
                                    row["final"], row["refs"],
                                    row["status"], row["target"]),
                       tags=(row["state"],))
        self._update_pick_boxes(iid)
        self.update_checked()

    PICK_COL = {"显示名称": "#2", "附件名称": "#3"}

    def _state_fg(self, state):
        return {"ok": self.TXT, "merged": self.OK_FG, "warn": self.WARN_FG,
                "normal": self.TXT_DIM, "broken": self.DANGER_FG}.get(state, "#8A8A8A")

    def _pick_name(self, iid, keep):
        row = self._row_state[iid]["row"]
        if row["state"] == "folder":
            messagebox.showinfo(APP_NAME, "链接指向文件夹，源文件名不可更改。",
                                parent=self.preview_window)
            return
        if row["custom"].strip():
            messagebox.showinfo(APP_NAME, "已键入自定义名称，请先清空再选链接显示文字 / 源文件名。",
                                parent=self.preview_window)
            return
        if row.get("picked") and row.get("keep") == keep:
            row["keep"] = "—"
            row["picked"] = False
        else:
            row["keep"] = keep
            row["picked"] = True
        self._refresh_row(iid)

    # 名称列左侧勾选框：Treeview 单元格不能放真控件，用小画布叠在格子左侧。
    def _in_pick_box(self, iid, col, x):
        bbox = self.tree.bbox(iid, col)
        return bool(bbox) and bbox[0] + 1 <= x < bbox[0] + 17

    def _update_pick_boxes(self, iid):
        boxes = getattr(self, "_pick_boxes", None)
        if boxes is None:
            return
        st = self._row_state.get(iid)
        if st is None or st["kind"] != "row":
            return
        row = st["row"]
        is_folder = row["state"] == "folder"
        has_custom = bool(row["custom"].strip())
        for kind, col in self.PICK_COL.items():
            key = (iid, kind)
            cv = boxes.get(key)
            if cv is None:
                cv = tk.Canvas(self.tree, width=16, height=16, bg=self.SURFACE,
                               highlightthickness=0, bd=0, cursor="hand2")
                cv.bind("<Button-1>", lambda _e, i=iid, k=kind: self._pick_name(i, k))
                boxes[key] = cv
            checked = bool(row.get("picked") and row.get("keep") == kind)
            cv.delete("all")
            cv._box_img = self._check_image(checked, disabled=is_folder or has_custom)
            cv.create_image(0, 0, anchor="nw", image=cv._box_img)
            cv.configure(cursor="arrow" if is_folder or has_custom else "hand2")
        self._schedule_marks()

    def _schedule_marks(self):
        tree = getattr(self, "tree", None)
        if tree is not None:
            tree.after_idle(self._reposition_pick_boxes)

    def _reposition_pick_boxes(self):
        tree = getattr(self, "tree", None)
        if tree is None:
            return
        for (iid, kind), cv in getattr(self, "_pick_boxes", {}).items():
            st = self._row_state.get(iid)
            if st is None or not st.get("visible", True) or not st.get("attached", True):
                cv.place_forget()
                continue
            bbox = tree.bbox(iid, self.PICK_COL.get(kind, "#3"))
            if not bbox:
                cv.place_forget()
                continue
            x, y, _w, h = bbox
            cv.place(x=x + 1, y=y + (h - 16) // 2)

    def _begin_custom_edit(self, iid, col):
        self._end_custom_edit(save=True)
        bbox = self.tree.bbox(iid, col)
        if not bbox:
            return
        row = self._row_state[iid]["row"]
        if row["state"] == "folder":
            messagebox.showinfo(APP_NAME, "链接指向文件夹，源文件名不可更改。",
                                parent=self.preview_window)
            return
        if row.get("picked") and row.get("keep") in ("显示名称", "附件名称"):
            messagebox.showinfo(APP_NAME, "已勾选链接显示文字 / 源文件名，请先取消再编辑自定义名称。",
                                parent=self.preview_window)
            return
        x, y, w, h = bbox
        entry = tk.Entry(self.tree, bg="#FFFFFF", fg=self.TXT,
                         insertbackground=self.TXT, relief="solid", borderwidth=1,
                         font=(self.FONT, 9), highlightthickness=1,
                         highlightcolor=self.ACCENT)
        entry.insert(0, row["custom"])
        entry.place(x=x + 2, y=y, width=max(20, w - 4), height=h)
        entry.focus_set()
        entry.selection_range(0, "end")
        editor = (entry, iid)
        self._custom_editor = editor
        entry.bind("<Return>", lambda _e, ed=editor: self._end_custom_edit(True, ed))
        entry.bind("<Escape>", lambda _e, ed=editor: self._end_custom_edit(False, ed))
        entry.bind("<FocusOut>", lambda _e, ed=editor: self._end_custom_edit(True, ed))

    def _end_custom_edit(self, save, editor=None):
        current = getattr(self, "_custom_editor", None)
        if editor is not None:
            if current is None or current[0] is not editor[0]:
                return
        elif not current:
            return
        else:
            editor = current
        entry, iid = editor
        self._custom_editor = None
        value = entry.get().strip()
        entry.destroy()
        if not save:
            return
        row = self._row_state[iid]["row"]
        row["custom"] = value
        if value:
            row["keep"] = "自定义"
            row["picked"] = True
        elif row.get("keep") == "自定义":
            row["keep"] = "—"
            row["picked"] = False
        self._refresh_row(iid)

    # ---------- 清单筛选 ----------
    def _clear_filter(self):
        self.list_filter_var.set("")
        self.only_broken_var.set(False)
        self._apply_filter()

    def _apply_filter(self):
        tree = self.tree
        if tree is None or not hasattr(self, "list_filter_var"):
            return
        self._end_custom_edit(save=True)
        kw = self.list_filter_var.get().strip().lower()
        only_broken = self.only_broken_var.get()
        for iid, st in self._row_state.items():
            if st["kind"] != "row":
                continue
            row = st["row"]
            hay = " ".join(str(row.get(k, "")) for k in
                           ("src", "display", "attach", "custom", "final", "status", "target")).lower()
            show = (not kw or kw in hay) and (
                not only_broken or row["state"] in ("broken", "renamed"))
            st["visible"] = show
        for iid, st in self._row_state.items():
            if st["kind"] == "file":
                kids = st["children"]
                fname = str(tree.item(iid, "values")[0]).lower()
                st["visible"] = (any(self._row_state[c]["visible"] for c in kids)
                                 or (bool(kw) and kw in fname))
                self._set_attached(iid, "", st["index"], st["visible"])
            else:
                p = self._row_state[st["parent"]]
                show = st["visible"] and p["visible"]
                self._set_attached(iid, st["parent"], st["index"], show)
        self._update_visible_label()
        self.update_checked()
        self._schedule_marks()

    def _set_attached(self, iid, parent, index, show):
        st = self._row_state[iid]
        try:
            if show and not st["attached"]:
                self.tree.reattach(iid, parent, index)
                st["attached"] = True
            elif not show and st["attached"]:
                self.tree.detach(iid)
                st["attached"] = False
        except tk.TclError:
            pass

    def _update_visible_label(self):
        label = getattr(self, "visible_label", None)
        if label is None:
            return
        rows = [st for st in self._row_state.values() if st["kind"] == "row"]
        vis = sum(1 for st in rows if st["visible"] and st["attached"])
        label.configure(text="显示 %d / %d 条" % (vis, len(rows)))

    # 跳转只在链接所在位置列（数据列 #1）触发：双击跳转、右键菜单同入口。
    # 链接显示文字 / 源文件名 / 自定义三列左侧有勾选框，跳转必须与它们隔开避免误触。
    def _in_column(self, iid, col, x):
        bbox = self.tree.bbox(iid, col)
        return bool(bbox) and bbox[0] <= x < bbox[0] + bbox[2]

    def _on_tree_double_click(self, event):
        tree = self.tree
        if tree is None:
            return
        iid = tree.identify_row(event.y)
        st = self._row_state.get(iid)
        if not st or st["kind"] != "row":
            return
        if not self._in_column(iid, "#1", event.x):
            return
        self._jump_to_source(iid)

    def _jump_to_source(self, iid):
        tree = self.tree
        st = self._row_state[iid]
        row = st["row"]
        if row["state"] in ("broken", "renamed"):
            prefill = (os.path.join(row["origin_dir"], row["found"])
                       if row.get("found") else None)
            self.open_repair_dialog(tree.item(st["parent"], "values")[0], row, prefill)
            return
        if st["disabled"]:
            return
        messagebox.showinfo(APP_NAME,
                            "跳转依赖磁盘定位，接入扫描引擎后可用。\n\n底稿文件：%s"
                            % tree.item(st["parent"], "values")[0], parent=self.preview_window)

    # 右键按列分流：链接所在位置列 → 跳转；源文件名列 → 改选源文件；其余列不弹菜单
    def _on_tree_right_click(self, event):
        tree = self.tree
        if tree is None:
            return
        iid = tree.identify_row(event.y)
        st = self._row_state.get(iid)
        if not st or st["kind"] != "row":
            return
        in_src = self._in_column(iid, "#1", event.x)
        in_attach = self._in_column(iid, "#3", event.x)
        if not in_src and not in_attach:
            return
        old = getattr(self, "_ctx_menu", None)
        if old is not None:
            old.destroy()
        menu = tk.Menu(tree, tearoff=0, bg=self.SURFACE, fg=self.TXT,
                       activebackground=self.ACCENT, activeforeground="#FFFFFF",
                       font=(self.FONT, 9))
        if in_src:
            menu.add_command(label="跳转到链接所在位置",
                             command=lambda: self._jump_to_source(iid))
        else:
            menu.add_command(label="改选源文件",
                             command=lambda: self._change_reference(iid))
        self._ctx_menu = menu
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()

    def _change_reference(self, iid):
        st = self._row_state.get(iid)
        if not st or st["kind"] != "row":
            return
        row = st["row"]
        if row["state"] == "folder":
            messagebox.showinfo(APP_NAME, "链接指向文件夹，源文件名不可更改。",
                                parent=self.preview_window)
            return
        folder = row.get("origin_dir") or DEMO_FOLDER
        name = row.get("orig_attach") or row["attach"]
        self.log("[改选源文件] %s · 源文件夹：%s" % (name, folder))
        if os.path.isdir(folder):
            os.startfile(folder)
        else:
            messagebox.showinfo(
                APP_NAME,
                "示例路径不存在，接口已就绪：\n\n源文件夹：%s\n源文件：%s\n\n"
                "接入扫描引擎后，将打开源文件夹供你改选源文件。"
                % (folder, name), parent=self.preview_window)

    def _checked_rows(self):
        return [iid for iid, st in self._row_state.items()
                if st["kind"] == "row" and st["checked"] and not st["disabled"]
                and st.get("visible", True)]

    def update_checked(self):
        label = getattr(self, "checked_label", None)
        if label is None:
            return
        rows = self._checked_rows()
        n = len(rows)
        rename_only = sum(1 for iid in rows
                          if self._row_state[iid]["row"]["state"] == "normal"
                          and self._row_state[iid]["row"].get("picked"))
        if rename_only:
            label.configure(text="已选 %d 项（其中仅改名 %d 项）" % (n, rename_only))
        else:
            label.configure(text="已选 %d 项" % n)

    def select_all(self):
        for st in self._row_state.values():
            if st["kind"] == "row" and not st["disabled"] and st.get("visible", True):
                st["checked"] = True
        for st in self._row_state.values():
            if st["kind"] == "file":
                st["checked"] = any(self._row_state[c]["checked"] for c in st["children"])
        self._repaint_checks()
        self.update_checked()

    def deselect_all(self):
        for st in self._row_state.values():
            if st["kind"] == "row":
                st["checked"] = False
            else:
                st["checked"] = False
        self._repaint_checks()
        self.update_checked()

    def expand_all(self):
        if self.tree is None:
            return
        for iid, st in self._row_state.items():
            if st["kind"] == "file":
                self.tree.item(iid, open=True)

    def collapse_all(self):
        if self.tree is None:
            return
        for iid, st in self._row_state.items():
            if st["kind"] == "file":
                self.tree.item(iid, open=False)

    def on_collect(self):
        checked = self._checked_rows()
        if not checked:
            messagebox.showinfo(APP_NAME, "请先勾选要归集的链接。", parent=self.preview_window)
            return
        rows = [self._row_state[iid]["row"] for iid in checked]
        rename_only = sum(1 for r in rows if r["state"] == "normal")
        renamed_fix = sum(1 for r in rows if r["state"] == "renamed")
        plain = len(rows) - rename_only - renamed_fix
        lines = ["归集引擎未接入（界面框架阶段）。", "", "已选 %d 项；接入后将执行：" % len(rows)]
        if plain:
            lines.append("· 归集 %d 项：备份 → 复制 → 改写 → 校验" % plain)
        if renamed_fix:
            lines.append("· 改名修复 %d 项：重指链接 → 复制改名文件进附件 → 改写 → 校验"
                         % renamed_fix)
        if rename_only:
            lines.append("· 仅改名 %d 项：改名 + 改写，不复制文件" % rename_only)
        messagebox.showinfo(APP_NAME, "\n".join(lines), parent=self.preview_window)

    def on_collect_close(self):
        self.on_collect()


def main():
    if Image is None:
        root = tk.Tk()
        root.withdraw()
        messagebox.showerror(APP_NAME, "缺少 Pillow 依赖，无法绘制界面。")
        return
    root = tk.Tk()
    app = RefilingApp(root)
    root.protocol("WM_DELETE_WINDOW", app.on_closing)
    root.mainloop()


if __name__ == "__main__":
    main()
