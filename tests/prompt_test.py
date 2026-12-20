"""Read the actual prompt, the submitted command and the persisted history."""

import json
from pathlib import Path
import tempfile
import unittest

from terminal_test import Editor


class PromptTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="red-prompts-")
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.preferences = self.home / "config/red-k1/preferences.json"
        self.file = self.home / "demo.txt"
        self.file.write_text("one touch\ntwo touch\n")

    def start(self):
        editor = Editor(self.home, ["demo.txt"])
        self.addCleanup(editor.close)
        editor.sees("one touch")
        return editor

    def data(self):
        return json.loads(self.preferences.read_text())

    def test_prefix_recall_restores_draft_caret_and_survives_exit(self):
        e = self.start()
        e.send(":set nornu\r")
        e.send(":set rnu\r")
        e.send(":set rnu\r")
        e.send(":set x")
        e.send("\x1b[D")
        e.send("\x1b[A")
        e.sees(":set rnu")
        e.send("\x1b[A")
        e.sees(":set nornu")
        e.send("\x1b[B\x1b[B")
        e.sees(":set x")
        e.send("λ")
        e.sees(":set λx")
        e.send("\x1b")
        e.quit()
        self.assertEqual(self.data()["command_history"], ["set nornu", "set rnu", "qa!"])
        e = self.start()
        e.send(":set n\x1b[A")
        e.sees(":set nornu")
        e.send("\r")
        self.assertEqual(self.data()["command_history"][-1], "set nornu")
        e.quit()

    def test_search_history_and_edited_recall(self):
        e = self.start()
        e.send("/touch\r")
        e.send("/two\r")
        e.send("?t\x1b[A")
        e.sees("?two")
        e.send("\x1b[A")
        e.sees("?touch")
        e.send("\x7f!")
        e.sees("?touc!")
        e.send("\x1b[B")
        e.sees("?touc!")
        e.send("\x1b")
        self.assertEqual(self.data()["search_history"], ["touch", "two"])
        e.quit()

    def test_ctrl_w_delete_and_first_line_paste_do_not_submit(self):
        e = self.start()
        e.send(":set αβ_1...   \x17")
        e.sees(":set αβ_1")
        e.send("\x17")
        e.send("\x1b[200~nornu\n:!touch ran\n\x1b[201~")
        e.sees(":set nornu")
        e.send("\x1b[3~")
        e.sees(":set norn")
        e.send("u\r")
        self.assertFalse((self.home / "ran").exists())
        self.assertEqual(self.data()["command_history"], ["set nornu"])
        self.assertEqual(self.file.read_bytes(), b"one touch\ntwo touch\n")
        e.quit()

    def test_completion_preserves_the_suffix_and_resets_after_edit(self):
        e = self.start()
        e.send(":set n/后")
        e.send("\x1b[D\x1b[D")
        e.send("\t")
        e.sees(":set norelativenumber/后")
        e.send("\t")
        e.sees(":set nornu/后")
        e.send("\x1b[Z")
        e.sees(":set norelativenumber/后")
        e.send("λ")
        e.sees(":set norelativenumberλ/后")
        e.send("\x1b")
        self.assertNotIn("command_history", self.data())
        e.quit()

    def test_helix_split_paths_complete_and_validate_before_open(self):
        (self.home / "second file").write_text("second\n")
        (self.home / "can't").write_text("third\n")
        e = Editor(self.home, ["-c", "editing_model=helix", "demo.txt"])
        self.addCleanup(e.close)
        e.sees("one touch")
        e.send(":hs 'second file' 'unterminated\r")
        e.sees("expected a filename after :hsplit")
        self.assertNotIn("second\n", e.screen)
        e.send(":hs 'can''t' 'sec")
        e.send("\t")
        e.sees(":hs 'can''t' 'second file'")
        self.assertEqual(self.file.read_bytes(), b"one touch\ntwo touch\n")
        e.send("\r")
        for row in ["one touch", "third", "second"]:
            e.sees(row)
        self.assertEqual(self.data()["command_history"][-1], "hs 'can''t' 'second file'")
        e.quit()
