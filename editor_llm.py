"""Editor panel for explicit LAN model connections and reversible code edits."""
import json
from pathlib import Path
import queue
import tempfile
import threading
import tkinter as tk
from tkinter import ttk

from editor_workspace import DEFAULT_RECOVERY
from local_llm import CandidateError, Endpoint, LLMError, LocalClient, diagnosis, difference, make_repair, MAX_SOURCE

PROFILES = DEFAULT_RECOVERY.with_name("local-llm.json")
DEFAULT = "127.0.0.1:1234"


def read_profiles(path):
    try:
        with path.open(encoding="utf-8") as handle:
            data = json.loads(handle.read(8192))
        return [item for item in data[:12] if isinstance(item, str) and parse_profile(item)]
    except (AttributeError, OSError, ValueError, TypeError, RecursionError):
        return []


def parse_profile(text):
    ip, sep, port = text.rpartition(":")
    if not sep:
        raise LLMError("接続先の履歴を読み込めません。")
    return Endpoint.parse(ip.removeprefix("[").removesuffix("]"), port)


def profile_label(endpoint):
    ip = f"[{endpoint.ip}]" if ":" in endpoint.ip else endpoint.ip
    return f"{ip}:{endpoint.port}"


class LLMPanel:
    def __init__(self, parent, editor, profiles_path=PROFILES):
        self.editor = editor
        self.parent = parent
        self.profiles_path = profiles_path
        self.profiles = list(dict.fromkeys([*(read_profiles(profiles_path) if profiles_path else []), DEFAULT]))
        self.configuration = None
        self.models = []
        self.pending = None
        self.busy = False
        self.queue = queue.Queue()
        self.status = tk.StringVar(parent, value="IPとポートを指定してモデルを取得してください。")
        endpoint = parse_profile(self.profiles[0])
        self.profile = tk.StringVar(parent, value=self.profiles[0])
        self.ip = tk.StringVar(parent, value=endpoint.ip)
        self.port = tk.StringVar(parent, value=str(endpoint.port))
        self.token = tk.StringVar(parent)
        self.model = tk.StringVar(parent)
        self.mode = tk.StringVar(parent, value="マイクラ用")
        self.instruction = tk.StringVar(parent)

        row = ttk.Frame(parent)
        row.pack(fill="x")
        ttk.Label(row,text="接続先").pack(side="left")
        self.history = ttk.Combobox(row, textvariable=self.profile, values=self.profiles, width=22, state="readonly")
        self.history.pack(side="left",padx=4)
        self.history.bind("<<ComboboxSelected>>", self.select_profile)
        ttk.Label(row,text="IP").pack(side="left")
        self.ip_entry = ttk.Entry(row,textvariable=self.ip,width=17)
        self.ip_entry.pack(side="left",padx=(3,6))
        ttk.Label(row,text="ポート").pack(side="left")
        self.port_entry = ttk.Entry(row,textvariable=self.port,width=5)
        self.port_entry.pack(side="left",padx=(3,6))
        self.fetch = ttk.Button(row,text="モデルを取得",command=self.fetch_models)
        self.fetch.pack(side="left")
        for widget in (self.ip_entry,self.port_entry):
            widget.bind("<Return>",lambda _: self.fetch_models())

        row2 = ttk.Frame(parent)
        row2.pack(fill="x",pady=(4,0))
        ttk.Label(row2,text="モデル").pack(side="left")
        self.model_picker=ttk.Combobox(row2,textvariable=self.model,state="readonly",width=25)
        self.model_picker.pack(side="left",padx=4)
        ttk.Label(row2,text="トークン（任意）").pack(side="left")
        self.token_entry=ttk.Entry(row2,textvariable=self.token,show="*",width=14)
        self.token_entry.pack(side="left",padx=(4,8))
        self.token_entry.bind("<Return>",lambda _: self.fetch_models())
        ttk.Combobox(row2,textvariable=self.mode,values=("マイクラ用","普通のPython"),state="readonly",width=12).pack(side="left")

        # Keep controls visible even when the lower pane is short.
        bar = ttk.Frame(parent)
        bar.pack(fill="x",pady=(4,0))
        ttk.Label(bar,text="やりたいこと").pack(side="left")
        self.prompt_entry=ttk.Entry(bar,textvariable=self.instruction)
        self.prompt_entry.pack(side="left",fill="x",expand=True,padx=4)
        self.prompt_entry.bind("<Return>", self.submit_prompt)
        examples=ttk.Menubutton(bar,text="依頼例")
        menu=tk.Menu(examples,tearoff=False,postcommand=lambda: self.example_menu(menu))
        examples.configure(menu=menu)
        examples.pack(side="left",padx=(0,3))
        self.manual=ttk.Button(bar,text="AIに頼む",command=self.submit_prompt)
        self.manual.pack(side="left")
        self.auto=ttk.Button(bar,text="自動修正",command=lambda: self.repair(True))
        self.auto.pack(side="left",padx=3)
        self.apply=ttk.Button(bar,text="コードに反映",command=self.apply_pending)
        self.apply.pack(side="left")
        ttk.Label(parent,textvariable=self.status,wraplength=680).pack(side="top",anchor="w",pady=(3,0))
        area=ttk.Frame(parent)
        area.pack(fill="both",expand=True)
        self.diff=tk.Text(area,height=4,state="disabled",wrap="none",font=("Consolas",10))
        vertical=ttk.Scrollbar(area,orient="vertical",command=self.diff.yview)
        horizontal=ttk.Scrollbar(area,orient="horizontal",command=self.diff.xview)
        vertical.pack(side="right",fill="y")
        horizontal.pack(side="bottom",fill="x")
        self.diff.pack(fill="both",expand=True)
        self.diff.configure(yscrollcommand=vertical.set,xscrollcommand=horizontal.set)
        self.diff.tag_configure("added",background="#e8f4eb",foreground="#1b5430")
        self.diff.tag_configure("removed",background="#fce9e7",foreground="#8a3229")
        for var in (self.ip,self.port,self.token):
            var.trace_add("write",self.changed_endpoint)
        self.model.trace_add("write",self.changed_model)
        self.mode.trace_add("write",self.changed_model)
        self.update_buttons()
        self.poll_job = parent.after(75,self.poll)
        parent.bind("<Destroy>", self.on_destroy, add="+")

    def submit_prompt(self, _event=None):
        if not self.busy and self.model.get() not in self.models:
            self.status.set("先に「モデルを取得」でモデルを選んでください。")
        else:
            self.repair(False)
        return "break"

    def example_menu(self, menu):
        menu.delete(0,"end")
        has_code=bool(self.editor.source().strip())
        if self.current_mode()=="game":
            suggestions=(
                ("ゴールで得点", "ゴールしたら得点を1増やす処理を足して。"),
                ("待ち時間の調整", "カウントダウンを3秒にして。他の動作は変えないで。"),
            ) if has_code else (
                ("チェックポイントレース", "順番にチェックポイントを通ってゴールするミニゲームを作って。タイムも表示して。"),
                ("簡単な建築", "自分の前に、正面に入り口がある石の小屋を作って。"),
            )
        else:
            suggestions=(
                ("入力ミスに対応", "入力が空のときは、もう一度入力を求めるように直して。"),
                ("コメントを追加", "処理の流れが分かるように短い日本語コメントを入れて。"),
            ) if has_code else (
                ("九九の表", "1から9までの九九の表を表示するプログラムを作って。"),
                ("簡単なクイズ", "問題を3つ出して、最後に正解数を表示するクイズを作って。"),
            )
        for label, text in suggestions:
            menu.add_command(label=label,command=lambda value=text: self.use_example(value))

    def use_example(self, text):
        self.instruction.set(text)
        self.prompt_entry.focus_set()
        self.prompt_entry.icursor("end")

    def select_profile(self, _event=None):
        if self.busy:
            return
        ep = parse_profile(self.profile.get())
        self.ip.set(ep.ip)
        self.port.set(str(ep.port))
        self.token.set("")
        self.fetch_models()

    def current_client(self):
        return LocalClient(Endpoint.parse(self.ip.get(),self.port.get()),self.token.get())

    def current_mode(self):
        return "game" if self.mode.get()=="マイクラ用" else "python"

    def changed_endpoint(self, *_):
        self.configuration = None
        self.models = []
        self.model_picker.configure(values=[])
        self.model.set("")
        self.pending = None
        self.write_diff("")
        self.status.set("接続先または認証が変更されました。モデルを取得してください。")
        self.update_buttons()

    def changed_model(self, *_):
        self.pending = None
        self.write_diff("")
        self.update_buttons()

    def write_diff(self, diff):
        self.diff.configure(state="normal")
        self.diff.delete("1.0","end")
        for line in diff.splitlines(keepends=True):
            style = "added" if line.startswith("+") and not line.startswith("+++") else (
                "removed" if line.startswith("-") and not line.startswith("---") else "")
            self.diff.insert("end",line,style)
        self.diff.configure(state="disabled")

    def update_buttons(self):
        active = "disabled" if self.busy else "normal"
        for button in (self.fetch,self.ip_entry,self.port_entry,self.token_entry):
            button.configure(state=active)
        self.history.configure(state="disabled" if self.busy else "readonly")
        enabled = not self.busy and self.configuration is not None and self.model.get() in self.models
        for button in (self.auto,self.manual):
            button.configure(state="normal" if enabled else "disabled")
        self.apply.configure(state="normal" if not self.busy and self.pending else "disabled")

    def remember(self, endpoint):
        label=profile_label(endpoint)
        self.profiles=list(dict.fromkeys([label,*self.profiles]))[:12]
        self.profile.set(label)
        self.history.configure(values=self.profiles)
        if self.profiles_path is None:
            return
        temp=None
        try:
            self.profiles_path.parent.mkdir(parents=True,exist_ok=True)
            with tempfile.NamedTemporaryFile(dir=self.profiles_path.parent,prefix=".llm-",delete=False) as f:
                temp=Path(f.name)
                f.write(json.dumps(self.profiles).encode("utf-8"))
            temp.replace(self.profiles_path)
        except OSError:
            return
        finally:
            if temp:
                try:
                    temp.unlink(missing_ok=True)
                except OSError:
                    pass

    def start(self, handler, task, status):
        self.busy=True
        self.pending=None
        self.write_diff("")
        self.status.set(status)
        self.update_buttons()

        def worker():
            try:
                value=task()
            except CandidateError as exc:
                self.queue.put((self.show_rejected,(str(exc),exc.candidate)))
            except LLMError as exc:
                self.queue.put((None,str(exc)))
            except (ValueError, RecursionError, UnicodeError):
                self.queue.put((None,"コードまたはAPI応答を処理できませんでした。"))
            else:
                self.queue.put((handler,value))
        threading.Thread(target=worker,daemon=True).start()

    def show_rejected(self, result):
        reason, code = result
        self.write_diff(code)
        self.status.set(reason + "。下に未反映のコードを表示します。")

    def on_destroy(self, event):
        if event.widget is self.parent:
            self.parent.after_cancel(self.poll_job)

    def poll(self):
        try:
            finish,value=self.queue.get_nowait()
        except queue.Empty:
            pass
        else:
            self.busy=False
            if finish is None:
                self.status.set(value)
            else:
                finish(value)
            self.update_buttons()
        self.poll_job = self.parent.after(75,self.poll)

    def fetch_models(self):
        if self.busy:
            return
        previous = self.model.get()
        old_endpoint=self.configuration
        self.configuration=None
        self.models=[]
        self.model_picker.configure(values=[])
        self.model.set("")
        try:
            client=self.current_client()
        except LLMError as exc:
            self.status.set(str(exc))
            self.update_buttons()
            return
        endpoint=client.endpoint

        def finish(models):
            if not models:
                self.status.set("利用できるモデルがありません。サーバーにモデルを用意して再取得してください。")
                return
            self.configuration=endpoint
            self.models=models
            self.model_picker.configure(values=models)
            self.model.set(previous if endpoint==old_endpoint and previous in models else models[0])
            self.remember(endpoint)
            self.status.set(f"{len(models)}件のモデルを取得。「〜を作って」「〜に変えて」と頼めます。")
        self.start(finish,client.models,"モデル一覧を取得中…")

    def repair(self, automatic):
        if self.busy or self.model.get() not in self.models:
            return
        model, mode = self.model.get(), self.current_mode()
        source, buf = self.editor.source(), self.editor.active_buffer
        is_new = not source.strip()
        if len(source.encode("utf-8"))>MAX_SOURCE:
            self.status.set("50 KB以内のコードで依頼してください。")
            return
        if automatic and is_new:
            self.status.set("空のタブは「やりたいこと」に書いて「AIに頼む」で作れます。")
            return
        error=diagnosis(source,mode) if not is_new else ""
        instruction = self.instruction.get().strip()
        if automatic and not error:
            self.status.set("修正対象のエラーが見つかりません。動作を変えるときは「やりたいこと」を入力して「AIに頼む」を使ってください。")
            return
        if not automatic and not instruction:
            self.status.set("空のタブには作りたいものを、コードがあれば変えたいことを入力してください。")
            return
        if len(instruction)>2000:
            self.status.set("依頼は2000文字以内にしてください。")
            return
        try:
            client=self.current_client()
        except LLMError as exc:
            self.status.set(str(exc))
            return
        if client.endpoint!=self.configuration:
            self.status.set("この接続先のモデルを取得してください。")
            return

        def finish(code):
            if self.model.get()!=model or self.current_mode()!=mode:
                self.status.set("モデルまたはコードの対象が変わったため、修正を中止しました。")
                return
            if source.rstrip("\n")==code.rstrip("\n"):
                self.status.set("モデルから変更なしの回答が返りました。")
                return
            self.pending=(buf,source,code)
            self.write_diff(code if is_new else difference(source,code))
            if automatic:
                self.apply_pending()
            elif is_new:
                self.status.set("新規コードのプレビューです。確認して「コードに反映」を押してください。")
            else:
                self.status.set("変更の差分です。確認して「コードに反映」を押してください。")

        self.start(finish, lambda: make_repair(client,model,source,mode,
                                              instruction=instruction,error=error,retry=automatic),
                   "ローカルLLMで作成中…" if is_new else "ローカルLLMで修正中…")

    def apply_pending(self):
        if self.pending is None or self.busy:
            return
        buf,source,after=self.pending
        self.pending=None
        self.update_buttons()
        if self.editor.active_buffer is not buf or self.editor.source()!=source:
            self.status.set("送信したタブやコードが変わったため、上書きしませんでした。")
            return
        text=self.editor.code
        cursor=text.index("insert")
        text.edit_separator()
        text.replace("1.0","end-1c",after)
        text.edit_separator()
        text.mark_set("insert",cursor)
        self.editor.caption()
        self.status.set("エディタに修正を適用しました。Ctrl+Zで戻せます。保存・実行はしていません。")
