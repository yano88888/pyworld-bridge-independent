import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import sys
import tempfile
import threading
import time
import tkinter as tk
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from editor import Editor
from local_llm import Endpoint, LLMError, LocalClient, diagnosis, make_repair, clean_code, game_context, MAX_BODY

class LocalLLM(unittest.TestCase):
    def setUp(self):
        self.requests=[]
        self.model_response={"data":[{"id":"test-code"},{"id":"test-extra"},{"id":"test-code"}]}
        self.status=200
        self.release=threading.Event()
        self.release.set()
        self.replies=[]
        self.when_empty="x = 2\n"
        owner=self

        class Handler(BaseHTTPRequestHandler):
            def reply(self):
                data=self.rfile.read(int(self.headers.get("Content-Length", "0")))
                owner.requests.append((self.command,self.path,self.headers.get("Authorization"),data))
                if self.command=="POST":
                    if not owner.release.wait(3):
                        self.send_error(500)
                        return
                    code=owner.replies.pop(0) if owner.replies else owner.when_empty
                    answer={"choices":[{"message":{"content":code},"finish_reason":"stop"}]}
                else:
                    answer=owner.model_response
                encoded=answer if isinstance(answer,bytes) else json.dumps(answer).encode()
                self.send_response(owner.status)
                self.send_header("Location","http://127.0.0.1:1/bad")
                self.send_header("Content-Length",str(len(encoded)))
                self.end_headers()
                self.wfile.write(encoded)
            do_GET=do_POST=reply
            def log_message(self, *_): pass
        self.http=ThreadingHTTPServer(("127.0.0.1",0),Handler)
        threading.Thread(target=self.http.serve_forever,daemon=True).start()
        self.addCleanup(self.http.server_close)
        self.addCleanup(self.http.shutdown)
        self.addCleanup(self.release.set)
        self.client=LocalClient(Endpoint.parse("127.0.0.1",self.http.server_port),"test-token")

    def test_models_reads_exact_api_with_token_and_deduplicates(self):
        self.assertEqual(self.client.models(),["test-code","test-extra"])
        self.assertEqual(self.requests,[("GET","/v1/models","Bearer test-token",b"")])
        self.model_response={"data":[]}
        self.assertEqual(self.client.models(),[])

    def test_cloud_url_and_public_ip_are_not_accepted(self):
        for ip,port in (("8.8.8.8",1234),("https://127.0.0.1",1234),("0.0.0.0",1234),
                        ("localhost",1234),("127.0.0.1",0),("::ffff:8.8.8.8",1234),("127.1.1.1",65536)):
            with self.subTest(ip=ip,port=port), self.assertRaises(LLMError):
                Endpoint.parse(ip,port)
        self.assertEqual(Endpoint.parse("192.168.2.42",1234).port,1234)
        self.assertEqual(Endpoint.parse("::1",11434).ip,"::1")
        self.assertEqual(self.requests,[])

    def test_auth_redirect_oversize_and_bad_json(self):
        for status,message in ((302,"転送"),(401,"認証"),(500,"HTTP 500")):
            self.status=status
            with self.assertRaisesRegex(LLMError,message):
                self.client.models()
        self.status=200
        for body,message in ((b"x"* (MAX_BODY+1),"大きすぎ"),(b"not-json","JSON"),({"result":[]},"形式")):
            self.model_response=body
            with self.assertRaisesRegex(LLMError,message):
                self.client.models()
        self.assertEqual(len(self.requests),6)

    def test_manual_never_executes_and_retries_bad_code_once(self):
        self.replies=['script_api("player.fake")'] * 2
        with self.assertRaisesRegex(LLMError,"未対応"):
            make_repair(self.client,"test-code","chat('before')","game",instruction="直す")
        request=self.requests[0]
        self.assertEqual(request[:3],("POST","/v1/chat/completions","Bearer test-token"))
        sent=json.loads(request[3])
        self.assertEqual(sent["model"],"test-code")
        self.assertEqual(json.loads(sent["messages"][1]["content"])["source"],"chat('before')")
        self.assertEqual(len(self.requests),2)
        self.replies=["raise RuntimeError('should never run')"]
        self.assertIn("raise RuntimeError",make_repair(self.client,"test-code","x=1","python",instruction="change"))

    def test_auto_retries_with_diagnostics_and_aborts_persistent_failure(self):
        self.replies=["if", "chat('ok')"]
        self.assertEqual(make_repair(self.client,"test-code","chat(","game",error="1行: 不正",retry=True),
                         "chat('ok')\n")
        self.assertEqual(len(self.requests),2)
        self.replies=["if","if","if","chat('not used')"]
        with self.assertRaises(LLMError):
            make_repair(self.client,"test-code","chat(","game",error="1行: 不正",retry=True)
        self.assertEqual(len(self.requests),5)
        self.assertTrue(diagnosis('script_api(name="bad")',"game"))
        fence=chr(96)*3
        self.assertEqual(clean_code(fence+"python\nx = 5\n"+fence),"x = 5\n")
        for invalid in ("", None, "x\x00", "\ud800"):
            with self.assertRaises(LLMError):
                clean_code(invalid)
        self.replies=["# No program"] * 2
        with self.assertRaisesRegex(LLMError,"コード本体"):
            make_repair(self.client,"test-code","x=1","python",instruction="change")

    def panel(self):
        root=tk.Tk()
        root.withdraw()
        app=Editor(root,recovery_file=None)
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.addCleanup(lambda:(app.code.edit_modified(False),app.close()))
        panel=app.llm_panel
        panel.profiles_path=Path(temp.name)/"profiles.json"
        panel.port.set(str(self.http.server_port))
        panel.token.set("test-token")
        self.assertEqual(self.requests,[])
        panel.fetch.invoke()
        self.wait(root,lambda:not panel.busy)
        self.assertEqual(panel.model.get(),"test-code")
        self.assertNotIn("test-token",panel.profiles_path.read_text())
        return root,app,panel

    def wait(self,root,condition):
        for _ in range(400):
            root.update()
            if condition():
                return
            time.sleep(.01)
        self.fail("Tk did not finish processing the request")

    def test_ui_fetch_manual_and_apply_with_undo(self):
        root,app,panel=self.panel()
        app.replace("x = 1\n",None)
        panel.instruction.set("2に")
        panel.manual.invoke()
        self.wait(root,lambda:not panel.busy)
        self.assertIn("+x = 2",panel.diff.get("1.0","end"))
        self.assertEqual(app.source(),"x = 1\n")
        panel.apply.invoke()
        self.assertEqual(app.source(),"x = 2\n")
        self.assertTrue(app.code.edit_modified())
        app.code.edit_undo()
        self.assertEqual(app.source(),"x = 1\n")
        self.assertIsNone(app.practice)
        self.assertIsNone(app.bridge)

    def test_ui_autofix_and_preserve_editor_on_stale_request(self):
        root,app,panel=self.panel()
        app.replace("x = (\n",None)
        panel.auto.invoke()
        self.wait(root,lambda:not panel.busy)
        self.assertEqual(app.source(),"x = 2\n")
        self.assertIn("実行はしていません",panel.status.get())
        app.code.edit_undo()
        self.assertEqual(app.source(),"x = (\n")
        self.release.clear()
        panel.auto.invoke()
        other=app.new_tab("x = 99\n",label="別タブ")
        self.release.set()
        self.wait(root,lambda:not panel.busy)
        self.assertEqual(app.active_buffer,other)
        self.assertEqual(app.source(),"x = 99\n")
        self.assertIn("上書きしません",panel.status.get())

    def test_ui_selection_fetches_model_list_and_clears_old_token(self):
        root,app,panel=self.panel()
        self.model_response={"data":[{"id":"refreshed"}]}
        panel.select_profile()
        self.wait(root,lambda:not panel.busy)
        self.assertEqual(panel.model.get(),"refreshed")
        self.assertIsNone(self.requests[-1][2])
        panel.ip.set("192.168.1.1")
        self.assertEqual(panel.model.get(),"")
        self.assertEqual(str(panel.auto.cget("state")),"disabled")


    def test_blank_request_generates_reads_no_other_tabs_and_applies_only_on_click(self):
        root,app,panel=self.panel()
        app.replace("private_text = 'do not send this'\n",None)
        original=app.active_buffer
        target=app.new_tab(label="新規")
        self.replies=['script_api("missing.bad")','from pyworld import chat\nchat("開始")\n']
        panel.use_example("開始と表示するマイクラ用コードを作って。")
        self.assertEqual(len(self.requests),1)
        panel.manual.invoke()
        self.wait(root,lambda:not panel.busy)
        self.assertEqual(app.active_buffer,target)
        self.assertEqual(app.source(),"")
        self.assertIn('chat("開始")',panel.diff.get("1.0","end"))
        self.assertNotIn("+++",panel.diff.get("1.0","end"))
        payload=json.loads(self.requests[1][3])
        content=json.loads(payload["messages"][1]["content"])
        self.assertEqual(content["operation"],"create")
        self.assertNotIn("source",content)
        self.assertNotIn("private_text",self.requests[2][3].decode())
        panel.apply.invoke()
        self.assertEqual(app.source(),'from pyworld import chat\nchat("開始")\n')
        self.assertEqual(original["text"].get("1.0","end-1c"),"private_text = 'do not send this'\n")
        self.assertIsNone(app.bridge)
        app.code.edit_undo()
        self.assertEqual(app.source(),"")
        original["text"].edit_modified(False)

    def test_blank_auto_does_not_submit_and_blank_create_preserves_new_edits(self):
        root,app,panel=self.panel()
        app.replace("",None)
        panel.auto.invoke()
        self.assertEqual(len(self.requests),1)
        self.assertIn("空のタブ",panel.status.get())
        panel.manual.invoke()
        self.assertEqual(len(self.requests),1)
        self.release.clear()
        panel.instruction.set("コードを作って。")
        panel.submit_prompt()
        self.assertTrue(panel.busy)
        app.code.insert("1.0","x = 999\n")
        self.release.set()
        self.wait(root,lambda:not panel.busy)
        panel.apply.invoke()
        self.assertEqual(app.source(),"x = 999\n")
        self.assertIn("上書きしません",panel.status.get())

    def test_blank_python_uses_normal_python_without_game_catalog(self):
        code=make_repair(self.client,"test-code"," \n","python",instruction="整数の変数を作って。")
        self.assertEqual(code,"x = 2\n")
        messages=json.loads(self.requests[-1][3])["messages"]
        self.assertNotIn("restricted Minecraft",messages[0]["content"])
        self.assertEqual(json.loads(messages[1]["content"])["operation"],"create")


    def test_prompt_includes_real_subset_relevant_returns_and_compilable_example(self):
        context=game_context("ゴールで得点が増えるレース","")
        self.assertIn("instead of print()",context)
        self.assertIn("NO parameters",context)
        self.assertIn("watch_region",context)
        self.assertIn("scoreboard.add: objective: str",context)
        self.assertIn("加算後の得点",context)
        _,example=context.split("Working example (structure only):\n",1)
        example=example.split("\nRelevant signatures",1)[0]
        self.assertEqual(diagnosis(example,"game"),"")
        fence=chr(96)*3
        response="<think>ignore this</think>\n説明が先。\n\n"+fence+"python\nchat('hello')\n"+fence+"\n\n以上です。"
        self.assertEqual(clean_code(response),"chat('hello')\n")
        with self.assertRaisesRegex(LLMError,"複数"):
            clean_code(fence+"python\nx=1\n"+fence+"\n"+fence+"python\nx=2\n"+fence)

    def test_ui_rejected_candidate_is_visible_but_cannot_apply(self):
        root,app,panel=self.panel()
        app.replace("",None)
        panel.instruction.set("クイズを作って")
        self.replies=["import time", "print('start')", "class Bad: pass"]
        panel.submit_prompt()
        self.wait(root,lambda:not panel.busy)
        self.assertIn("チェック不合格",panel.status.get())
        self.assertIn("ClassDef",panel.status.get())
        self.assertIn("class Bad: pass",panel.diff.get("1.0","end"))
        self.assertEqual(str(panel.apply.cget("state")),"disabled")
        self.assertEqual(app.source(),"")
        body=[json.loads(req[3])["messages"] for req in self.requests if req[0]=="POST"]
        self.assertEqual(len(body),3)
        self.assertIn("import time",body[1][2]["content"])
        self.assertIn("print",body[2][-1]["content"])
        self.assertEqual(body[0][1],body[2][1])

if __name__=="__main__":
    unittest.main(verbosity=2)
