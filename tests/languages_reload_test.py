"""Apply only language settings and keep buffers, selections and undo intact."""

from pathlib import Path
import tempfile
import unittest

from terminal_test import Editor


class LanguageReloadTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="rk-languages-")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.settings = self.root / "config/red-k1/config.toml"
        self.settings.parent.mkdir(parents=True)

    def start(self, name, *flags):
        editor = Editor(self.root, ["-c", "lsp.enabled=false", *flags, name])
        self.addCleanup(editor.close)
        editor.sees("NORMAL")
        return editor

    def test_shebang_controls_unsaved_source_and_invalid_reload_is_atomic(self):
        path = self.root / "script"
        path.write_bytes(b"first\n")
        ed = self.start("script")
        ed.send("O#!/bin/custom")
        ed.sees("#!/bin/custom")
        ed.send("\x1b")
        ed.sees("NORMAL")
        rule = "[languages.custom]\nshebangs=['custom']\ncomment='# %s'\nindent_width=2\n"
        self.settings.write_text(rule)
        ed.send(":languages reload\r")
        ed.sees("reloaded 1 configured language")
        ed.wait(lambda: "custom" in ed.lines[25])
        self.settings.write_text("not valid [[\n")
        ed.send(":languages reload\r")
        ed.sees("Language reload failed")
        ed.send("jgcc")
        ed.sees("# first")
        ed.send("u")
        self.settings.write_text(rule.replace("['custom']", "['other']"))
        ed.send(":languages reload\r")
        ed.sees("reloaded 1 configured language")
        self.assertNotIn("custom", ed.lines[25])
        ed.sees("#!/bin/custom")
        ed.quit()
        self.assertEqual(path.read_bytes(), b"first\n")

    def test_explicit_file_and_cli_flags_win_across_reloads(self):
        config = self.root / "custom.toml"
        config.write_text("[languages.rust]\nshiftwidth=2\n")
        path = self.root / "main.rs"
        path.write_text("fn old() {}\n")
        ed = self.start(path.name, "--config-file", str(config), "-c", "languages.rust.shiftwidth=3")
        config.write_text(
            'theme="red-light.json"\nline_numbers=false\n[languages.rust]\nshiftwidth=6\ncomment="-- %s"\n'
        )
        for _ in range(4):
            ed.send(":languages reload\r")
            ed.sees("reloaded 1 configured language")
            ed.send(">>")
            # The guide occupies the first of the three indentation cells.
            ed.sees("1 │  fn old")
            ed.send("u")
        ed.send("gcc")
        ed.sees("-- fn old")
        ed.send("oextra")
        ed.sees("-- extra")
        ed.send("\x1b")
        ed.quit()
        self.assertEqual(path.read_text(), "fn old() {}\n")

    def test_wrapping_comment_ranges_preserve_tabs_blank_lines_and_crlf(self):
        path = self.root / "doc.html"
        original = b"\talpha\r\n\t\tbeta\r\n\r\n\tgamma"
        path.write_bytes(original)
        ed = self.start(path.name)
        ed.send("4gcc")
        ed.sees("<!-- alpha -->")
        ed.sees("<!--    beta -->")
        ed.sees("<!---->")
        ed.send(":w!\r")
        ed.saved(path)
        self.assertEqual(
            path.read_bytes(),
            b"\t<!-- alpha -->\r\n\t<!-- \tbeta -->\r\n\t<!---->\r\n\t<!-- gamma -->",
        )
        ed.send("4gcc")
        ed.wait(lambda: "<!--" not in ed.screen)
        ed.quit(":wq\r")
        self.assertEqual(path.read_bytes(), original)

    def test_reload_drops_removed_rules_and_preserves_explicit_syntax(self):
        path = self.root / "settings.other"
        path.write_text("line\n")
        self.settings.write_text("[languages.first]\nextensions=['other']\ncomment='-- %s'\n")
        ed = self.start(path.name)
        ed.wait(lambda: "first" in ed.lines[25])
        ed.send(":syntax rust\r")
        ed.sees("syntax: rust")
        self.settings.write_text("[languages.second]\nextensions=['other']\ncomment='* %s *'\n")
        ed.send(":languages reload\r")
        ed.sees("reloaded 1 configured language")
        self.assertIn("rust", ed.lines[25])
        ed.send(":syntax auto\r")
        ed.wait(lambda: "second" in ed.lines[25])
        ed.send("gcc")
        ed.sees("* line *")
        ed.send("u")
        self.settings.write_text("")
        ed.send(":languages reload\r")
        ed.sees("reloaded 0 configured languages")
        self.assertNotIn("second", ed.lines[25])
        ed.quit()
