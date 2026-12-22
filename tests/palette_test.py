"""Check visible choices, retained queries and the actions actually dispatched."""

import json
from pathlib import Path
import tempfile
import unittest

from terminal_test import Editor


class PaletteTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="red-discovery-")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.home = self.root / "config/red-k1"
        self.home.mkdir(parents=True)
        self.source = self.root / "first.txt"
        self.source.write_text("unchanged on disk\n")
        (self.root / "second.txt").write_text("a second document\n")

    def start(self, config=""):
        (self.home / "config.toml").write_text(config)
        editor = Editor(self.root, ["first.txt"])
        self.addCleanup(editor.close)
        editor.sees("unchanged on disk")
        return editor

    def history(self):
        data = json.loads((self.home / "preferences.json").read_text())
        return data.get("picker_history", {})

    def test_palette_matches_aliases_colon_and_dispatches_the_exact_item(self):
        e = self.start("wrap=false\nk1_set_options=true\n")
        e.send(" ?wrap")
        e.sees("Toggle line wrapping")
        self.assertIn("g W", e.screen)
        e.send("\r")
        e.send(":set wrap?\r")
        e.sees("wrap=true")
        self.assertEqual(self.history()["command-palette"], ["wrap"])
        e.send(" ?first launch")
        e.sees("Welcome to Red")
        e.send("\r")
        e.sees("WELCOME TO RED")
        e.send("q")
        e.send("iunsaved ")
        e.send("\x1b")
        e.send(" ?:w")
        e.sees("Save")
        self.assertEqual(self.source.read_text(), "unchanged on disk\n")
        e.send("\r")
        e.wait(lambda: self.source.read_text() == "unsaved unchanged on disk\n")
        e.quit()

    def test_effective_shortcut_replaces_the_default_and_finds_its_command(self):
        e = self.start('[keys.normal]\n"Ctrl-p"="Undo"\n"F6"="FilePicker"\n')
        e.send(" ?Ctrl-p")
        e.sees("Undo")
        self.assertNotIn("Find Files", e.screen)
        e.send("\x1b")
        e.send(" ?:welcome")
        e.sees("Welcome to Red")
        e.send("\x1b")
        self.assertEqual(self.history(), {})
        e.quit()

    def test_picker_navigation_restores_the_unsubmitted_query_in_each_namespace(self):
        e = self.start()
        e.send(" ?wrap\r")
        e.send("\x10second.txt")
        e.sees("a second document")  # the preview requires a populated hit list
        e.send("\r")
        e.wait(lambda: "Find Files" not in e.screen and "a second document" in e.screen)
        self.assertEqual(self.history(), {"command-palette": ["wrap"], "find_files": ["second.txt"]})
        for trigger, previous in ((" ?", "wrap"), ("\x10", "second.txt")):
            e.send(trigger + "draft")
            e.sees("› draft")
            e.send("\x1b[104;5u")
            e.sees("› " + previous)
            e.send("\x0c")
            e.sees("› draft")
            e.send("\x1b")
            e.wait(lambda: "› draft" not in e.screen)
        e.quit()

    def test_help_above_picker_and_insertion_preserves_the_underlying_draft(self):
        e = self.start()
        e.send(" ?wrap")
        e.sees("Toggle line wrapping")
        e.send("\x1bOP")
        e.sees("Keyboard shortcuts")
        e.sees("Previous query")
        e.send("\t")
        e.sees("[All Red keys]")
        e.send("/undo")
        e.sees("Undo")
        e.send("\x1b")
        e.sees("Find an action")
        e.send("\x1b")
        e.sees("› wrap")
        e.send("\x1b")
        e.send("iDraft")
        e.send("\x1b/")
        e.sees("Editor · Insert")
        e.send("/completion")
        e.sees("Ctrl-Space")
        e.send("\x1bOP")
        e.sees("INSERT")
        e.send("!")
        e.send("\x1b")
        e.quit(":wq\r")
        self.assertEqual(self.source.read_text(), "Draft!unchanged on disk\n")

    def test_context_shortcut_activation_and_search_are_separate(self):
        e = self.start('[keys.normal]\n"F6"="Save"\n')
        e.send("iwrite ")
        e.send("\x1b")
        e.send(":keys\r")
        e.sees("Keyboard shortcuts")
        e.send("/F6")
        e.sees("Save")
        e.send("\r")
        e.sees("Keyboard shortcuts")
        self.assertEqual(self.source.read_text(), "unchanged on disk\n")
        e.send("\r")
        e.wait(lambda: self.source.read_text() == "write unchanged on disk\n")
        self.assertNotIn("Keyboard shortcuts", e.screen)
        e.quit()
