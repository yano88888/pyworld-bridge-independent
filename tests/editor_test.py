import sys
from pathlib import Path
import time
import tempfile
import tkinter as tk
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from editor import Editor, THEMES, load_theme, save_theme

class EditorTest(unittest.TestCase):

    def test_execution_line_highlights_only_the_unchanged_run_source(self):
        win = tk.Tk()
        win.withdraw()
        app = Editor(win, recovery_file=None)
        try:
            origin = app.new_tab(source="if True:\n    wait(1)\n    chat('Done')", label="run.py")
            app.sent_source, app.sent_buffer = app.source(), origin
            app.refresh("running")
            app.trace_line = 2
            app.show_trace()
            self.assertEqual(tuple(map(str, app.code.tag_ranges("execution_line"))), ("2.0", "3.0"))
            self.assertIn("実行中: run.py 2行", app.status.get())
            self.assertNotEqual(app.code.tag_cget("execution_line","background"),
                                app.code.tag_cget("diagnostic","background"))
            cursor = app.code.index("insert")
            app.trace_line = 3
            app.trace_recent = True
            app.show_trace()
            self.assertEqual(app.code.index("insert"), cursor)
            self.assertIn("直近:", app.status.get())
            other = app.new_tab(source="x=9", label="other.py")
            app.show_trace()
            self.assertFalse(other["text"].tag_ranges("execution_line"))
            app.switch_tab(origin)
            app.code.insert("1.0", "#changed\\n")
            app.show_trace()
            self.assertFalse(app.code.tag_ranges("execution_line"))
            app.code.edit_undo()
            app.show_trace()
            self.assertTrue(app.code.tag_ranges("execution_line"))
            app.trace_enabled.set(False)
            app.toggle_trace()
            self.assertFalse(app.code.tag_ranges("execution_line"))
            app.trace_enabled.set(True)
            app.trace_line=2
            app.show_trace()
            app.refresh("stopping")
            self.assertFalse(app.code.tag_ranges("execution_line"))
        finally:
            for buf in app.buffers:
                buf["text"].edit_modified(False)
            app.close()

    def test_appearance_persistence_and_all_workspace_surfaces(self):
        with tempfile.TemporaryDirectory() as path:
            draft=Path(path)/"drafts.json"
            appearance=draft.with_name("appearance.txt")
            self.assertEqual(load_theme(appearance),"dark")
            save_theme(appearance,"light")
            self.assertEqual(load_theme(appearance),"light")
            win=tk.Tk(); win.withdraw(); app=Editor(win,recovery_file=draft)
            try:
                self.assertFalse(app.dark_mode.get())
                orig=app.active_buffer
                src="if True:\n    print(1)"
                target=app.new_tab(source=src,label="test.py")
                self.assertEqual(len(app.file_list.get_children()),2)
                self.assertEqual(app.file_list.selection(),(str(app.active_buffer["id"]),))
                for mode in ("dark","light"):
                    app.appearance.set(mode)
                    app.change_theme()
                    self.assertEqual(load_theme(appearance),mode)
                    for widget in (app.code,orig["text"],app.game_log,app.py_log,
                                   app.llm_panel.diff,app.ref_list,app.suggestions):
                        self.assertEqual(widget.cget("background"),THEMES[mode]["canvas"])
                    self.assertEqual(app.code.get("1.0","end-1c"),src)
                    self.assertEqual(app.theme_styles.lookup("TNotebook.Tab","foreground",("selected",)),
                                     THEMES[mode]["accent"])
                    self.assertEqual(str(app.run_button.cget("state")),"disabled")
                app.file_list.focus(str(orig["id"]))
                app.select_file_item(type("KeyEvent",(),{"type":tk.EventType.KeyPress})())
                self.assertIs(app.active_buffer,orig)
            finally:
                for buf in app.buffers:
                    buf["text"].edit_modified(False)
                app.close()

    def test_code_font_zoom_updates_tabs_and_persists(self):
        from editor import load_code_font_size
        with tempfile.TemporaryDirectory() as path:
            draft=Path(path)/"drafts.json"
            pref=draft.with_name("code-font-size.txt")
            self.assertEqual(load_code_font_size(pref),13)
            pref.write_text("20",encoding="utf-8")
            win=tk.Tk(); win.withdraw(); app=Editor(win,recovery_file=draft)
            try:
                self.assertEqual(app.code_font.cget("size"),20)
                original=app.code
                app.new_tab(source="if True:\n    print(1)",label="font.py")
                app.code.mark_set("insert","2.5")
                app.zoom_code(1)
                self.assertEqual(load_code_font_size(pref),21)
                self.assertEqual(app.font_size_status.get(),"21 pt")
                self.assertEqual(app.code.index("insert"),"2.5")
                self.assertEqual(app.code.get("1.0","end-1c"),"if True:\n    print(1)")
                self.assertEqual(app.code.cget("tabs"),original.cget("tabs"))
                self.assertEqual(app.code.cget("font"),original.cget("font"))
                app.set_code_font_size(500)
                self.assertEqual(app.code_font.cget("size"),32)
                app.set_code_font_size(0)
                self.assertEqual(app.code_font.cget("size"),9)
                app.set_code_font_size(13)
                self.assertEqual(load_code_font_size(pref),13)
                pref.write_text("invalid",encoding="utf-8")
                self.assertEqual(load_code_font_size(pref),13)
            finally:
                for buf in app.buffers:
                    buf["text"].edit_modified(False)
                app.close()

    def test_scoreboard_completion_has_operations_and_argument_names(self):
        from editor_context import completion
        operations = completion('script_api("scoreboard.', '')[2]
        self.assertEqual(operations, [
            "scoreboard.add", "scoreboard.create", "scoreboard.get", "scoreboard.set"
        ])
        self.assertEqual(
            completion('script_api("scoreboard.add", {"objective": "pyw_race", ', '')[2],
            ['"value": '],
        )
    def test_practice_accepts_input_in_the_editor(self):
        win=tk.Tk();win.withdraw();app=Editor(win, recovery_file=None)
        def until(predicate):
            deadline=time.monotonic()+5
            while time.monotonic()<deadline:
                win.update()
                if predicate():return
                time.sleep(.02)
            self.fail(app.py_log.get("1.0","end"))
        try:
            app.replace('name = input("名前: ")\nprint("Hello", name)\n',None)
            self.assertEqual(str(app.run_button.cget("state")),"disabled")
            with patch("editor.messagebox.askyesno",return_value=True):app.local_run()
            until(lambda:"名前: " in app.py_log.get("1.0","end"))
            app.py_input.insert(0,"QA");app.local_send()
            until(lambda:"Hello QA" in app.py_log.get("1.0","end") and "終了コード: 0" in app.py_log.get("1.0","end"))
            self.assertIsNone(app.bridge)
        finally:
            app.code.edit_modified(False)
            app.close()

    def test_connection_wait_blocks_run_but_allows_cancel(self):
        win=tk.Tk();win.withdraw();app=Editor(win, recovery_file=None)
        try:
            app.refresh("handshake")
            self.assertEqual(str(app.connect.cget("text")),"切断")
            app.queue.put(("game",None,{"event":"waiting","reason":"unresponsive"}))
            app.root.after_cancel(app.poll_job);app.poll()
            self.assertIn("再開",app.status.get())
            self.assertEqual(str(app.run_button.cget("state")),"disabled")
            self.assertEqual(str(app.start_button.cget("state")),"disabled")
            with patch.object(app,"bridge_write") as bridge_write:
                app.pair()
                bridge_write.assert_called_once_with("disconnect")
                self.assertEqual(app.state,"disconnecting")
                app.queue.put(("game",None,{"event":"ready","restored":True}))
                app.queue.put(("game",None,{"event":"idle"}))
                app.root.after_cancel(app.poll_job);app.poll()
                self.assertEqual(app.state,"idle")
        finally:
            app.close()

    def test_restored_connection_reenables_run_without_starting_code(self):
        win=tk.Tk();win.withdraw();app=Editor(win, recovery_file=None)
        try:
            for message in ({"event":"handshake"},{"event":"waiting","reason":"operation"},
                            {"event":"ready","restored":True,"packVersion":"0.4.4"}):
                app.queue.put(("game",None,message))
            with patch.object(app,"bridge_write") as bridge_write:
                app.root.after_cancel(app.poll_job);app.poll()
                bridge_write.assert_not_called()
            self.assertEqual(str(app.run_button.cget("state")),"normal")
            self.assertEqual(str(app.start_button.cget("state")),"disabled")
            self.assertIn("再接続せずに復帰",app.game_log.get("1.0","end"))
        finally:
            app.close()

    def test_stop_can_be_requested_while_waiting_without_reconnecting(self):
        win=tk.Tk();win.withdraw();app=Editor(win, recovery_file=None)
        try:
            app.queue.put(("game",None,{"event":"waiting","reason":"unresponsive","canStop":True}))
            app.root.after_cancel(app.poll_job);app.poll()
            self.assertEqual(str(app.stop_button.cget("state")),"normal")
            self.assertEqual(str(app.run_button.cget("state")),"disabled")
            with patch.object(app,"bridge",True), patch.object(app,"bridge_write") as bridge_write:
                app.game_stop()
                bridge_write.assert_called_once_with("stop")
            self.assertEqual(app.state,"stopping")
            app.queue.put(("game",None,{"event":"waiting","reason":"operation"}))
            app.root.after_cancel(app.poll_job);app.poll()
            self.assertEqual(str(app.stop_button.cget("state")),"disabled")
            app.queue.put(("game",None,{"event":"ready","restored":True,"stopped":True}))
            app.root.after_cancel(app.poll_job);app.poll()
            self.assertIn("停止済み",app.status.get())
            self.assertEqual(str(app.run_button.cget("state")),"normal")
        finally:
            app.close()

    def test_game_phase_is_independent_of_trace_and_completion_preserves_connection(self):
        win=tk.Tk();win.withdraw();app=Editor(win, recovery_file=None)
        try:
            app.trace_enabled.set(False)
            def inject(message):
                app.queue.put(("game",None,message))
                app.root.after_cancel(app.poll_job);app.poll()
            inject({"event":"running","reportsState":True})
            self.assertIn("確認中",app.status.get())
            for phase,label in (("running","実行中"),("waiting","待機中（wait）"),("listening","イベント待ち")):
                inject({"event":"run_state","state":phase})
                self.assertEqual(app.status.get(),label)
            inject({"event":"run_state","state":"complete"})
            self.assertEqual(app.status.get(),"完了・接続は維持")
            self.assertEqual(str(app.run_button.cget("state")),"normal")
            self.assertEqual(str(app.connect.cget("text")),"切断")
            inject({"event":"running","reportsState":True})
            inject({"event":"runtime_error","line":6,"reason":"0で割ることはできません。"})
            self.assertEqual(app.status.get(),"実行エラー（6行）")
            self.assertIn("0で割ることはできません。",app.game_log.get("1.0","end"))
        finally:
            app.close()

    def test_connected_qa_skips_without_a_live_idle_connection(self):
        win=tk.Tk();win.withdraw();app=Editor(win, recovery_file=None)
        try:
            with patch.object(app,"bridge_write") as send:
                app.start_connection_qa()
                for state in ("waiting","running","armed","starting"):
                    app.refresh(state)
                    app.start_connection_qa()
                send.assert_not_called()
            self.assertIsNone(app.connection_qa)
            self.assertIn("新規接続はしません",app.game_log.get("1.0","end"))
        finally:
            app.close()

    def test_connected_qa_runs_twenty_rounds_without_pairing_or_editing(self):
        import json
        from unittest.mock import Mock
        for version in ("0.4.6","0.4.7","1.0.0"):
            with self.subTest(version=version):
                win=tk.Tk();win.withdraw();app=Editor(win, recovery_file=None)
                try:
                    app.code.insert("1.0","# keep my edits")
                    app.trace_enabled.set(False)
                    app.connected_pack=version
                    app.refresh("ready")
                    fake=Mock()
                    fake.poll.return_value=None
                    with patch.object(app,"bridge",fake), patch.object(app,"bridge_write") as send:
                        app.start_connection_qa()
                        self.assertEqual(str(app.run_button.cget("state")),"disabled")
                        self.assertEqual(str(app.connect.cget("state")),"disabled")
                        payloads=[]
                        for i in range(20):
                            action, kwargs=send.call_args
                            self.assertEqual(action,("stage",))
                            payloads.append(kwargs["payload"])
                            app.qa_event({"event":"armed"})
                            send.assert_called_with("go")
                            app.qa_event({"event":"running"})
                            if version=="0.4.6":
                                app.qa_event({"event":"trace","line":3,"recent":True})
                                send.assert_called_with("go")
                                app.qa_event({"event":"trace","line":3,"recent":False})
                            else:
                                app.qa_event({"event":"run_state","state":"waiting"})
                            send.assert_called_with("stop")
                            app.qa_event({"event":"ready"}) # A generic Ready does not count as Stop.
                            self.assertEqual(app.connection_qa["n"],i+1)
                            app.qa_event({"event":"ready","stopped":True})
                        self.assertEqual(len(set(payloads)),20)
                        self.assertTrue(all(len(json.loads(x)["events"])==0 for x in payloads))
                        self.assertIsNone(app.connection_qa)
                        self.assertEqual(app.status.get(),"QA 合格：20/20（再接続なし）")
                        self.assertEqual(app.source(),"# keep my edits")
                        self.assertEqual(str(app.connect.cget("text")),"切断")
                        forbidden={"copy","disconnect","quit"}
                        self.assertFalse({c.args[0] for c in send.call_args_list} & forbidden)
                        if version=="0.4.6":
                            send.assert_called_with("trace_mode",enabled=False)
                finally:
                    app.code.edit_modified(False)
                    app.close()

    def test_connected_qa_stops_without_retrying_on_loss(self):
        from unittest.mock import Mock
        win=tk.Tk();win.withdraw();app=Editor(win, recovery_file=None)
        try:
            app.connected_pack="0.4.7"
            app.refresh("ready")
            fake=Mock()
            fake.poll.return_value=None
            with patch.object(app,"bridge",fake), patch.object(app,"bridge_write") as send:
                app.start_connection_qa()
                app.qa_event({"event":"waiting","canStop":True})
                send.assert_called_with("stop")
                app.qa_event({"event":"idle"})
                self.assertIsNone(app.connection_qa)
                self.assertEqual(app.state,"idle")
                self.assertEqual([c.args[0] for c in send.call_args_list],["stage","stop"])
        finally:
            app.close()

    def test_copy_never_sends_game_code(self):
        win=tk.Tk();win.withdraw();app=Editor(win, recovery_file=None)
        try:
            with patch.object(win,"clipboard_clear"),patch.object(win,"clipboard_append") as append:
                app.pair()
                deadline=time.monotonic()+5
                while not append.called and time.monotonic()<deadline:
                    win.update();time.sleep(.02)
                append.assert_called_once()
                self.assertTrue(append.call_args.args[0].startswith("/wsserver ws://127.0.0.1:"))
                self.assertEqual(app.state,"pair")
                self.assertEqual(str(app.run_button.cget("state")),"disabled")
        finally:
            app.close()


    def test_highlight_distinguishes_python_and_pyworld(self):
        win = tk.Tk()
        win.withdraw()
        app = Editor(win, recovery_file=None)
        try:
            code = 'def go():\n    run_command("say 😀", 12) # メモ\n    print(f"Hi {12}")\n'
            app.replace(code, None)
            for style, token in (
                ("keyword", "def"), ("definition", "go"), ("pyworld", "run_command"),
                ("number", "12"), ("comment", "# メモ"), ("builtin", "print"),
            ):
                ranges = app.code.tag_ranges("syntax_" + style)
                values = [app.code.get(a, b) for a, b in zip(ranges[::2], ranges[1::2])]
                self.assertIn(token, values, (style, values))
            self.assertEqual(app.source(), code)
            self.assertFalse(app.code.edit_modified())
            app.code.insert("end-1c", "if True:\\n    print(99)".replace("\\n", "\n"))
            app.highlight_code()
            ranges = app.code.tag_ranges("syntax_number")
            self.assertEqual(app.code.get(*ranges[-2:]), "99")
            self.assertTrue(app.code.edit_modified())
        finally:
            app.code.edit_modified(False)
            app.close()

    def test_completion_keyboard_replaces_word_and_is_undoable(self):
        win = tk.Tk()
        win.withdraw()
        app = Editor(win, recovery_file=None)
        try:
            app.replace("run_comgarbage()\n", None)
            app.code.mark_set("insert", "1.7")
            with patch.object(app.code, "bbox", return_value=(20, 10, 6, 20)):
                app.show_completion()
            self.assertEqual(app.suggestions.get(0), "run_command")
            self.assertEqual(app.accept_completion(), "break")
            self.assertEqual(app.source(), "run_command()\n")
            app.code.edit_undo()
            self.assertEqual(app.source(), "run_comgarbage()\n")
            self.assertIsNone(app.accept_completion())
        finally:
            app.code.edit_modified(False)
            app.close()

    def test_completion_ignores_strings_comments_and_attributes(self):
        win = tk.Tk()
        win.withdraw()
        app = Editor(win, recovery_file=None)
        try:
            for snippet, caret in (
                ('"run_co"', "1.7"), ("# run_co", "1.8"), ("thing.run_co", "1.12"),
            ):
                app.replace(snippet, None)
                app.code.mark_set("insert", caret)
                with patch.object(app.code, "bbox", return_value=(20, 10, 6, 20)):
                    app.show_completion(explicit=True)
                self.assertIsNone(app.completion, snippet)
        finally:
            app.code.edit_modified(False)
            app.close()


    def test_argument_help_search_and_error_navigation(self):
        win = tk.Tk()
        win.withdraw()
        app = Editor(win, recovery_file=None)
        try:
            app.replace('build_shape("box", ', None)
            app.code.mark_set("insert", "end-1c")
            app.update_signature()
            self.assertIn("replace=False", app.signature.get())
            app.ref_query.set("ブロック 一括")
            self.assertIn("fill_blocks", app.ref_matches)
            app.ref_query.set("/weather")
            self.assertEqual(app.ref_matches, ["/weather"])
            app.replace("", None)
            app.insert_reference()
            self.assertEqual(app.source(), 'run_command("/weather")')
            app.code.edit_modified(False)
            app.replace("x = 0\nif:\n", None)
            with patch("editor.messagebox.showerror"):
                app.syntax()
            self.assertEqual(app.code.index("insert").split(".")[0], "2")
            self.assertEqual(str(app.code.tag_ranges("diagnostic")[0]), "2.0")
        finally:
            app.code.edit_modified(False)
            app.close()


    def test_documents_menu_opens_guide_and_reuses_read_only_reference(self):
        win = tk.Tk()
        win.withdraw()
        app = Editor(win, recovery_file=None)
        try:
            with patch("editor.os.startfile") as open_file:
                app.document_menu.invoke(0)
                self.assertEqual(open_file.call_args.args[0].name, "USER_GUIDE.html")
                app.document_menu.invoke(4)
                open_file.assert_called_with("shell:Personal")
            with patch("editor.os.startfile") as open_file:
                app.document_menu.invoke(1)
                self.assertEqual(open_file.call_args.args[0].name, "API_REFERENCE.html")
            app.document_menu.invoke(2)
            reader = app.document_view
            self.assertEqual(str(app.document_text.cget("state")), "disabled")
            app.document_menu.invoke(2)
            self.assertIs(app.document_view, reader)
            self.assertIn("50操作", app.document_text.get("1.0", "end"))
        finally:
            app.close()



    def test_editor_gutter_tracks_scroll_cursor_and_theme(self):
        win = tk.Tk()
        win.withdraw()
        win.attributes("-alpha", 0)
        app = Editor(win, recovery_file=None)
        try:
            app.replace("\n".join(f"line {n}" for n in range(1, 178)), None)
            win.deiconify()
            win.update()
            app.code.mark_set("insert", "80.3")
            app.code.see("80.3")
            win.update()
            app.refresh_editor_position()
            self.assertEqual(app.cursor_status.get(), "行 80  列 4")
            self.assertEqual(str(app.code.tag_ranges("current_row")[0]), "80.0")
            labels = [app.gutter.itemcget(item, "text") for item in app.gutter.find_all()]
            self.assertIn("80", labels)
            self.assertNotIn("1", labels)
            app.dark_mode.set(True)
            app.apply_editor_theme()
            self.assertEqual(app.code.cget("foreground"), THEMES["dark"]["text"])
            app.dark_mode.set(False)
            app.apply_editor_theme()
            self.assertEqual(app.code.cget("foreground"), THEMES["light"]["text"])
        finally:
            app.close()

    def test_editor_find_wraps_and_handles_unicode_without_editing(self):
        win = tk.Tk()
        win.withdraw()
        app = Editor(win, recovery_file=None)
        try:
            text = "😀雪 snow\nSNOW\n雪"
            app.replace(text, None)
            app.code.mark_set("insert", "1.0")
            app.open_find()
            app.find_query.set("snow")
            self.assertEqual(len(app.find_hits), 2)
            app.find_step(1)
            self.assertEqual(app.code.get(*app.code.tag_ranges("search_current")), "snow")
            app.find_step(1)
            self.assertEqual(app.code.get(*app.code.tag_ranges("search_current")), "SNOW")
            app.find_step(1)
            self.assertEqual(app.code.get(*app.code.tag_ranges("search_current")), "snow")
            app.close_find()
            self.assertFalse(app.code.tag_ranges("search_result"))
            self.assertFalse(app.code.edit_modified())
            self.assertEqual(app.source(), text)
        finally:
            app.close()

    def test_editor_standard_indentation_and_gutter_do_not_change_existing_code(self):
        win = tk.Tk()
        win.withdraw()
        app = Editor(win, recovery_file=None)
        try:
            app.replace("if ready:  # comment", None)
            app.code.mark_set("insert", "end-1c")
            app.editor_newline()
            self.assertEqual(app.source(), "if ready:  # comment\n    ")
            app.editor_indent()
            self.assertTrue(app.source().endswith("\n        "))
            app.editor_outdent()
            self.assertTrue(app.source().endswith("\n    "))
            app.code.edit_modified(False)
            app.replace('message = "not a block:"', None)
            app.code.mark_set("insert", "end-1c")
            app.editor_newline()
            self.assertTrue(app.source().endswith("\n"))
            app.code.edit_modified(False)
            app.replace("a = 1\nb = 2", None)
            app.code.tag_add("sel", "1.0", "2.end")
            app.editor_indent()
            self.assertEqual(app.source(), "    a = 1\n    b = 2")
            app.editor_outdent()
            self.assertEqual(app.source(), "a = 1\nb = 2")
        finally:
            app.code.edit_modified(False)
            app.close()



    def test_tabs_keep_source_undo_and_recovery_never_overwrites_original(self):
        with tempfile.TemporaryDirectory() as folder:
            home = Path(folder)
            original = home / "lesson.py"
            recovery = home / "drafts.json"
            original.write_text("x = 1\n", encoding="utf-8")
            win = tk.Tk()
            win.withdraw()
            app = Editor(win, recovery_file=recovery)
            buf = app.new_tab("x = 1\n", original)
            app.code.insert("end-1c", "x += 2\n")
            sample = app.new_tab("print(7)\n", label="sample.py")
            self.assertEqual(app.source(),"print(7)\n")
            app.switch_tab(buf)
            self.assertEqual(app.source(),"x = 1\nx += 2\n")
            self.assertTrue(app.code.edit_modified())
            app.code.edit_undo()
            self.assertEqual(app.source(),"x = 1\n")
            app.code.edit_redo()
            app.update_recovery()
            self.assertTrue(recovery.is_file())
            self.assertEqual(original.read_text(encoding="utf-8"),"x = 1\n")
            # Mimic a crash by closing Tk without the normal close/clear routine.
            app.session.cleanup()
            for handle in (app.poll_job,app.highlight_job,app.recovery_job,app.editor_update_job):
                if handle is not None:
                    win.after_cancel(handle)
            win.destroy()

            win = tk.Tk()
            win.withdraw()
            app = Editor(win,recovery_file=recovery)
            try:
                self.assertIn("復元", app.active_buffer["label"])
                self.assertIsNone(app.file)
                self.assertTrue(app.code.edit_modified())
                self.assertEqual(app.source(),"x = 1\nx += 2\n")
                self.assertEqual(original.read_text(encoding="utf-8"),"x = 1\n")
            finally:
                app.code.edit_modified(False)
                app.close()

    def test_problems_distinguish_language_and_jump_to_original_tab(self):
        win = tk.Tk()
        win.withdraw()
        app = Editor(win,recovery_file=None)
        try:
            first = app.active_buffer
            app.replace("x = 1\nif:\n",None)
            app.syntax()
            row = app.problem_rows[-1]
            self.assertEqual((row["kind"],row["line"]),("Python構文",2))
            other = app.new_tab("import os\n")
            app.syntax()
            self.assertTrue(app.problem_status.get().startswith("Pythonの構文チェックに合格"))
            app.validate_game_button()
            row = app.problem_rows[-1]
            self.assertEqual((row["kind"],row["line"]),("マイクラ実行用",1))
            app.problem_view.selection_set("0")
            self.assertEqual(app.jump_problem(),"break")
            self.assertIs(app.active_buffer,first)
            self.assertEqual(app.code.index("insert").split(".")[0],"2")
            self.assertIsNot(app.active_buffer,other)
        finally:
            for buf in app.buffers:buf["text"].edit_modified(False)
            app.close()

    def test_context_completion_and_reference_anchor(self):
        win = tk.Tk()
        win.withdraw()
        app = Editor(win,recovery_file=None)
        try:
            app.replace('script_api("entity.tele")',None)
            app.code.mark_set("insert","1.23")
            with patch.object(app.code,"bbox",return_value=(20,10,6,20)):
                app.show_completion()
            self.assertEqual(app.suggestions.get(0),"entity.teleport")
            self.assertEqual(app.accept_completion(),"break")
            self.assertEqual(app.source(),'script_api("entity.teleport")')
            app.code.edit_modified(False)
            app.replace('script_api("entity.teleport", {\n    "pos"\n})',None)
            app.code.mark_set("insert","2.8")
            with patch.object(app.code,"bbox",return_value=(20,10,6,20)):
                app.show_completion()
            self.assertEqual(app.suggestions.get(0),'"position": ')
            self.assertEqual(app.accept_completion(),"break")
            self.assertIn('"position": ',app.source())
            app.code.mark_set("insert","1.17")
            with patch("editor.webbrowser.open",return_value=True) as opening:
                app.open_context_reference()
            self.assertTrue(opening.call_args.args[0].endswith("API_REFERENCE.html#api-entity.teleport"))
        finally:
            app.code.edit_modified(False)
            app.close()



    def test_script_api_completion_ignores_comments_and_duplicate_keys(self):
        from editor_context import completion
        win = tk.Tk()
        win.withdraw()
        app = Editor(win,recovery_file=None)
        try:
            app.replace('# script_api("entity.tele',None)
            app.code.mark_set("insert","end-1c")
            with patch.object(app.code,"bbox",return_value=(20,10,6,20)):
                app.show_completion(explicit=True)
            self.assertIsNone(app.completion)
            x=completion('script_api("entity.teleport", {"position": [0,0,0], ', "})")
            self.assertNotIn('"position": ',x[2])
            self.assertIn('"coordinates": ',x[2])
            self.assertIsNone(completion('script_api("entity.teleport", {"position": [0,', ']})'))
        finally:
            app.close()

    @unittest.skipUnless(sys.platform == "win32", "Windows file lock")
    def test_second_instance_cannot_replace_active_drafts(self):
        import subprocess
        from editor_workspace import own_recovery
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "drafts.json"
            with own_recovery(path) as first:
                self.assertIs(first,True)
                proc=subprocess.run(
                    [sys.executable,"-B","-c",
                     "from editor_workspace import own_recovery; from pathlib import Path; import sys\n"
                     "with own_recovery(Path(sys.argv[1])) as lease: print(lease)",str(path)],
                    capture_output=True,text=True,timeout=4)
                self.assertEqual(proc.stdout.strip(),"False",proc.stderr)
            with own_recovery(path) as reopened:
                self.assertIs(reopened,True)


if __name__=="__main__":
    unittest.main(verbosity=2)
