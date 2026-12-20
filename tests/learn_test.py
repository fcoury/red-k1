"""Exercise real lesson effects with a project separate from the temporary note."""

import json
from pathlib import Path
import tempfile
import unittest

from terminal_test import Editor


class LearnTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="red-course-")
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name).resolve()
        self.project = root / "project"
        self.project.mkdir()
        self.scratch = root / "scratch"
        self.scratch.mkdir()
        self.prefs = self.project / "config/red-k1/preferences.json"
        self.source = self.project / "source.txt"
        self.source.write_text("keep this file\n")

    def start(self):
        editor = Editor(self.project, ["source.txt"], {"TMPDIR": str(self.scratch)})
        self.addCleanup(editor.close)
        editor.sees("keep this file")
        return editor

    def finished(self):
        return json.loads(self.prefs.read_text()).get("learn_completed_lessons", [])

    def test_complete_all_checkpoints_and_restore_an_unsaved_split(self):
        e = self.start()
        e.send("iabc")
        e.send("\x1b")
        e.send(":vsplit\r")
        e.send(":learn\r")
        e.sees("What would you like to do?")
        e.send("2")
        e.sees("Build with AI")
        e.send("1\r")
        e.sees("Find your footing")
        e.send(":learn next\r")
        e.sees("finish this checkpoint first")
        e.send("iZ")
        e.send("\x1b")
        e.send("u")
        e.sees("Your original text is restored")
        self.assertEqual(len(self.finished()), 1)
        e.send(":learn next\r")
        e.sees("Edit with confidence")
        e.send("$x")
        e.sees("bring the extra semicolon back")
        self.assertEqual(len(self.finished()), 1)
        e.send("u\x12")
        e.sees("extra semicolon is gone")
        self.assertEqual(len(self.finished()), 2)
        e.send(":tutorial next\r")
        e.sees("Find a command")
        e.send(":commands\r")
        e.sees("Toggle line wrapping")
        e.send("toggle line wrap\r")
        e.sees("explore the keyboard shortcuts")
        e.send("\x1bOP")
        e.sees("Keyboard shortcuts")
        e.send("\x1b")
        self.assertEqual(len(self.finished()), 3)
        e.send(":learn next\r")
        e.sees("Save a practice file")
        e.send("A first")
        e.send("\x1b")
        e.send(":w\r")
        e.sees("first version is on disk")
        note, = self.scratch.glob("red-learn-*/practice.txt")
        self.assertEqual(note.read_bytes(), b"Today I learned: first\n")
        self.assertEqual(len(self.finished()), 3)
        e.send("A second")
        e.send("\x1b")
        e.send(":w\r")
        e.sees("Essentials complete!")
        self.assertEqual(note.read_bytes(), b"Today I learned: first second\n")
        self.assertEqual(len(self.finished()), 4)
        e.send(":learn next\r")
        e.sees("What would you like to do?")
        self.assertFalse(note.parent.exists())
        e.send("q")
        self.assertEqual(e.screen.count("abckeep this file"), 2)
        e.quit()
        self.assertEqual(self.source.read_text(), "keep this file\n")

    def test_reject_paths_and_replaced_practice_file(self):
        e = self.start()
        e.send(":tutorial essentials 4\r")
        e.sees("Save a practice file")
        e.send("iNEW")
        e.send("\x1b")
        e.send(":w! source.txt\r")
        e.sees("only save the disposable practice file")
        folder, = self.scratch.glob("red-learn-*")
        path = folder / "practice.txt"
        self.assertFalse(path.exists())
        path.symlink_to(self.source)
        e.send(":w\r")
        e.sees("Refusing to replace")
        self.assertTrue(path.is_symlink())
        e.send(":learn quit\r")
        e.sees("keep this file")
        e.quit()
        self.assertEqual(self.source.read_bytes(), b"keep this file\n")
        self.assertEqual(self.finished(), [])

    def test_restart_and_resume_completed_lessons_across_processes(self):
        e = self.start()
        e.send(":learn essentials\r")
        e.send("iNEW")
        e.send("\x1b")
        e.send(":learn restart\r")
        self.assertNotIn("NEW", e.screen)
        e.send("iX")
        e.send("\x1b")
        e.send("u")
        e.send(":learn quit\r")
        e.quit()
        e = self.start()
        e.send(":learn\r")
        e.resize(53, 18)
        e.sees("Enter Choose")
        e.send("\r")
        e.sees("YOUR PATH")
        e.send("\r")
        e.sees("Edit with confidence")
        e.resize(130, 32)
        e.sees("Find the extra semicolon")
        e.send(":learn exit\r")
        e.quit()
        self.assertEqual(len(self.finished()), 1)

    def test_stale_file_is_not_overwritten_or_removed(self):
        e = self.start()
        e.send(":learn essentials 4\r")
        e.send("iNEW")
        e.send("\x1b")
        e.send(":w\r")
        file, = self.scratch.glob("red-learn-*/practice.txt")
        file.write_text("independent writer")
        e.send("iMORE")
        e.send("\x1b")
        e.send(":w\r")
        e.sees("Practice file changed on disk")
        e.send(":learn quit\r")
        self.assertEqual(file.read_text(), "independent writer")
        self.assertEqual(self.finished(), [])
        e.quit()
