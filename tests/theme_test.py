"""Theme previews, terminal notifications and saved preferences in actual PTYs."""

import json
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

    def test_filter_preview_cancel_save_and_restart(self):
        self.settings.write_text('theme = "red.json" # retained\nwrap = false\n')
        e = self.start()
        e.send(" t")
        e.sees("134 themes")
        self.color(e, "red-light", PAPER)
        self.assertIn("red.json", self.settings.read_text())
        self.color(e, "\x1b", NIGHT)
        self.assertEqual(self.settings.read_text(), 'theme = "red.json" # retained\nwrap = false\n')
        e.send(":ThemeBrowser\r")
        e.sees("134 themes")
        self.color(e, "red-light", PAPER)
        e.send("\r")
        e.sees("NORMAL")
        e.quit()
        self.assertEqual(self.settings.read_text(), 'theme = "red-light.json" # retained\nwrap = false\n')
        e = self.start()
        self.assertIn(PAPER, e.raw)
        e.quit()

    def test_toggle_light_dark_clamps_slots_and_defers_reports_during_preview(self):
        e = self.start()
        e.send(" t\x14")
        e.sees("Light/dark themes")
        e.sees("[ ] Enable automatic switching")
        self.assertFalse(self.settings.exists())
        e.send(" ")
        e.sees("[x] Enable automatic switching")
        expected = (
            '[appearance]\nmode = "terminal"\nlight_theme = "red-light.json"\n'
            'dark_theme = "red.json"\n'
        )
        self.assertEqual(self.settings.read_text(), expected)
        e.send("\x1b[B\r")
        e.sees("Editing Light")
        e.sees("19 themes")
        e.send("gruvbox")
        e.sees("No matches · Ctrl+r shows all")
        self.color(e, "\x12", b"40;40;40")
        e.sees("134 themes")
        e.send("\t")
        e.sees("Editing Dark")
        e.sees("gruvbox")
        e.raw = b""
        e.send(LIGHT)
        self.assertNotIn(PAPER, e.raw)
        self.color(e, "\r", PAPER)
        e.sees("Light/dark themes")
        e.sees("Terminal: Light")
        self.assertEqual(self.settings.read_text(), expected.replace('"red.json"', '"gruvbox.json"'))
        self.color(e, DARK, b"40;40;40")
        e.sees("Terminal: Dark")
        e.send(" ")
        e.sees("[ ] Enable automatic switching")
        e.send("\x1b")
        e.sees("134 themes")
        e.send("\x1b")
        e.quit()
        data = self.settings.read_text()
        self.assertTrue(data.startswith('theme = "gruvbox.json"'))
        self.assertIn('mode = "fixed"', data)

    def test_bad_theme_and_bad_config_preserve_working_theme(self):
        themes = self.settings.parent / "themes"
        themes.mkdir()
        (themes / "broken.json").write_text("{garbage")
        self.settings.write_text('theme = "red.json"\n')
        e = self.start()
        e.send(" tbroken", frame=False)
        e.sees("invalid theme JSON")
        e.send("\x1b", frame=False)
        e.wait(lambda: "Themes" not in e.screen and "invalid theme JSON" not in e.screen)
        # A malformed config at startup disables plugins. Corrupt the
        # file after activation to test a rejected save from a live picker.
        self.settings.write_text("invalid=[")
        e.send(" t", frame=False)
        e.sees("135 themes")
        self.color(e, "red-light", PAPER)
        self.color(e, "\r", NIGHT)
        e.sees("Theme selection")
        self.assertEqual(self.settings.read_text(), "invalid=[")
        e.send("\x1b")
        e.quit()

    def test_extra_theme_commands_are_opt_in(self):
        e = self.start("-c", "k1_theme_commands=true", "notes.txt")
        self.color(e, ":theme red-light.json\r", PAPER)
        self.color(e, ":colorscheme red.json\r", NIGHT)
        e.send(":themes\r", frame=False)
        e.sees("134 themes")
        e.send("\x1b", frame=False)
        e.wait(lambda: "134 themes" not in e.screen)
        e.quit()

    def test_cancel_after_file_removal_restores_the_actual_palette(self):
        themes = self.settings.parent / "themes"
        themes.mkdir()
        path = themes / "custom.json"
        path.write_text(json.dumps({
            "name": "Current",
            "type": "light",
            "colors": {"editor.background": "#131724"},
            "tokenColors": [],
        }))
        self.settings.write_text('theme = "custom.json"\n')
        e = self.start()
        self.assertIn(b"19;23;36", e.raw)
        e.send(" t")
        e.sees("135 themes")
        self.color(e, "red-light", PAPER)
        path.unlink()
        self.color(e, "\x1b", b"19;23;36")
        self.assertEqual(self.settings.read_text(), 'theme = "custom.json"\n')
        e.quit()
