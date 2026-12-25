"""Independent Windows editor with separate local-Python and Bedrock execution."""
import builtins
from bisect import bisect_right
import codecs
import ctypes
from ctypes import wintypes
import io
import json
import keyword
import os
from pathlib import Path
import queue
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import tokenize
import webbrowser
import tkinter as tk
from tkinter import filedialog, font as tkfont, messagebox, simpledialog, ttk

from compiler import ACTIONS, VALUES, compile_script

from editor_reference import REFERENCES, matching_entries
from editor_workspace import DEFAULT_RECOVERY, MAX_TABS, read_drafts, write_drafts
from editor_context import completion as api_completion
from editor_llm import LLMPanel

ROOT = Path(__file__).resolve().parent
FLAGS = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0


def interpreter():
    p=Path(sys.executable)
    return str(p.with_name("python.exe") if p.name.casefold()=="pythonw.exe" else p)


def game_foreground():
    if os.name != "nt":
        return False
    u=ctypes.WinDLL("user32")
    k=ctypes.WinDLL("kernel32")
    u.GetForegroundWindow.restype=wintypes.HWND
    u.GetWindowThreadProcessId.argtypes=[wintypes.HWND,ctypes.POINTER(wintypes.DWORD)]
    k.OpenProcess.argtypes=[wintypes.DWORD,wintypes.BOOL,wintypes.DWORD]
    k.OpenProcess.restype=wintypes.HANDLE
    k.QueryFullProcessImageNameW.argtypes=[wintypes.HANDLE,wintypes.DWORD,wintypes.LPWSTR,ctypes.POINTER(wintypes.DWORD)]
    k.CloseHandle.argtypes=[wintypes.HANDLE]
    front=u.GetForegroundWindow()
    def name(hwnd):
        pid=wintypes.DWORD()
        u.GetWindowThreadProcessId(hwnd,ctypes.byref(pid))
        handle=k.OpenProcess(0x1000,False,pid.value)
        if not handle:
            return ""
        try:
            b=ctypes.create_unicode_buffer(1024)
            length=wintypes.DWORD(len(b))
            return Path(b.value).name.lower() if k.QueryFullProcessImageNameW(handle,0,b,ctypes.byref(length)) else ""
        finally:
            k.CloseHandle(handle)
    if not front:
        return False
    exe=name(front)
    if exe=="minecraft.windows.exe":
        return u.GetForegroundWindow()==front
    if exe!="applicationframehost.exe":
        return False
    cbtype=ctypes.WINFUNCTYPE(wintypes.BOOL,wintypes.HWND,wintypes.LPARAM)
    u.EnumChildWindows.argtypes=[wintypes.HWND,cbtype,wintypes.LPARAM]
    hits=[]
    @cbtype
    def check(w,_):
        if name(w)=="minecraft.windows.exe":
            hits.append(True)
            return False
        return True
    u.EnumChildWindows(front,check,0)
    return bool(hits) and u.GetForegroundWindow()==front


THEMES = {
    "dark": dict(window="#171b22", panel="#202630", canvas="#1a1f27",
                 text="#e4eaf3", muted="#a8b5c6", border="#394454",
                 button="#2b3441", hover="#384659", selected="#344e72",
                 accent="#9bc5ff", gutter="#1d232c", disabled="#8291a5",
                 active="#2a3545", error="#55303c", search="#544723", match="#72582e"),
    "light": dict(window="#e9edf3", panel="#f2f5f9", canvas="#ffffff",
                  text="#19283a", muted="#4c6076", border="#c3cddd",
                  button="#e3e9f1", hover="#d4e1f0", selected="#c6dcf8",
                  accent="#194d91", gutter="#f0f3f7", disabled="#63748a",
                  active="#eaf2fc", error="#ffe1df", search="#fff1ac", match="#f8c575"),
}

def load_theme(path):
    if path is not None:
        try:
            value = path.read_text(encoding="utf-8").strip()
            if value in THEMES:
                return value
        except (OSError, UnicodeError):
            pass
    return "dark"

DEFAULT_CODE_FONT_SIZE = 13
MIN_CODE_FONT_SIZE = 9
MAX_CODE_FONT_SIZE = 32

def load_code_font_size(path):
    if path is not None:
        try:
            value = int(path.read_text(encoding="utf-8").strip())
            if MIN_CODE_FONT_SIZE <= value <= MAX_CODE_FONT_SIZE:
                return value
        except (OSError, ValueError):
            pass
    return DEFAULT_CODE_FONT_SIZE

def save_preference(path, value):
    if path is None:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as f:
        tmp = Path(f.name)
        try:
            f.write(value + "\n")
            f.close()
            tmp.replace(path)
        finally:
            tmp.unlink(missing_ok=True)


def save_theme(path, value):
    if value in THEMES:
        save_preference(path, value)


CODE_COLORS = {
    "keyword": "#7928a1",
    "string": "#a13a23",
    "comment": "#47714c",
    "number": "#006b72",
    "definition": "#254f9a",
    "builtin": "#8b3f00",
    "pyworld": "#1458af",
}
PYWORLD_NAMES = ACTIONS | VALUES | {"on_event", "pyworld"}
BUILTIN_NAMES = {name for name in dir(builtins) if not name.startswith("_")}
PYTHON_KEYWORDS = set(keyword.kwlist)
COMPLETION_NAMES = sorted(PYWORLD_NAMES | BUILTIN_NAMES | PYTHON_KEYWORDS)
WORD_END = re.compile(r"[^\W\d]\w*$")
WORD_TAIL = re.compile(r"\w*")


def syntax_spans(source):
    definitions = False
    strings = []
    try:
        for part in tokenize.generate_tokens(io.StringIO(source).readline):
            name = part.string
            kind = tokenize.tok_name[part.type]
            style = None
            if kind in {"STRING", "FSTRING_START", "FSTRING_MIDDLE", "FSTRING_END"}:
                style = "string"
                if kind == "FSTRING_START":
                    strings.append(part.start)
                elif kind == "FSTRING_END" and strings:
                    strings.pop()
            elif kind in {"COMMENT", "NUMBER"}:
                style = kind.lower()
            elif kind == "NAME":
                if name in PYTHON_KEYWORDS:
                    style = "keyword"
                    definitions = name in {"def", "class"}
                elif definitions:
                    style = "definition"
                    definitions = False
                elif name in PYWORLD_NAMES:
                    style = "pyworld"
                elif name in BUILTIN_NAMES:
                    style = "builtin"
            if style and part.start != part.end:
                yield style, part.start, part.end
    except tokenize.TokenError as error:
        message, start = error.args
        if "string" in message.lower():
            lines = source.split("\n")
            end = (len(lines), len(lines[-1]))
            yield "string", strings[0] if strings else start, end
    except (IndentationError, SyntaxError):
        # While typing, keep all complete tokens seen before the edit.
        pass


class Editor:
    def __init__(self, window, recovery_file=DEFAULT_RECOVERY):
        self.root=window
        self.recovery_file = recovery_file
        self.saved_draft_state = None
        self.recovery_error = None
        self.buffers = []
        self.active_buffer = None
        self.buffer_serial = 0
        self.problem_rows = []
        self.sent_buffer = None
        self.practice_origin = None
        self.bridge=None
        self.practice=None
        self.queue=queue.Queue(512)
        self.file=None
        self.state="idle"
        self.first_focus=None
        self.last_focus=None
        self.run_requested_at = None
        self.go_requested_at = None
        self.sent_source = None
        self.trace_enabled = tk.BooleanVar(value=True)
        self.trace_line = 0
        self.trace_recent = False
        self.execution_phase = None
        self.connected_pack = None
        self.connection_qa = None
        self.trace_widget = None
        self.trace_mark = None
        self.diagnostic_source = None
        self.session=tempfile.TemporaryDirectory(prefix="PyWorldIndependent-")
        self.status=tk.StringVar(value="未接続")
        window.title("PyWorld Bridge")
        window.geometry("1160x760")
        window.minsize(780,500)
        self.theme_path = recovery_file.with_name("appearance.txt") if recovery_file else None
        self.appearance = tk.StringVar(value=load_theme(self.theme_path))
        self.font_size_path = recovery_file.with_name("code-font-size.txt") if recovery_file else None
        self.code_font_size = tk.IntVar(value=load_code_font_size(self.font_size_path))
        self.font_size_status = tk.StringVar(value=f"{self.code_font_size.get()} pt")
        self.dark_mode = tk.BooleanVar(value=self.appearance.get() == "dark")
        self.theme_styles = ttk.Style(window)
        self.theme_styles.theme_use("clam")
        self.root.option_add("*Font", ("Meiryo UI", 10))
        tools=ttk.Frame(window,padding=(10,7));tools.pack(fill="x")
        for label,cmd in (("新規",self.new_tab),("開く",self.open),("保存",self.save),("構文チェック",self.syntax)):
            ttk.Button(tools,text=label,command=cmd).pack(side="left",padx=2)
        self.samples=ttk.Combobox(tools,values=("if・while入門","小さな建築入門","Python基礎","コマンド練習","夜のバトル","ブロック観察","チェックポイント走","庭の東屋","宝物庫の仕掛け","円塔の建築"),width=17,state="readonly")
        self.samples.set("サンプル")
        self.samples.pack(side="left",padx=6)
        self.samples.bind("<<ComboboxSelected>>",self.sample)
        self.run_button=ttk.Button(tools,text="マイクラで実行",command=self.game_run,style="Primary.TButton")
        self.run_button.pack(side="right",padx=2)
        self.stop_button=ttk.Button(tools,text="実行を停止",command=self.game_stop)
        self.stop_button.pack(side="right",padx=2)
        docs = ttk.Menubutton(tools, text="ドキュメント", underline=0)
        docs.pack(side="right", padx=4)
        self.document_menu = tk.Menu(docs, tearoff=False)
        self.document_menu.add_command(label="使い方ガイド", command=self.open_guide, accelerator="F1")
        self.document_menu.add_command(label="APIリファレンス（関数・イベント）", command=self.open_api_reference)
        self.document_menu.add_command(label="対応範囲・検証状況", command=lambda: self.open_reference("CAPABILITY_MATRIX.md", "対応範囲・検証状況"))
        self.document_menu.add_separator()
        self.document_menu.add_command(label="Windowsのドキュメントを開く", command=self.open_documents_folder)
        self.document_menu.add_separator()
        self.document_menu.add_command(label="QA：接続済みのまま再実行20周", command=self.start_connection_qa)
        docs.configure(menu=self.document_menu)
        self.document_view = None
        window.bind("<F1>", lambda _: self.open_guide())
        split=ttk.Panedwindow(window,orient="vertical");split.pack(fill="both",expand=True,padx=7,pady=(0,7))
        up=ttk.Frame(split);split.add(up,weight=5)
        editor_split = ttk.Panedwindow(up, orient="horizontal")
        editor_split.pack(fill="both", expand=True)
        sidebar = ttk.Frame(editor_split, width=170, padding=(6, 4))
        ttk.Label(sidebar, text="開いているファイル", style="Section.TLabel").pack(fill="x", padx=4, pady=(3,7))
        self.file_list = ttk.Treeview(sidebar, show="tree", selectmode="browse", height=5)
        self.file_list.column("#0", width=155, minwidth=75, stretch=True)
        self.file_list.pack(fill="both", expand=True)
        self.file_list.bind("<ButtonRelease-1>", self.select_file_item)
        self.file_list.bind("<Return>", self.select_file_item)
        editor_split.add(sidebar, weight=0)
        surface = ttk.Frame(editor_split)
        editor_split.add(surface, weight=1)
        self.create_editing_surface(surface)
        view = ttk.Menubutton(self.editor_header, text="表示")
        menu = tk.Menu(view, tearoff=False)
        for title, value in (("ダーク", "dark"), ("ライト", "light")):
            menu.add_radiobutton(label=title, variable=self.appearance, value=value, command=self.change_theme)
        menu.add_separator()
        self.font_size_menu = tk.Menu(menu, tearoff=False)
        self.font_size_menu.add_command(label="拡大", accelerator="Ctrl+＋ / Ctrl+＝",
                                        command=lambda: self.zoom_code(1))
        self.font_size_menu.add_command(label="縮小", accelerator="Ctrl+－",
                                        command=lambda: self.zoom_code(-1))
        self.font_size_menu.add_command(label="標準に戻す (13 pt)", accelerator="Ctrl+0",
                                        command=lambda: self.set_code_font_size(DEFAULT_CODE_FONT_SIZE))
        self.font_size_menu.add_separator()
        for size in range(MIN_CODE_FONT_SIZE, MAX_CODE_FONT_SIZE + 1):
            self.font_size_menu.add_radiobutton(label=f"{size} pt", variable=self.code_font_size,
                                                value=size, command=self.apply_code_font_size)
        menu.add_cascade(label="コードの文字サイズ", menu=self.font_size_menu)
        menu.add_separator()
        menu.add_checkbutton(label="マイクラの実行行を表示", variable=self.trace_enabled, command=self.toggle_trace)
        menu.add_command(label="検索", accelerator="Ctrl+F", command=self.open_find)
        view.configure(menu=menu)
        view.pack(side="right", padx=3)
        self.setup_code_assist()
        self.bind_code_widget(self.code)
        self.apply_editor_theme()
        self.bind_editor_keys()
        low=ttk.Frame(split);split.add(low,weight=2)
        tabs=ttk.Notebook(low);tabs.pack(fill="both",expand=True)
        game=ttk.Frame(tabs,padding=6);tabs.add(game,text="マイクラ接続")
        bar=ttk.Frame(game);bar.pack(fill="x")
        self.connect=ttk.Button(bar,text="接続コマンドをコピー",command=self.pair);self.connect.pack(side="left")
        ttk.Label(bar,textvariable=self.status).pack(side="left",padx=10)
        self.start_button=ttk.Button(bar,text="今すぐ開始",command=self.game_go)
        self.start_button.pack(side="right")
        self.game_log=tk.Text(game,height=6,state="disabled",wrap="word",font=("Consolas",11))
        self.game_log.pack(fill="both",expand=True,pady=(6,0))
        py=ttk.Frame(tabs,padding=6);tabs.add(py,text="普通のPython")
        pb=ttk.Frame(py);pb.pack(fill="x")
        ttk.Button(pb,text="Pythonを実行",command=self.local_run).pack(side="left")
        ttk.Button(pb,text="Pythonを停止",command=self.local_stop).pack(side="left",padx=6)
        ttk.Label(pb,text="このPC上で実行。自分で書いた信頼できるコードだけ。").pack(side="left")
        self.py_log=tk.Text(py,height=5,state="disabled",wrap="word",font=("Consolas",11));self.py_log.pack(fill="both",expand=True,pady=5)
        self.py_input=ttk.Entry(py);self.py_input.pack(side="left",fill="x",expand=True)
        self.py_input.bind("<Return>",self.local_send)
        ttk.Button(py,text="入力を送る",command=self.local_send).pack(side="right")
        guide=ttk.Frame(tabs,padding=6);tabs.add(guide,text="マイクラ命令一覧")
        self.tabs = tabs
        self.game_tab = game
        self.create_reference_tab(guide)
        problems = ttk.Frame(tabs, padding=6)
        tabs.add(problems, text="問題")
        self.create_problems_tab(problems)
        self.problems_tab = problems
        local = ttk.Frame(tabs, padding=6)
        tabs.add(local, text="ローカルLLM")
        self.llm_panel = LLMPanel(local, self, profiles_path=None if recovery_file is None else recovery_file.with_name("local-llm.json"))
        self.load_recovery()
        self.apply_editor_theme()
        self.recovery_job = self.root.after(1400, self.recovery_tick)
        window.protocol("WM_DELETE_WINDOW",self.close)
        self.refresh("idle")
        self.poll_job = self.root.after(50, self.poll)

    def create_editing_surface(self, pane):
        self.editor_panel = pane
        pane.columnconfigure(0, weight=1)
        pane.rowconfigure(2, weight=1)
        self.active_file = tk.StringVar(value="無題.py")
        self.cursor_status = tk.StringVar(value="行 1  列 1")
        header = ttk.Frame(pane, padding=(4, 3), style="TabStrip.TFrame")
        self.editor_header = header
        header.grid(row=0, column=0, sticky="ew")
        strip = ttk.Frame(header, style="TabStrip.TFrame")
        strip.pack(side="left", fill="x", expand=True)
        self.tab_canvas = tk.Canvas(strip, relief="flat", borderwidth=0, highlightthickness=0, height=27,
                                    background="#f0f0f0", takefocus=False)
        self.tab_canvas.pack(side="top", fill="x", expand=True)
        self.tab_picker = ttk.Menubutton(header, text="≡", width=3)
        self.tab_picker_menu = tk.Menu(self.tab_picker, tearoff=False)
        self.tab_picker.configure(menu=self.tab_picker_menu)
        self.tab_picker.pack(side="left")
        self.tab_inner = ttk.Frame(self.tab_canvas, style="TabStrip.TFrame")
        self.tab_canvas.create_window((0,0), window=self.tab_inner, anchor="nw")
        self.tab_inner.bind("<Configure>", lambda _: self.tab_canvas.configure(scrollregion=self.tab_canvas.bbox("all")))
        self.tab_canvas.bind("<MouseWheel>", lambda event: self.tab_canvas.xview_scroll(
            -1 if event.delta>0 else 1, "units"))
        ttk.Button(header,text="＋",width=3,command=self.new_tab).pack(side="left")
        ttk.Button(header,text="×",width=3,command=self.close_tab).pack(side="left")
        ttk.Label(header, text="PYTHON", style="TabMeta.TLabel").pack(side="right")

        self.find_query = tk.StringVar()
        self.find_display = tk.StringVar()
        self.find_bar = ttk.Frame(pane, padding=(7, 4))
        self.find_bar.grid(row=1, column=0, sticky="ew")
        ttk.Label(self.find_bar, text="検索").pack(side="left")
        self.find_entry = ttk.Entry(self.find_bar, textvariable=self.find_query)
        self.find_entry.pack(side="left", padx=6, fill="x", expand=True)
        ttk.Label(self.find_bar, textvariable=self.find_display).pack(side="left", padx=(0,5))
        for text, action in (("前へ", lambda: self.find_step(-1)),
                             ("次へ", lambda: self.find_step(1)), ("閉じる", self.close_find)):
            ttk.Button(self.find_bar, text=text, command=action, width=6).pack(side="left", padx=2)
        for key, action in (("<Return>", lambda: self.find_step(1)),
                            ("<Shift-Return>", lambda: self.find_step(-1)), ("<Escape>", self.close_find)):
            self.find_entry.bind(key, lambda _, cmd=action: cmd())
        self.find_bar.grid_remove()
        self.find_visible = False
        self.find_key = None
        self.find_hits = []
        self.find_index = None

        work = ttk.Frame(pane)
        work.grid(row=2, column=0, sticky="nsew")
        work.rowconfigure(0, weight=1)
        work.columnconfigure(1, weight=1)
        self.code_font = tkfont.Font(root=self.root, family="Consolas", size=self.code_font_size.get())
        self.gutter = tk.Canvas(work, width=52, highlightthickness=0, borderwidth=0, takefocus=False)
        self.gutter.grid(row=0, column=0, sticky="ns")
        scroll = ttk.Scrollbar(work)
        scroll.grid(row=0, column=2, sticky="ns")
        hscroll = ttk.Scrollbar(work, orient="horizontal")
        hscroll.grid(row=1, column=1, sticky="ew")
        self.code_frame = work
        self.vscroll = scroll
        self.hscroll = hscroll
        self.gutter_key = None
        self.editor_update_job = None
        self.cursor_row = None
        self.active_buffer = self.make_buffer()
        self.code = self.active_buffer["text"]
        self.connect_scrollbars()
        self.render_tabs()
        self.gutter.bind("<MouseWheel>", self.scroll_gutter)
        footer = ttk.Frame(pane, padding=(8, 2))
        footer.grid(row=3, column=0, sticky="ew")
        ttk.Label(footer, textvariable=self.cursor_status, style="Meta.TLabel").pack(side="right")
        ttk.Label(footer, textvariable=self.font_size_status, style="Meta.TLabel").pack(side="right", padx=(6,12))
        ttk.Label(footer, text="空白: 4   UTF-8", style="Meta.TLabel").pack(side="right", padx=12)
        self.find_query.trace_add("write", lambda *_: self.update_find())

    def bind_editor_keys(self):
        bindings = {
            "<Control-s>": self.save, "<Control-o>": self.open,
            "<Control-n>": self.new_tab, "<Control-w>": self.close_tab,
            "<Control-Tab>": lambda: self.cycle_tabs(1),
            "<Control-Shift-Tab>": lambda: self.cycle_tabs(-1),
            "<Control-f>": self.open_find, "<F3>": lambda: self.find_step(1),
            "<Shift-F3>": lambda: self.find_step(-1),
            "<Control-F1>": self.open_context_reference,
            "<Control-plus>": lambda: self.zoom_code(1),
            "<Control-equal>": lambda: self.zoom_code(1),
            "<Control-KP_Add>": lambda: self.zoom_code(1),
            "<Control-minus>": lambda: self.zoom_code(-1),
            "<Control-KP_Subtract>": lambda: self.zoom_code(-1),
            "<Control-0>": lambda: self.set_code_font_size(DEFAULT_CODE_FONT_SIZE),
        }
        for key, callback in bindings.items():
            self.root.bind(key, lambda _, action=callback: (action(), "break")[1])
        self.queue_editor_update()

    def make_buffer(self, source="", file=None, label=None, dirty=False):
        self.buffer_serial += 1
        widget = tk.Text(
            self.code_frame, wrap="none", undo=True, font=self.code_font,
            padx=10, pady=7, relief="flat", borderwidth=0, highlightthickness=0,
            tabs=(self.code_font.measure("0000"),),
        )
        if source:
            widget.insert("1.0", source)
        widget.edit_reset()
        widget.edit_modified(dirty)
        buf = {"id": self.buffer_serial, "text": widget, "file": file,
               "label": label or f"無題{self.buffer_serial}.py"}
        self.buffers.append(buf)
        return buf

    def connect_scrollbars(self):
        widget = self.code
        widget.grid(row=0, column=1, sticky="nsew")
        self.vscroll.configure(command=widget.yview)
        self.hscroll.configure(command=widget.xview)
        def yscroll(first, last):
            if self.code is widget:
                self.vscroll.set(first,last)
                self.queue_editor_update()
        def xscroll(first,last):
            if self.code is widget:self.hscroll.set(first,last)
        widget.configure(yscrollcommand=yscroll, xscrollcommand=xscroll)
        self.vscroll.set(*widget.yview())
        self.hscroll.set(*widget.xview())

    def render_tabs(self):
        for widget in self.tab_inner.winfo_children():
            widget.destroy()
        self.tab_picker_menu.delete(0,"end")
        listing = self.file_list
        children = listing.get_children()
        if children:
            listing.delete(*children)
        for buf in self.buffers:
            filename = buf["file"].name if buf["file"] else buf["label"]
            indicator = " ●" if buf["text"].edit_modified() else ""
            current = "▸ " if buf is self.active_buffer else ""
            label = filename if len(filename)<=22 else filename[:19]+"…"
            cmd = lambda target=buf: self.switch_tab(target)
            self.tab_picker_menu.add_command(label=current+filename+indicator,command=cmd)
            style = "ActiveTab.TButton" if buf is self.active_buffer else "EditorTab.TButton"
            ttk.Button(self.tab_inner, text=label+indicator, command=cmd, style=style).pack(side="left", padx=(0,1))
            iid = str(buf["id"])
            listing.insert("", "end", iid=iid, text=filename+indicator)
            if buf is self.active_buffer:
                listing.selection_set(iid)
                listing.see(iid)
        self.tab_canvas.configure(scrollregion=self.tab_canvas.bbox("all"))

    def select_file_item(self, event):
        iid = self.file_list.identify_row(event.y) if event.type == tk.EventType.ButtonRelease else self.file_list.focus()
        target = next((buf for buf in self.buffers if str(buf["id"]) == iid), None)
        if target is not None:
            self.switch_tab(target)

    def switch_tab(self, buf):
        if buf not in self.buffers or buf is self.active_buffer:
            return
        self.hide_completion()
        self.code.grid_remove()
        self.active_buffer = buf
        self.code = buf["text"]
        self.file = buf["file"]
        if not self.code.bind("<Control-l>"):
            self.bind_code_widget(self.code)
        self.connect_scrollbars()
        self.highlighted_source = None
        self.find_key = None
        self.diagnostic_source = None
        self.code.tag_remove("diagnostic","1.0","end")
        self.code.tag_remove("search_current","1.0","end")
        self.code.tag_remove("search_result","1.0","end")
        self.cursor_row = None
        self.gutter_key = None
        self.apply_editor_theme()
        self.caption()
        self.highlight_code()
        self.update_signature()
        self.update_find()
        self.code.focus_set()

    def new_tab(self, source="", file=None, label=None, dirty=False):
        if len(self.buffers) >= MAX_TABS:
            messagebox.showwarning("タブ", f"タブは{MAX_TABS}枚までです。", parent=self.root)
            return None
        if file is not None:
            found = next((item for item in self.buffers if item["file"] == file), None)
            if found:
                self.switch_tab(found)
                return found
        buf = self.make_buffer(source, file, label, dirty)
        self.switch_tab(buf)
        return buf

    def cycle_tabs(self, delta):
        index = self.buffers.index(self.active_buffer)
        self.switch_tab(self.buffers[(index+delta) % len(self.buffers)])

    def close_tab(self):
        if not self.confirm_replace():
            return
        old = self.active_buffer
        if len(self.buffers) == 1:
            self.new_tab()
        else:
            self.cycle_tabs(-1)
        self.buffers.remove(old)
        old["text"].destroy()
        self.render_tabs()
        self.update_recovery()

    def load_recovery(self):
        try:
            self.saved_draft_state = read_drafts(self.recovery_file)
            for index,item in enumerate(self.saved_draft_state):
                label = item["name"][:90] + "（復元）"
                if index == 0:
                    self.replace(item["source"],None)
                    self.active_buffer["label"] = label
                    self.code.edit_modified(True)
                    self.caption()
                else:
                    self.new_tab(item["source"], label=label, dirty=True)
        except (OSError, ValueError) as exc:
            self.recovery_error = str(exc)
        if self.recovery_error:
            self.add_problem("下書き", self.recovery_error, show=False)

    def draft_state(self):
        return [{"name": (buf["file"].name if buf["file"] else buf["label"]).removesuffix("（復元）"),
                 "source": buf["text"].get("1.0", "end-1c")}
                for buf in self.buffers if buf["text"].edit_modified()]

    def update_recovery(self, clear=False):
        if self.recovery_file is None:
            return
        payload = [] if clear else self.draft_state()
        if payload == self.saved_draft_state or self.recovery_error:
            return
        try:
            write_drafts(self.recovery_file, payload)
            self.saved_draft_state = payload
        except (OSError, ValueError) as exc:
            self.add_problem("下書き", "下書きを保存できません: " + str(exc), show=False)

    def recovery_tick(self):
        self.update_recovery()
        self.recovery_job = self.root.after(1400, self.recovery_tick)

    def zoom_code(self, delta):
        self.set_code_font_size(self.code_font_size.get() + delta)

    def set_code_font_size(self, size):
        size = max(MIN_CODE_FONT_SIZE, min(MAX_CODE_FONT_SIZE, size))
        if size != self.code_font_size.get():
            self.code_font_size.set(size)
            self.apply_code_font_size()

    def apply_code_font_size(self):
        size = self.code_font_size.get()
        self.hide_completion()
        self.code_font.configure(size=size)
        tab_width = self.code_font.measure("0000")
        for buf in self.buffers:
            buf["text"].configure(tabs=(tab_width,))
        self.font_size_status.set(f"{size} pt")
        self.gutter_key = None
        self.queue_editor_update()
        try:
            save_preference(self.font_size_path, str(size))
        except OSError as exc:
            self.add_problem("表示設定", "文字サイズを保存できません: " + str(exc), show=False)

    def change_theme(self):
        self.dark_mode.set(self.appearance.get() == "dark")
        self.apply_editor_theme()
        try:
            save_theme(self.theme_path, self.appearance.get())
        except OSError as exc:
            self.add_problem("表示設定", "テーマを保存できません: " + str(exc), show=False)

    def style_content_widgets(self, widget, p):
        if isinstance(widget, (tk.Tk, tk.Toplevel)):
            widget.configure(background=p["window"])
        elif isinstance(widget, tk.Menu):
            widget.configure(background=p["panel"], foreground=p["text"],
                             activebackground=p["selected"], activeforeground=p["text"],
                             disabledforeground=p["disabled"], selectcolor=p["accent"])
        elif isinstance(widget, (tk.Text, tk.Listbox)):
            widget.configure(background=p["canvas"], foreground=p["text"],
                             selectbackground=p["selected"], selectforeground=p["text"],
                             highlightbackground=p["border"])
            if isinstance(widget, tk.Text):
                widget.configure(insertbackground=p["text"])
        for child in widget.winfo_children():
            self.style_content_widgets(child, p)

    def apply_editor_theme(self):
        dark = self.dark_mode.get()
        p = THEMES["dark" if dark else "light"]
        self.appearance.set("dark" if dark else "light")
        st = self.theme_styles
        st.configure(".", background=p["panel"], foreground=p["text"], bordercolor=p["border"],
                     darkcolor=p["panel"], lightcolor=p["panel"], troughcolor=p["window"],
                     fieldbackground=p["canvas"], focuscolor=p["accent"], font=("Meiryo UI",10))
        st.configure("TButton", background=p["button"], padding=(8,4), relief="flat")
        st.map("TButton", background=[("disabled",p["panel"]),("active",p["hover"])],
               foreground=[("disabled",p["disabled"])])
        st.configure("TMenubutton", background=p["button"], arrowcolor=p["text"], padding=(6,3))
        st.map("TMenubutton", background=[("active",p["hover"])])
        st.configure("Primary.TButton", background=p["selected"], foreground=p["text"])
        st.map("Primary.TButton", background=[("disabled",p["panel"]),("active",p["hover"])])
        st.configure("TNotebook", borderwidth=0, background=p["window"], tabmargins=(0,3,0,0))
        st.configure("TNotebook.Tab", padding=(10,4), background=p["panel"], borderwidth=0)
        st.map("TNotebook.Tab", background=[("selected",p["active"]),("active",p["hover"])],
               foreground=[("selected",p["accent"]),("!selected",p["muted"])])
        st.configure("TPanedwindow", background=p["window"])
        st.configure("Sash", sashthickness=5, gripcount=0)
        for name in ("Vertical.TScrollbar", "Horizontal.TScrollbar"):
            st.configure(name, background=p["button"], arrowcolor=p["muted"], borderwidth=0)
            st.map(name, background=[("active",p["hover"])])
        for name in ("TEntry", "TCombobox"):
            st.configure(name, fieldbackground=p["canvas"], insertcolor=p["text"],
                         selectbackground=p["selected"], selectforeground=p["text"],
                         arrowcolor=p["muted"], padding=3)
            st.map(name, fieldbackground=[("readonly",p["canvas"]),("disabled",p["panel"])],
                   foreground=[("disabled",p["disabled"]),("readonly",p["text"])])
        st.configure("Treeview", background=p["canvas"], fieldbackground=p["canvas"],
                     foreground=p["text"], borderwidth=0, rowheight=25)
        st.map("Treeview", background=[("selected",p["selected"])],foreground=[("selected",p["text"])])
        st.configure("Treeview.Heading", background=p["panel"], foreground=p["muted"], padding=(5,3))
        st.map("Treeview.Heading", background=[("active",p["hover"])])
        st.configure("TabStrip.TFrame", background=p["window"])
        st.configure("Meta.TLabel", foreground=p["muted"])
        st.configure("TabMeta.TLabel", background=p["window"], foreground=p["muted"], padding=(8,0))
        st.configure("Section.TLabel", foreground=p["text"], font=("Meiryo UI",10,"bold"))
        st.configure("EditorTab.TButton", background=p["window"], foreground=p["muted"], padding=(10,4))
        st.configure("ActiveTab.TButton", background=p["active"], foreground=p["accent"], padding=(10,4))
        st.map("ActiveTab.TButton", background=[("active",p["hover"])], foreground=[("!disabled",p["accent"])])
        for key, color in (("background",p["canvas"]),("foreground",p["text"]),
                           ("selectBackground",p["selected"]),("selectForeground",p["text"])):
            self.root.option_add("*TCombobox*Listbox." + key, color)
        self.style_content_widgets(self.root,p)
        # Reused drop-down lists are already built after their first opening.
        def update_popdowns(widget):
            if isinstance(widget, ttk.Combobox):
                pop = widget.tk.call("ttk::combobox::PopdownWindow", widget)
                widget.tk.call(str(pop)+".f.l", "configure", "-background",p["canvas"], "-foreground",p["text"],
                               "-selectbackground",p["selected"], "-selectforeground",p["text"])
            for child in widget.winfo_children():
                update_popdowns(child)
        update_popdowns(self.root)
        syntax = {"keyword":"#dbadff","string":"#f0ad93","comment":"#9fca9f","number":"#92dcc7",
                  "definition":"#a9c7ff","builtin":"#f2c58b","pyworld":"#96c4ff"} if dark else CODE_COLORS
        for buf in self.buffers:
            widget = buf["text"]
            for key, color in syntax.items():
                widget.tag_configure("syntax_" + key, foreground=color)
            for tag, key in (("current_row","active"),("diagnostic","error"),
                             ("search_result","search"),("search_current","match")):
                widget.tag_configure(tag, background=p[key])
            widget.tag_configure("execution_line", background="#31533d" if dark else "#d5efcf")
            widget.tag_raise("execution_line","current_row")
            widget.tag_raise("diagnostic")
            widget.tag_raise("sel")
        if hasattr(self,"llm_panel"):
            diff = self.llm_panel.diff
            diff.tag_configure("added", background="#21392f" if dark else "#e8f4eb",
                               foreground="#b0e8c4" if dark else "#1b5430")
            diff.tag_configure("removed", background="#4a2a31" if dark else "#fce9e7",
                               foreground="#ffc4c7" if dark else "#8a3229")
        self.tab_canvas.configure(background=p["window"])
        self.gutter_palette = (p["gutter"], p["muted"], p["accent"])
        self.gutter.configure(background=p["gutter"])
        self.gutter_key = None
        self.queue_editor_update()

    def scroll_gutter(self, event):
        amount = -(event.delta // 120) if abs(event.delta) >= 120 else (-1 if event.delta > 0 else 1)
        self.code.yview_scroll(amount * 3, "units")
        return "break"

    def queue_editor_update(self):
        if self.editor_update_job is None:
            self.editor_update_job = self.root.after_idle(self.refresh_editor_position)

    def refresh_editor_position(self):
        self.editor_update_job = None
        index = self.code.index("insert")
        row = int(index.split(".")[0])
        col = len(self.code.get("insert linestart", index)) + 1
        status = f"行 {row}  列 {col}"
        if status != self.cursor_status.get():
            self.cursor_status.set(status)
        if row != self.cursor_row:
            self.code.tag_remove("current_row", "1.0", "end")
            self.code.tag_add("current_row", f"{row}.0", f"{row}.0 lineend + 1c")
            self.cursor_row = row
        top = self.code.index("@0,0 linestart")
        lines = int(self.code.index("end-1c").split(".")[0])
        box = self.code.dlineinfo(top)
        stamp = (top, box, self.code.winfo_height(), row, lines)
        if stamp == self.gutter_key:
            return
        self.gutter_key = stamp
        self.gutter.delete("all")
        width = max(44, self.code_font.measure(str(lines)) + 22)
        self.gutter.configure(width=width)
        y_limit = self.code.winfo_height()
        line = int(top.split(".")[0])
        while line <= lines:
            layout = self.code.dlineinfo(f"{line}.0")
            if layout is None or layout[1] >= y_limit:
                break
            self.gutter.create_text(width-10, layout[1]+layout[3]/2, anchor="e",
                                    text=str(line), fill=self.gutter_palette[2 if line == row else 1],
                                    font=self.code_font)
            line += 1

    def open_find(self):
        self.find_visible = True
        self.hide_completion()
        self.find_bar.grid()
        sel = self.code.tag_ranges("sel")
        if sel:
            selected = self.code.get(*sel[:2])
            if "\n" not in selected:
                self.find_query.set(selected)
        self.update_find()
        self.find_entry.focus_set()
        self.find_entry.selection_range(0, "end")
        return "break"

    def close_find(self):
        self.find_visible = False
        self.find_bar.grid_remove()
        self.find_key = None
        self.find_index = None
        self.find_hits = []
        self.code.tag_remove("search_result", "1.0", "end")
        self.code.tag_remove("search_current", "1.0", "end")
        self.code.focus_set()
        return "break"

    def update_find(self):
        if not self.find_visible:
            return
        query = self.find_query.get()
        source = self.source()
        key = (query, source)
        if key == self.find_key:
            return
        self.find_key = key
        self.find_hits = []
        self.find_index = None
        for name in ("search_result", "search_current"):
            self.code.tag_remove(name, "1.0", "end")
        if not query:
            self.find_display.set("")
            return
        lines = source.split("\n")
        offsets = [0]
        for line in lines:
            offsets.append(offsets[-1]+len(line)+1)
        def index(offset):
            line = bisect_right(offsets, offset)
            return self.text_index(line, offset-offsets[line-1], lines)
        overflow = False
        for match in re.finditer(re.escape(query), source, flags=re.IGNORECASE):
            if len(self.find_hits) == 1500:
                overflow = True
                break
            self.find_hits.append((index(match.start()), index(match.end())))
        if self.find_hits:
            self.code.tag_add("search_result", *(i for hit in self.find_hits for i in hit))
        self.find_suffix = "+" if overflow else ""
        self.find_display.set(f"{len(self.find_hits)}{self.find_suffix} 件" if self.find_hits else "一致なし")

    def find_step(self, delta):
        if not self.find_visible:
            return self.open_find()
        self.update_find()
        if not self.find_hits:
            return "break"
        if self.find_index is None:
            index = self.code.index("insert")
            order = range(len(self.find_hits)) if delta>0 else reversed(range(len(self.find_hits)))
            op = ">=" if delta>0 else "<"
            self.find_index = next((i for i in order if self.code.compare(self.find_hits[i][0],op,index)),
                                   0 if delta>0 else len(self.find_hits)-1)
        else:
            self.find_index = (self.find_index + delta) % len(self.find_hits)
        start, end = self.find_hits[self.find_index]
        self.code.tag_remove("search_current", "1.0", "end")
        self.code.tag_add("search_current", start, end)
        self.code.mark_set("insert", start)
        self.code.see(start)
        self.find_display.set(f"{self.find_index+1} / {len(self.find_hits)}{self.find_suffix}")
        self.queue_editor_update()
        return "break"

    def editor_newline(self, event=None):
        if self.completion:
            return self.accept_completion(event)
        selection = self.code.tag_ranges("sel")
        start = str(selection[0]) if selection else "insert"
        before = self.code.get(f"{start} linestart", start)
        indent = re.match(r"[ \t]*", before).group(0)
        if before.strip():
            last = None
            try:
                for token in tokenize.generate_tokens(io.StringIO(before.lstrip()).readline):
                    if token.type not in (tokenize.ENDMARKER, tokenize.NEWLINE, tokenize.NL, tokenize.COMMENT):
                        last = token
            except (SyntaxError, tokenize.TokenError):
                pass
            if last and last.type == tokenize.OP and last.string == ":":
                indent += " " * 4
        if selection:
            self.code.replace(*selection[:2], "\n" + indent)
            self.code.mark_set("insert", f"{start}+{1+len(indent)}c")
        else:
            self.code.insert("insert", "\n" + indent)
        self.code.see("insert")
        return "break"

    def editor_indent(self, event=None):
        if self.completion:
            return self.accept_completion(event)
        if self.code.tag_ranges("sel"):
            return self.indent_selected()
        col = len(self.code.get("insert linestart","insert").expandtabs(4))
        self.code.insert("insert", " " * (4-col%4))
        return "break"

    def editor_outdent(self, _event=None):
        return self.indent_selected(outdent=True)

    def indent_selected(self, outdent=False):
        selection = self.code.tag_ranges("sel")
        first, last = map(str, selection[:2]) if selection else [self.code.index("insert")]*2
        a, b = int(first.split(".")[0]), int(last.split(".")[0])
        if selection and b>a and last.endswith(".0"):
            b-=1
        self.code.edit_separator()
        for line in range(b,a-1,-1):
            point=f"{line}.0"
            if outdent:
                content=self.code.get(point,f"{point} lineend")
                amount=1 if content.startswith("\t") else min(4,len(content)-len(content.lstrip(" ")))
                if amount:
                    self.code.delete(point,f"{point}+{amount}c")
            else:
                self.code.insert(point," "*4)
        self.code.edit_separator()
        if selection:
            self.code.tag_remove("sel","1.0","end")
            self.code.tag_add("sel",f"{a}.0",f"{b}.0 lineend")
        return "break"

    def setup_code_assist(self):
        self.highlighted_source = None
        for style, color in CODE_COLORS.items():
            self.code.tag_configure("syntax_" + style, foreground=color)
        self.code.tag_configure("diagnostic", background="#ffe1df")
        self.code.tag_configure("current_row", background="#eef4fa")
        self.code.tag_configure("search_result", background="#fff1ac")
        self.code.tag_configure("search_current", background="#f8c575")
        self.code.tag_lower("current_row")
        self.code.tag_raise("diagnostic")
        self.code.tag_raise("sel")
        self.signature = tk.StringVar()
        ttk.Label(self.editor_panel, textvariable=self.signature, padding=(9, 2)).grid(
            row=4, column=0, sticky="ew"
        )

        self.suggestions = tk.Listbox(
            self.code_frame, font=("Consolas", 11), takefocus=False,
            exportselection=False, activestyle="none",
            background="#f6f8fb", foreground="#172333",
            selectbackground="#225999", selectforeground="#ffffff",
            relief="solid", borderwidth=1, highlightthickness=0,
        )
        self.completion = None
        self.suggestions.bind("<Button-1>", self.choose_completion)
        self.highlight_job = self.root.after(150, self.poll_highlighting)
        self.utf16_indices = self.root.tk.call("string", "length", "\U0001f600") == 2

    def bind_code_widget(self, widget):
        widget.bind("<<Modified>>", lambda _: self.caption() if self.code is widget else None)
        widget.bind("<Configure>", lambda _: self.queue_editor_update(), add="+")
        widget.bind("<ButtonRelease-1>", lambda _: self.queue_editor_update(), add="+")
        widget.bind("<Control-l>", self.goto_line_dialog)
        widget.bind("<KeyRelease>", lambda _: self.queue_editor_update(), add="+")
        self.code.bind("<KeyRelease>", self.completion_keyup, add="+")
        self.code.bind("<Control-space>", self.force_completion)
        self.code.bind("<Up>", lambda event: self.move_completion(-1))
        self.code.bind("<Down>", lambda event: self.move_completion(1))
        self.code.bind("<Return>", self.editor_newline)
        self.code.bind("<Tab>", self.editor_indent)
        self.code.bind("<Shift-Tab>", self.editor_outdent)
        self.code.bind("<Escape>", self.dismiss_completion)
        for event in ("<FocusOut>", "<Button-1>", "<MouseWheel>"):
            self.code.bind(event, lambda event: self.hide_completion(), add="+")
        widget.tag_configure("current_row")
        widget.tag_configure("execution_line")
        widget.tag_configure("diagnostic")
        widget.tag_configure("search_result")
        widget.tag_configure("search_current")
        for style in CODE_COLORS:
            widget.tag_configure("syntax_" + style)
        widget.tag_lower("current_row")
        widget.tag_raise("diagnostic")
        widget.tag_raise("sel")

    def text_index(self, line, col, lines):
        if self.utf16_indices:
            col = len(lines[line - 1][:col].encode("utf-16-le")) // 2
        return f"{line}.{col}"

    def highlight_code(self):
        text = self.source()
        if text == self.highlighted_source:
            return
        self.highlighted_source = text
        for style in CODE_COLORS:
            self.code.tag_remove("syntax_" + style, "1.0", "end")
        lines = text.split("\n")
        by_style = {style: [] for style in CODE_COLORS}
        for style, start, end in syntax_spans(text):
            by_style[style].extend((
                self.text_index(*start, lines), self.text_index(*end, lines),
            ))
        for style, ranges in by_style.items():
            if ranges:
                self.code.tag_add("syntax_" + style, *ranges)

    def poll_highlighting(self):
        self.highlight_code()
        self.show_trace()
        if self.diagnostic_source is not None and self.highlighted_source != self.diagnostic_source:
            self.code.tag_remove("diagnostic", "1.0", "end")
            self.diagnostic_source = None
        self.update_signature()
        self.update_find()
        self.queue_editor_update()
        self.highlight_job = self.root.after(150, self.poll_highlighting)

    def hide_completion(self):
        self.completion = None
        self.suggestions.place_forget()

    def show_completion(self, explicit=False):
        if self.code.tag_ranges("sel"):
            self.hide_completion()
            return
        whole_prefix = self.code.get("1.0", "insert")[-8000:]
        if "script_api" in whole_prefix:
            self.highlight_code()
            last_call = whole_prefix.rfind("script_api")
            call_index = f"insert - {len(whole_prefix)-last_call} chars"
            literal = any(tag in self.code.tag_names(call_index) for tag in ("syntax_string", "syntax_comment"))
            api = None if literal else api_completion(whole_prefix, self.code.get("insert", "insert lineend"))
            if api is not None:
                left, right, candidates = api
                if candidates:
                    self.display_completion(f"insert - {left} chars", f"insert + {right} chars", candidates)
                else:
                    self.hide_completion()
                return
        row = int(self.code.index("insert").split(".")[0])
        before = self.code.get("insert linestart", "insert")
        after = self.code.get("insert", "insert lineend")
        match = WORD_END.search(before)
        prefix = match.group(0) if match else ""
        left = before[:-len(prefix)] if prefix else before
        if (not explicit and len(prefix) < 2) or left.endswith("."):
            self.hide_completion()
            return
        self.highlight_code()
        for style in ("comment", "string"):
            tag = "syntax_" + style
            at_cursor = tag in self.code.tag_names("insert")
            before_cursor = tag in self.code.tag_names("insert - 1c")
            if at_cursor or (before_cursor and (style == "comment" or before[-1:] not in {"'", '"'})):
                self.hide_completion()
                return
        candidates = [name for name in COMPLETION_NAMES if name.startswith(prefix) and name != prefix]
        line = {row - 1: before + after}
        start = self.text_index(row, len(left), line)
        end = self.text_index(row, len(before) + len(WORD_TAIL.match(after).group()), line)
        self.display_completion(start, end, candidates)

    def display_completion(self, start, end, candidates):
        box = self.code.bbox("insert")
        if not candidates or not box:
            self.hide_completion()
            return
        candidates = candidates[:8]
        self.completion = (self.code.index(start), self.code.index(end), candidates)
        self.suggestions.delete(0, "end")
        self.suggestions.insert("end", *candidates)
        self.suggestions.configure(height=len(candidates))
        self.suggestions.selection_set(0)
        self.suggestions.update_idletasks()
        x, y, _, line_height = box
        width = min(275, self.code.winfo_width())
        height = self.suggestions.winfo_reqheight()
        below = y + line_height
        self.suggestions.place(
            in_=self.code,
            x=max(0, min(x, self.code.winfo_width() - width)),
            y=below if below + height <= self.code.winfo_height() else max(0, y - height),
            width=width,
        )
        self.suggestions.lift()

    def completion_keyup(self, event):
        if len(event.char) == 1 and (event.char.isascii() and
                                    (event.char.isalnum() or event.char == "_")):
            self.show_completion()
        elif event.keysym == "BackSpace":
            self.show_completion()
        elif event.char in ('"', "'", "{"):
            self.show_completion()
        elif event.keysym not in {"Up", "Down", "Return", "Tab", "Escape", "space"}:
            self.hide_completion()
        elif event.keysym == "space" and not (event.state & 0x4):
            self.hide_completion()

    def force_completion(self, _event):
        self.show_completion(explicit=True)
        return "break"

    def move_completion(self, delta):
        if not self.completion:
            return None
        index = min(max(self.suggestions.curselection()[0] + delta, 0), self.suggestions.size() - 1)
        self.suggestions.selection_clear(0, "end")
        self.suggestions.selection_set(index)
        return "break"

    def accept_completion(self, _event=None, index=None):
        if not self.completion:
            return None
        start, end, candidates = self.completion
        if index is None:
            index = self.suggestions.curselection()[0]
        self.code.edit_separator()
        self.code.replace(start, end, candidates[index])
        self.code.mark_set("insert", f"{start}+{len(candidates[index])}c")
        self.code.edit_separator()
        self.hide_completion()
        self.highlight_code()
        self.code.focus_set()
        return "break"

    def choose_completion(self, event):
        return self.accept_completion(index=self.suggestions.nearest(event.y))

    def dismiss_completion(self, _event):
        if self.completion:
            self.hide_completion()
            return "break"
        return None

    def update_signature(self):
        before = self.code.get("insert linestart", "insert")
        # Look through the current line for the innermost unfinished known call.
        stack = []
        previous = None
        try:
            for token in tokenize.generate_tokens(io.StringIO(before).readline):
                if token.type == tokenize.OP and token.string in "([{":
                    stack.append((token.string, previous.string if previous and
                                  previous.type == tokenize.NAME and token.string == "(" else None))
                elif token.type == tokenize.OP and token.string in ")]}" and stack:
                    stack.pop()
                if token.type != tokenize.NL:
                    previous = token
        except (tokenize.TokenError, SyntaxError):
            pass
        name = next((name for _, name in reversed(stack) if name in REFERENCES), None)
        hint = "  |  ".join(REFERENCES[name][:2]) if name else ""
        if hint != self.signature.get():
            self.signature.set(hint)

    def create_reference_tab(self, pane):
        row = ttk.Frame(pane)
        row.pack(fill="x")
        ttk.Label(row, text="検索").pack(side="left")
        self.ref_query = tk.StringVar()
        search = ttk.Entry(row, textvariable=self.ref_query)
        search.pack(side="left", fill="x", expand=True, padx=6)
        ttk.Button(row, text="コードに挿入", command=self.insert_reference).pack(side="right")
        ttk.Button(row, text="詳しい説明", command=self.open_selected_reference).pack(side="right", padx=4)
        self.ref_detail = tk.StringVar()
        ttk.Label(pane, textvariable=self.ref_detail, padding=(0, 3), wraplength=730).pack(side="bottom", fill="x")
        results = ttk.Frame(pane)
        results.pack(fill="both", expand=True)
        scroll = ttk.Scrollbar(results)
        scroll.pack(side="right", fill="y")
        self.ref_list = tk.Listbox(results, height=5, exportselection=False, yscrollcommand=scroll.set)
        self.ref_list.pack(fill="both", expand=True)
        scroll.configure(command=self.ref_list.yview)
        self.ref_query.trace_add("write", lambda *_: self.filter_reference())
        self.ref_list.bind("<<ListboxSelect>>", lambda _: self.describe_reference())
        self.ref_list.bind("<Double-Button-1>", self.insert_reference)
        self.ref_list.bind("<Return>", self.insert_reference)
        self.filter_reference()

    def filter_reference(self):
        self.ref_matches = matching_entries(self.ref_query.get())
        self.ref_list.delete(0, "end")
        self.ref_list.insert("end", *self.ref_matches)
        if self.ref_matches:
            self.ref_list.selection_set(0)
        self.describe_reference()

    def describe_reference(self):
        indices = self.ref_list.curselection()
        if not indices:
            self.ref_detail.set("一致する命令がありません。")
            return
        name = self.ref_matches[indices[0]]
        self.ref_detail.set("  |  ".join(REFERENCES[name][:2]))

    def insert_reference(self, _event=None):
        indices = self.ref_list.curselection()
        if not indices:
            return "break"
        name = self.ref_matches[indices[0]]
        snippet = REFERENCES[name][2]
        point = self.code.index("insert")
        self.hide_completion()
        self.code.edit_separator()
        self.code.insert(point, snippet)
        self.code.mark_set("insert", f"{point}+{snippet.index('(')+1}c" if "(" in snippet else "insert")
        self.code.edit_separator()
        self.code.focus_set()
        self.highlight_code()
        self.update_signature()
        return "break"

    def reference_anchor(self, name):
        if name not in REFERENCES:
            return None
        if name.startswith("/"):
            return "bedrock-commands"
        if name.startswith("イベント "):
            return "ev-" + name.split(" ",1)[1]
        if "." in name:
            return "api-" + name
        if name == "pyworld":
            return None
        return "fn-" + name

    def open_reference_anchor(self, name):
        anchor = self.reference_anchor(name)
        if not anchor:
            return self.open_api_reference()
        uri = (ROOT / "API_REFERENCE.html").as_uri() + "#" + anchor
        if not webbrowser.open(uri):
            self.open_api_reference()

    def open_selected_reference(self):
        selection = self.ref_list.curselection()
        if selection:
            self.open_reference_anchor(self.ref_matches[selection[0]])

    def open_context_reference(self):
        before = self.code.get("insert linestart", "insert")
        after = self.code.get("insert", "insert lineend")
        line, point = before+after, len(before)
        for m in re.finditer(r"\b[A-Za-z_][\w.]*",line):
            if m.start() <= point <= m.end() and m[0] in REFERENCES:
                self.open_reference_anchor(m[0])
                return
        api = list(re.finditer(r"""script_api\s*\(\s*['"]([\w.]+)['"]""", line))
        for m in reversed(api):
            if m.start() <= point and m[1] in REFERENCES:
                self.open_reference_anchor(m[1])
                return
        self.open_api_reference()

    def open_api_reference(self):
        try:
            os.startfile(ROOT / "API_REFERENCE.html")
        except (AttributeError, OSError) as error:
            messagebox.showerror("APIリファレンス", str(error), parent=self.root)

    def open_guide(self):
        try:
            os.startfile(ROOT / "USER_GUIDE.html")
        except (AttributeError, OSError) as error:
            messagebox.showerror("使い方", str(error), parent=self.root)

    def open_reference(self, name, label):
        try:
            content = (ROOT / name).read_text(encoding="utf-8")
        except (OSError, UnicodeError) as error:
            messagebox.showerror("ドキュメント", str(error), parent=self.root)
            return
        if self.document_view is None or not self.document_view.winfo_exists():
            self.document_view = tk.Toplevel(self.root)
            self.document_view.geometry("830x620")
            self.document_view.minsize(480, 320)
            self.document_view.bind("<Escape>", lambda _: self.document_view.destroy())
            frame = ttk.Frame(self.document_view)
            frame.pack(fill="both", expand=True)
            scrollbar = ttk.Scrollbar(frame)
            scrollbar.pack(side="right", fill="y")
            self.document_text = tk.Text(frame, wrap="word", font=("Meiryo UI", 11),
                                         yscrollcommand=scrollbar.set, padx=14, pady=12)
            self.document_text.pack(fill="both", expand=True)
            scrollbar.configure(command=self.document_text.yview)
        self.style_content_widgets(self.document_view, THEMES["dark" if self.dark_mode.get() else "light"])
        self.document_view.title(label + " | PyWorld Bridge")
        text = self.document_text
        text.configure(state="normal")
        text.delete("1.0", "end")
        text.insert("1.0", content)
        text.configure(state="disabled")
        text.yview_moveto(0)
        self.document_view.deiconify()
        self.document_view.lift()

    def open_documents_folder(self):
        try:
            os.startfile("shell:Personal")
        except (AttributeError, OSError) as error:
            messagebox.showerror("ドキュメント", str(error), parent=self.root)

    def create_problems_tab(self, pane):
        bar = ttk.Frame(pane)
        bar.pack(fill="x")
        ttk.Button(bar, text="Python構文チェック", command=self.syntax).pack(side="left")
        ttk.Button(bar, text="マイクラ用チェック", command=self.validate_game_button).pack(side="left", padx=4)
        ttk.Button(bar, text="行を開く", command=self.jump_problem).pack(side="left")
        self.problem_status = tk.StringVar(value="チェック結果をここに表示します。")
        ttk.Label(pane, textvariable=self.problem_status, wraplength=760).pack(side="bottom", fill="x", pady=(3,0))
        area = ttk.Frame(pane)
        area.pack(fill="both", expand=True)
        self.problem_view = ttk.Treeview(area, show="headings", height=5, selectmode="browse",
                                       columns=("kind", "file", "line", "message"))
        for key, label, width in (("kind","種類",115),("file","ファイル",145),("line","行",45),("message","内容",520)):
            self.problem_view.heading(key,text=label)
            self.problem_view.column(key,width=width,stretch=key=="message",anchor="w")
        scrollbar=ttk.Scrollbar(area,command=self.problem_view.yview)
        scrollbar.pack(side="right",fill="y")
        self.problem_view.configure(yscrollcommand=scrollbar.set)
        self.problem_view.pack(fill="both",expand=True)
        self.problem_view.bind("<Double-Button-1>", self.jump_problem)
        self.problem_view.bind("<Return>", self.jump_problem)
        self.problem_view.bind("<<TreeviewSelect>>", lambda _: self.describe_problem())

    def describe_problem(self):
        pick = self.problem_view.selection()
        if pick:
            self.problem_status.set(self.problem_rows[int(pick[0])]["message"])

    def redraw_problems(self):
        children = self.problem_view.get_children()
        if children:
            self.problem_view.delete(*children)
        for index,row in enumerate(self.problem_rows):
            self.problem_view.insert("", "end", iid=str(index), values=(
                row["kind"],row["file"],row["line"] or "",row["message"]))

    def add_problem(self, kind, message, line=None, offset=None, buffer=None, source=None, show=True):
        if buffer is not None and source is None and buffer in self.buffers:
            source = buffer["text"].get("1.0","end-1c")
        filename = (buffer["file"].name if buffer["file"] else buffer["label"]) if buffer else ""
        item = {"kind":kind,"message":str(message),"line":line,"offset":offset,
                "buffer":buffer,"source":source,"file":filename}
        if not self.problem_rows or item != self.problem_rows[-1]:
            self.problem_rows.append(item)
            self.problem_rows = self.problem_rows[-80:]
            self.redraw_problems()
        if show:
            self.tabs.select(self.problems_tab)
            iid = str(len(self.problem_rows)-1)
            self.problem_view.selection_set(iid)
            self.problem_view.see(iid)
            self.describe_problem()
        elif kind == "下書き":
            self.problem_status.set(str(message))

    def jump_problem(self, _event=None):
        pick = self.problem_view.selection()
        if not pick:
            return "break"
        row = self.problem_rows[int(pick[0])]
        buf = row["buffer"]
        if row["line"] is None:
            return "break"
        if buf not in self.buffers:
            self.problem_status.set("この問題が出たタブは閉じられています。")
            return "break"
        if buf["text"].get("1.0","end-1c") != row["source"]:
            self.problem_status.set("チェック後にコードが変わっています。もう一度チェックしてください。")
            return "break"
        self.switch_tab(buf)
        self.goto_line(row["line"],row["offset"])
        return "break"

    def report_code_problem(self, kind, error):
        match = re.match(r"(\d+)行:",str(error))
        line = getattr(error,"lineno",None) or (int(match.group(1)) if match else None)
        offset = getattr(error,"offset",None)
        message = self.show_code_error(error)
        self.add_problem(kind,message,line,offset,self.active_buffer)

    def check_game_code(self):
        try:
            compile(self.source(), "<editor>", "exec")
        except SyntaxError as exc:
            self.report_code_problem("Python構文",exc)
            return None
        try:
            tree = compile_script(self.source())
            return tree
        except (ValueError, SyntaxError, TypeError, RecursionError) as exc:
            self.report_code_problem("マイクラ実行用",exc)
            return None

    def validate_game_button(self):
        if self.check_game_code() is not None:
            self.clear_checked_problems("Python構文","マイクラ実行用")
            self.tabs.select(self.problems_tab)
            self.problem_status.set("マイクラ用のチェックに合格。ゲームでは実行していません。")

    def clear_checked_problems(self, *kinds):
        self.problem_rows = [row for row in self.problem_rows
                             if row["buffer"] is not self.active_buffer or row["kind"] not in kinds]
        self.redraw_problems()

    def goto_line(self, line, offset=None):
        lines = self.source().split("\n")
        line = min(max(1, line), len(lines))
        col = min(max(0, (offset or 1) - 1), len(lines[line - 1]))
        point = self.text_index(line, col, lines)
        self.code.tag_remove("diagnostic", "1.0", "end")
        self.code.tag_add("diagnostic", f"{line}.0", f"{line}.0 lineend + 1c")
        self.code.mark_set("insert", point)
        self.code.see(point)
        self.code.focus_set()
        self.diagnostic_source = self.source()

    def goto_line_dialog(self, _event):
        line = simpledialog.askinteger("行に移動", "行番号:", minvalue=1, parent=self.root)
        if line is not None:
            self.goto_line(line)
        return "break"

    def show_code_error(self, error):
        line = getattr(error, "lineno", None)
        if line is None:
            match = re.match(r"(\d+)行:", str(error))
            line = int(match.group(1)) if match else None
        if line is not None:
            self.goto_line(line, getattr(error, "offset", None))
        return f"{line}行: {error.msg}" if isinstance(error, SyntaxError) and line else str(error)

    def caption(self):
        self.active_buffer["file"] = self.file
        filename = self.file.name if self.file else self.active_buffer["label"]
        self.render_tabs()
        self.active_file.set(filename + ("  ●" if self.code.edit_modified() else ""))
        self.queue_editor_update()
        self.root.title("PyWorld Bridge - "+(self.file.name if self.file else "無題")+(" *" if self.code.edit_modified() else ""))
    def confirm_replace(self):
        if not self.code.edit_modified():
            return True
        answer=messagebox.askyesnocancel("編集中のコード","変更を保存しますか？",parent=self.root)
        return False if answer is None else self.save() if answer else True
    def replace(self,text,file):
        if self.confirm_replace():
            self.code.delete("1.0","end");self.code.insert("1.0",text);self.file=file
            self.code.edit_reset();self.code.edit_modified(False);self.caption()
            self.hide_completion()
            self.highlight_code()
    def source(self):
        return self.code.get("1.0","end-1c")
    def open(self):
        file=filedialog.askopenfilename(filetypes=[("Python","*.py")],parent=self.root)
        if file:
            try:
                path = Path(file).resolve()
                self.new_tab(path.read_text(encoding="utf-8-sig"), path)
            except (OSError,UnicodeError) as exc: messagebox.showerror("開けません",str(exc),parent=self.root)
    def save(self):
        name=self.file or filedialog.asksaveasfilename(defaultextension=".py",filetypes=[("Python","*.py")],parent=self.root)
        if not name:return False
        try:
            p=Path(name).resolve()
            if any(buf is not self.active_buffer and buf["file"] == p for buf in self.buffers):
                messagebox.showwarning("保存", "そのファイルは別のタブで開いています。", parent=self.root)
                return False
            p.write_text(self.source(),encoding="utf-8",newline="\n")
            self.file=p;self.code.edit_modified(False);self.caption();self.update_recovery();return True
        except OSError as exc: messagebox.showerror("保存できません",str(exc),parent=self.root);return False
    def sample(self,_):
        files={"if・while入門":"if_while_trace.py","小さな建築入門":"starter_build.py","Python基礎":"python_basics.py","コマンド練習":"command_countdown.py","夜のバトル":"night_trial.py","ブロック観察":"block_observer.py","チェックポイント走":"checkpoint_race.py","庭の東屋":"garden_pavilion.py","宝物庫の仕掛け":"treasure_room.py","円塔の建築":"round_tower.py"}
        filename = files[self.samples.get()]
        found = next((buf for buf in self.buffers if buf.get("sample") == filename), None)
        if found:
            self.switch_tab(found)
            return
        buf = self.new_tab((ROOT/"examples"/filename).read_text(encoding="utf-8"), label=filename)
        if buf:
            buf["sample"] = filename
    def log(self,view,text):
        view.configure(state="normal")
        view.insert("end",text)
        view.delete("1.0","end - 16000 chars") if int(view.count("1.0","end","chars")[0])>17000 else None
        view.see("end");view.configure(state="disabled")
    def syntax(self):
        try:
            compile(self.source(),"<editor>","exec")
        except SyntaxError as exc:
            self.report_code_problem("Python構文",exc)
            return
        self.clear_checked_problems("Python構文")
        self.tabs.select(self.problems_tab)
        self.problem_status.set("Pythonの構文チェックに合格。動作は実行していません。")

    def bridge_write(self,action,**extra):
        try:
            self.bridge.stdin.write(json.dumps(dict(action=action,**extra),ensure_ascii=True)+"\n")
            self.bridge.stdin.flush()
            return True
        except (AttributeError,ValueError,OSError):
            if self.connection_qa:
                self.qa_finish("QA 中断：接続が終了","idle")
            else:
                self.refresh("idle")
            return False
    def pair(self):
        if self.connection_qa:
            return
        if self.state in ("ready","running","armed","handshake","waiting"):
            self.refresh("disconnecting");self.bridge_write("disconnect");return
        if self.bridge is None or self.bridge.poll() is not None:
            if not (ROOT/"bridge/node_modules/ws/package.json").is_file():
                self.log(self.game_log,"初回に Setup.cmd で接続用のwsを入れてください。\n");return
            try:
                self.bridge=subprocess.Popen(["node",str(ROOT/"bridge/local.mjs")],cwd=ROOT,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,encoding="utf-8",errors="replace",creationflags=FLAGS)
            except FileNotFoundError: self.log(self.game_log,"Node.js が見つかりません。Node.js 24 を入れ、エディタを開き直してください。\n");return
            except OSError as exc: self.log(self.game_log,str(exc)+"\n");return
            threading.Thread(target=self.bridge_read,args=(self.bridge,),daemon=True).start()
        self.refresh("connecting")
        self.bridge_write("copy")
    def bridge_read(self,p):
        with p.stdout:
            for line in p.stdout:
                try:
                    msg=json.loads(line)
                    if not isinstance(msg,dict): continue
                except ValueError: msg=dict(event="error",message="接続プログラムを起動できませんでした。")
                self.queue.put(("game",p,msg))
        p.wait()
        p.stdin.close()
        self.queue.put(("game",p,{"event":"idle"}))
    def toggle_trace(self):
        self.trace_line = 0
        self.show_trace()
        if self.bridge and not (self.connection_qa and self.connection_qa["legacy"]):
            self.bridge_write("trace_mode", enabled=self.trace_enabled.get())

    def show_trace(self):
        buf = self.sent_buffer
        source = self.sent_source
        widget = None
        line = self.trace_line
        if (self.state == "running" and self.trace_enabled.get() and type(line) is int and line > 0
                and buf in self.buffers and source is not None and line <= source.count("\n") + 1):
            target = buf["text"]
            if target.get("1.0", "end-1c") == source:
                widget = target
        if self.trace_widget is not widget or (widget is not None and self.trace_mark != line):
            if self.trace_widget is not None and self.trace_widget.winfo_exists():
                self.trace_widget.tag_remove("execution_line", "1.0", "end")
            self.trace_widget = widget
            self.trace_mark = line if widget is not None else None
            if widget is not None:
                widget.tag_add("execution_line", f"{line}.0", f"{line}.0 lineend + 1c")
                if widget is self.code:
                    widget.see(f"{line}.0")
        if self.state == "running" and (self.execution_phase or line or self.status.get().startswith(("実行中:", "直近:"))):
            if widget is not None:
                filename = buf["file"].name if buf["file"] else buf["label"]
                if self.execution_phase in ("waiting","listening","running"):
                    phase = self.phase_label()
                    self.status.set(f"{phase}（{'直近 ' if self.trace_recent else ''}{filename} {line}行）")
                else:
                    self.status.set(f"{'直近' if self.trace_recent else '実行中'}: {filename} {line}行")
            else:
                self.status.set(self.phase_label())

    def phase_label(self):
        return {"checking":"開始済み・実行状態を確認中","running":"実行中",
                "waiting":"待機中（wait）","listening":"イベント待ち"}.get(
                    self.execution_phase,"実行受付済み・イベント待受中")

    def refresh(self,state,*,can_stop_waiting=False):
        self.state=state
        self.can_stop_waiting = state == "waiting" and can_stop_waiting
        if state!="running":
            self.execution_phase=None
            self.trace_line=0
            self.show_trace()
        if state!="armed":self.first_focus=self.last_focus=None
        labels=dict(idle="未接続",pair="コピー済み。マイクラのチャットに貼り付けて許可してください。",handshake="ワールド応答を確認中",ready="接続済み",sending="送信中",armed="送信済み。マイクラに戻ると開始",starting="開始を確認中",running="実行受付済み・イベント待受中",stopping="停止を確認中",connecting="接続コマンドを準備中", waiting="通信は接続済み。マイクラの応答待ち", disconnecting="切断中")
        self.status.set(labels[state])
        can_disconnect=state in ("ready","running","armed","handshake","waiting")
        self.connect.configure(text="切断" if can_disconnect else "接続コマンドをコピー",
                               state="normal" if can_disconnect or state in ("idle","pair") else "disabled")
        self.run_button.configure(state="normal" if state in ("ready","running") else "disabled")
        self.stop_button.configure(state="normal" if state in ("sending","armed","starting","running") or self.can_stop_waiting else "disabled")
        self.start_button.configure(state="normal" if state=="armed" else "disabled")
    def start_connection_qa(self):
        if self.connection_qa is not None:
            return
        self.tabs.select(self.game_tab)
        if self.state != "ready" or not self.bridge or self.bridge.poll() is not None or self.connected_pack not in ("0.4.6","0.4.7","1.0.0"):
            self.log(self.game_log,"[QA] スキップ：対応する実行パックに接続済み・停止済みのときだけ実行します。新規接続はしません。\n")
            return
        self.connection_qa = {"n":0,"phase":"","until":0,"finish":None,
                              "legacy":self.connected_pack=="0.4.6"}
        if self.connection_qa["legacy"] and self.bridge_write("trace_mode",enabled=True) is False:
            return
        self.connect.configure(state="disabled")
        self.run_button.configure(state="disabled")
        self.start_button.configure(state="disabled")
        self.stop_button.configure(state="normal")
        self.log(self.game_log,"[QA] 接続済みのテストを開始。編集内容やワールドのブロックは変更しません。\n")
        self.qa_next()

    def qa_next(self):
        qa=self.connection_qa
        qa["n"]+=1
        # Different source each round. Only variable assignment and waiting: no chat, commands or world mutations.
        source=f'from pyworld import wait\nround_number = {qa["n"]}\nwait(8)\n'
        qa["phase"]="stage"
        qa["until"]=time.monotonic()+15
        self.status.set(f"QA {qa['n']}/20：送信中")
        self.bridge_write("stage",payload=json.dumps(compile_script(source),ensure_ascii=True,separators=(",",":")))

    def qa_stop(self, reason=None):
        qa=self.connection_qa
        if not qa:
            return
        if reason:
            qa["finish"]=reason
        if qa["phase"]!="stop":
            qa["phase"]="stop"
            qa["until"]=time.monotonic()+18
            self.status.set(f"QA {qa['n']}/20：停止確認中")
            self.bridge_write("stop")

    def qa_finish(self, message, state="ready"):
        qa=self.connection_qa
        self.connection_qa=None
        if qa["legacy"] and state!="idle":
            if self.bridge_write("trace_mode",enabled=self.trace_enabled.get()) is False:
                state="idle"
        self.refresh(state,can_stop_waiting=state=="waiting")
        self.status.set(message)
        self.log(self.game_log,message+"\n")

    def qa_event(self, msg):
        qa=self.connection_qa
        event=msg.get("event")
        if event=="idle":
            self.connected_pack=None
            self.qa_finish(f"QA 中断：接続が終了（{qa['n']-1}/20）","idle")
        elif event in ("error","runtime_error","waiting"):
            self.qa_stop(f"QA 中断：ゲーム応答または実行エラー（{qa['n']-1}/20）")
        elif qa["phase"]=="stage" and event=="armed":
            qa["phase"]="go"
            qa["until"]=time.monotonic()+12
            self.status.set(f"QA {qa['n']}/20：開始確認中")
            self.bridge_write("go")
        elif qa["phase"]=="go" and event=="running":
            qa["phase"]="wait"
            qa["until"]=time.monotonic()+12
            self.status.set(f"QA {qa['n']}/20：実行待機を確認中")
        elif qa["phase"]=="wait" and (
            (not qa["legacy"] and event=="run_state" and msg.get("state")=="waiting")
            or (qa["legacy"] and event=="trace" and msg.get("line")==3 and not msg.get("recent"))
        ):
            self.qa_stop()
        elif qa["phase"]=="stop" and event=="ready" and msg.get("stopped"):
            if qa["finish"]:
                self.qa_finish(qa["finish"])
            elif qa["n"]==20:
                self.qa_finish("QA 合格：20/20（再接続なし）")
            else:
                self.log(self.game_log,f"[QA] {qa['n']}/20：開始・待機・停止を確認。\n")
                self.qa_next()

    def game_run(self):
        if self.connection_qa or self.state not in ("ready","running"):return
        tree = self.check_game_code()
        if tree is None:
            return
        self.clear_checked_problems("Python構文","マイクラ実行用")
        self.sent_source = self.source()
        self.sent_buffer = self.active_buffer
        payload=json.dumps(tree,ensure_ascii=True,allow_nan=False,separators=(",",":"))
        self.run_requested_at = time.monotonic()
        self.go_requested_at = None
        self.tabs.select(self.game_tab)
        self.refresh("sending")
        self.bridge_write("stage",payload=payload)
    def game_stop(self):
        if self.connection_qa:
            self.qa_stop("QA 中断：停止を確認")
            return
        if self.bridge and (self.state in ("sending", "armed", "starting", "running") or self.can_stop_waiting):
            self.refresh("stopping")
            self.bridge_write("stop")
    def game_go(self):
        if self.state=="armed":
            self.go_requested_at = time.monotonic()
            self.refresh("starting")
            self.bridge_write("go")
    def local_run(self):
        if self.practice and self.practice.poll() is None:return
        if not messagebox.askyesno("普通のPython","このPCのPythonで実行します。信頼できるコードですか？",parent=self.root):return
        p=Path(self.session.name)/"program.py"
        self.practice_origin = (self.active_buffer, self.source())
        p.write_text(self.source(),encoding="utf-8",newline="\n")
        self.py_log.configure(state="normal");self.py_log.delete("1.0","end");self.py_log.configure(state="disabled")
        try:
            self.practice=subprocess.Popen([interpreter(),"-I","-B","-X","utf8","-u",str(p)],cwd=self.file.parent if self.file else self.session.name,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,creationflags=FLAGS)
        except OSError as exc: self.log(self.py_log,str(exc));return
        threading.Thread(target=self.practice_read,args=(self.practice,),daemon=True).start()
    def practice_read(self,p):
        decoder=codecs.getincrementaldecoder("utf-8")(errors="replace")
        with p.stdout:
            while data:=p.stdout.read1(4096):
                self.queue.put(("python",p,decoder.decode(data)))
        result=p.wait()
        p.stdin.close()
        self.queue.put(("python",p,decoder.decode(b"",final=True)+f"\n終了コード: {result}\n"))
        if result > 0:
            self.queue.put(("python_exit",p,result))
    def local_stop(self):
        if self.practice and self.practice.poll() is None:self.practice.terminate()
    def local_send(self,_=None):
        if not self.practice or self.practice.poll() is not None:return
        value=self.py_input.get()
        try:
            self.practice.stdin.write((value+"\n").encode("utf-8"));self.practice.stdin.flush()
            self.py_input.delete(0,"end");self.log(self.py_log,value+"\n")
        except OSError: self.log(self.py_log,"\n入力待ちではありません。\n")
    def poll(self):
        for _ in range(100):
            try:kind,p,m=self.queue.get_nowait()
            except queue.Empty:break
            if kind=="python":
                if p is self.practice:self.log(self.py_log,m)
                continue
            if kind == "python_exit":
                if p is self.practice and self.practice_origin:
                    buf, original = self.practice_origin
                    traceback = self.py_log.get("1.0","end")
                    notes = re.findall(r'File "[^"]*program\.py", line (\d+)',traceback)
                    self.add_problem("普通のPython実行", f"終了コード {m}。詳細は普通のPythonの出力欄を確認してください。",
                                     int(notes[-1]) if notes else None, buffer=buf, source=original, show=False)
                continue
            if p is not self.bridge:continue
            event=m.get("event")
            if self.connection_qa:
                self.qa_event(m)
                continue
            if event in ("idle","handshake"):
                self.connected_pack=None
            if event=="copy":
                try:
                    self.root.clipboard_clear();self.root.clipboard_append(m["text"]);self.refresh("pair")
                except tk.TclError: self.log(self.game_log,"コピーできませんでした。もう一度押してください。\n")
            elif event=="pair_expired":
                if self.state=="pair":
                    self.refresh("idle")
                    self.status.set("接続コマンドの期限切れ。コピーし直してください。")
            elif event=="waiting":
                if self.state=="disconnecting":
                    continue
                previous=self.status.get()
                self.refresh("waiting",can_stop_waiting=m.get("canStop") is True and self.state!="stopping")
                message={
                    "old_pack":"通信は接続済み。PyWorld Bridgeの実行パック 1.0.0 を確認してください。",
                    "operation":"応答待ち。復帰後に停止を確認します。自動で再実行はしません。",
                }.get(m.get("reason"),"通信は接続済み。ゲームを再開すると自動で再確認します。")
                if self.can_stop_waiting:
                    message += " 停止を予約できます。"
                self.status.set(message)
                if previous!=message:self.log(self.game_log,message+"\n")
            elif event=="error":
                kind = {"stage": "送信", "go": "開始", "stop": "停止", "hello": "パック接続",
                        "keep": "接続状態", "disconnect": "切断"}.get(m.get("phase"), "接続")
                self.log(self.game_log, "[" + kind + "] " + m["message"] + "\n")
                self.add_problem("マイクラ"+kind, m["message"], show=False)
                if self.state in ("sending", "starting", "stopping", "connecting"):
                    self.refresh("ready" if m.get("connected") else "idle")
            elif event == "run_state":
                if self.state != "running":
                    continue
                phase = m.get("state")
                if phase == "complete":
                    self.refresh("ready")
                    self.status.set("完了・接続は維持")
                    self.log(self.game_log,self.status.get()+"\n")
                elif phase in ("running","waiting","listening"):
                    self.execution_phase=phase
                    self.status.set(self.phase_label())
                    self.show_trace()
            elif event == "trace":
                if self.state == "running" and self.trace_enabled.get():
                    self.trace_line = m.get("line", 0)
                    self.trace_recent = m.get("recent") is True
                    self.show_trace()
            elif event == "runtime_error":
                line = m.get("line")
                self.log(self.game_log, f"[ゲーム実行] {line}行で停止。詳細はマイクラのチャットで確認できます。\n"
                         if line else "[ゲーム実行] 実行エラー。詳細はマイクラのチャットで確認できます。\n")
                reason = m.get("reason") or "命令が失敗しました。詳細はマイクラのチャットに表示されます。"
                if self.state == "running":
                    self.refresh("ready")
                    self.status.set(f"実行エラー（{line}行）" if line else "実行エラー")
                if m.get("reason"):
                    self.log(self.game_log, reason+"\n")
                self.add_problem("ゲーム実行", reason,
                                 line or None, buffer=self.sent_buffer, source=self.sent_source)
                if line and self.sent_buffer is self.active_buffer and self.sent_source == self.source():
                    self.goto_line(line)
            elif event in ("idle","handshake","ready","sending","armed","running"):
                if self.state == "disconnecting" and event != "idle":
                    continue
                if self.state == "stopping" and event in ("sending", "armed", "running"):
                    continue
                before=self.state
                self.refresh(event)
                if event=="running":
                    self.execution_phase="checking" if m.get("reportsState") else None
                    self.status.set(self.phase_label())
                if event=="ready" and m.get("stopped"):
                    self.status.set("停止済み・接続は維持")
                if event=="sending":self.status.set(f"送信中 {m.get('current',0)} / {m.get('total','?')}")
                if event in ("armed", "ready", "running"):
                    timing = ""
                    if event == "ready" and m.get("packVersion"):
                        version = m["packVersion"]
                        self.connected_pack=version
                        if version in {"0.4.1", "0.4.2"}:
                            old = "（装備・持ち物・スコアボードの追加APIは最新版パックが必要）"
                        elif version == "0.4.3":
                            old = "（スコアボードの追加APIは0.4.4が必要）"
                        elif version == "0.4.5":
                            old = "（実行行の表示は0.4.6が必要）"
                        elif version == "0.4.6":
                            old = "（待機・完了の判定は0.4.7以降のパックが必要）"
                        else:
                            old = ""
                        self.log(self.game_log, f"実行パック {version} に接続{old}\n")
                    if event == "armed" and self.run_requested_at is not None:
                        timing = f"（実行ボタンから送信完了まで {time.monotonic() - self.run_requested_at:.2f} 秒）"
                    elif event == "running" and not m.get("restored") and self.go_requested_at is not None:
                        timing = f"（開始要求からゲーム応答まで {time.monotonic() - self.go_requested_at:.2f} 秒）"
                    prefix="再接続せずに復帰。 " if m.get("restored") and before=="waiting" else ""
                    self.log(self.game_log, prefix + self.status.get() + timing + "\n")
        if self.connection_qa and time.monotonic()>self.connection_qa["until"]:
            qa=self.connection_qa
            if qa["phase"]=="stop":
                self.qa_finish(f"QA 中断：停止未確認（{qa['n']-1}/20）","waiting")
            else:
                self.qa_stop(f"QA 中断：応答待ち時間を超過（{qa['n']-1}/20）")
        if self.state=="armed":
            t=time.monotonic()
            if self.last_focus is not None and t-self.last_focus>.75:self.first_focus=None
            self.last_focus=t
            if game_foreground():
                if self.first_focus is None:self.first_focus=t
                elif t-self.first_focus>=.5:self.game_go()
            else:self.first_focus=None
        self.poll_job = self.root.after(50,self.poll)
    def close(self):
        for buf in list(self.buffers):
            if buf["text"].edit_modified():
                self.switch_tab(buf)
                if not self.confirm_replace():
                    return
        self.update_recovery(clear=True)
        self.local_stop()
        if self.practice:
            try:self.practice.wait(timeout=2)
            except subprocess.TimeoutExpired:self.practice.kill();self.practice.wait()
        if self.bridge and self.bridge.poll() is None:
            self.bridge_write("quit")
            try:self.bridge.wait(timeout=3)
            except subprocess.TimeoutExpired:self.bridge.terminate();self.bridge.wait()
        for p in (self.practice,self.bridge):
            if p:
                for stream in (p.stdin,p.stdout):
                    if stream and not stream.closed:
                        stream.close()
        self.session.cleanup()
        self.root.after_cancel(self.highlight_job)
        self.root.after_cancel(self.poll_job)
        self.root.after_cancel(self.recovery_job)
        if self.editor_update_job is not None:
            self.root.after_cancel(self.editor_update_job)
        self.root.destroy()


if __name__=="__main__":
    from editor_workspace import own_recovery
    win=tk.Tk()
    with own_recovery(DEFAULT_RECOVERY) as lease:
        if lease is False:
            win.withdraw()
            messagebox.showinfo("PyWorld Bridge","すでにPyWorld Bridgeが開いています。",parent=win)
            win.destroy()
        else:
            Editor(win,recovery_file=DEFAULT_RECOVERY if lease else None)
            win.mainloop()
