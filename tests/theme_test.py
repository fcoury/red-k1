"""Theme previews, terminal notifications and saved preferences in actual PTYs."""

from pathlib import Path
import tempfile
import unittest

from terminal_test import Editor, existing_user


LIGHT = b"\x1b[?997;2n"
DARK = b"\x1b[?997;1n"
PAPER = b"250;248;247"
NIGHT = b"16;16;20"


class ThemeTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="theme-test-")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        existing_user(self.root)
        self.settings = self.root / "config/red-k1/config.toml"
        self.source = self.root / "notes.txt"
        self.source.write_text("untouched\n")

    def start(self, *args):
        e = Editor(self.root, list(args or ["notes.txt"]))
        self.addCleanup(e.close)
        e.sees("untouched")
        return e

    def color(self, editor, key, code):
        editor.raw = b""
        editor.send(key)
        editor.wait(lambda: code in editor.raw)

    def test_subscribe_query_switch_and_restore_terminal(self):
        cfg = (
            '[appearance]\nmode = "terminal"\n'
            'light_theme = "red-light.json"\ndark_theme = "red.json"\n'
        )
        self.settings.write_text(cfg)
        e = self.start()
        self.assertIn(b"\x1b[?2031h", e.raw)
        self.assertIn(b"\x1b[?996n", e.raw)
        self.assertIn(NIGHT, e.raw)
        self.color(e, LIGHT, PAPER)
        self.color(e, DARK, NIGHT)
        e.raw = b""
        e.send(b"\x1b[I")
        e.wait(lambda: b"\x1b[?996n" in e.raw)
        e.quit()
        self.assertIn(b"\x1b[?2031l", e.raw)
        self.assertEqual(self.settings.read_text(), cfg)
        self.assertEqual(self.source.read_text(), "untouched\n")

    def test_fixed_theme_ignores_reports_and_keeps_dirty_text(self):
        e = self.start()
        e.send("iX")
        e.send(LIGHT + b"Y")
        e.sees("XYuntouched")
        self.assertNotIn(PAPER, e.raw)
        self.assertFalse(self.settings.exists())
        e.send("\x1b")
        e.quit(":wq\r")
        self.assertEqual(self.source.read_bytes(), b"XYuntouched\n")
