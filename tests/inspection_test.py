"""Interactive, non-destructive inspection of edits and on-disk data."""

from pathlib import Path
import tempfile
import unittest

from terminal_test import Editor


class InspectionTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="red-inspection-")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.file = self.root / "example.txt"
        self.file.write_text("untouched\n")

    def start(self, *args):
        e = Editor(self.root, list(args or ("example.txt",)))
        self.addCleanup(e.close)
        e.sees("untouched")
        return e

    def test_register_notation_round_trips_and_undo_tree_shows_branches(self):
        e = self.start()
        e.send(":register A iλ<lt>ok<CR>雪<Esc>\r")
        e.send(":register a <Bogus>\r")
        e.sees("unsupported macro key notation <Bogus>")
        e.send(":registers\r")
        e.sees("a: iλ<lt>ok<CR>雪<Esc>")
        e.send(":SessionSave macros\r")
        e.quit()
        e = self.start("--session", "macros")
        e.send("@a")
        e.sees("λ<ok")
        e.sees("雪untouched")
        e.send("u")
        e.sees("untouched")
        self.assertNotIn("λ<ok", e.screen)
        e.send("iX")
        e.send("\x1b")
        e.send(":undotree\r")
        e.sees("Undo tree")
        e.sees("* vim edit User")
        self.assertGreaterEqual(e.screen.count("vim edit User"), 2)
        e.send("\x1b")
        e.sees("Xuntouched")
        e.quit()
        self.assertEqual(self.file.read_bytes(), b"untouched\n")

    def test_register_errors_and_truncated_notation(self):
        e = self.start()
        for command, why in [
            ("register a", "usage: register"),
            ("register . abc", "letter or digit"),
            ("register xx abc", "letter or digit"),
            ("register a <A->", "missing a key"),
            ("register a <C-ab>", "exactly one key"),
            ("register a iHELLO<Esc", "unterminated key"),
        ]:
            with self.subTest(command=command):
                e.send(f":{command}\r")
                e.sees(why)
        e.send(":registers\r")
        e.sees("no registers")
        e.quit()
