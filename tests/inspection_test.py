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

    def conflict(self):
        editor = self.start()
        editor.send("iLocal ")
        editor.send("\x1b")
        self.file.write_text("outside\n")
        editor.send(":diffdisk\r")
        editor.sees("File changed on disk")
        editor.sees("--- file on disk")
        editor.sees("+++ editor buffer")
        editor.sees("-outside")
        editor.sees("+Local untouched")
        return editor

    def test_disk_comparison_defaults_to_keep_and_overwrites_only_on_choice(self):
        e = self.conflict()
        e.send("\r")
        e.sees("Local edits kept")
        self.assertEqual(self.file.read_text(), "outside\n")
        e.send(":diffdisk\r")
        e.sees("Keep edits")
        e.send("\t\r")
        e.saved(self.file)
        self.assertEqual(self.file.read_text(), "Local untouched\n")
        e.send(":diffdisk\r")
        e.sees("already matches the file on disk")
        e.quit(":q\r")

    def test_another_writer_invalidates_the_preview(self):
        e = self.conflict()
        replacement = self.root / "replacement"
        replacement.write_text("another writer\n")
        replacement.replace(self.file)
        e.send("y")
        e.sees("File changed during comparison")
        self.assertEqual(self.file.read_text(), "another writer\n")
        e.sees("Local untouched")
        e.send(":w kept.txt\r")
        e.wait(lambda: (self.root / "kept.txt").exists())
        e.quit()
        self.assertEqual((self.root / "kept.txt").read_text(), "Local untouched\n")

    def test_deleted_file_can_only_be_recreated_if_it_stays_absent(self):
        e = self.start()
        self.file.unlink()
        e.send(":diffdisk\r")
        e.sees("file was deleted on disk")
        self.file.write_text("recreated\n")
        e.send("y")
        e.sees("reappeared during comparison")
        self.assertEqual(self.file.read_text(), "recreated\n")
        self.file.unlink()
        e.send(":diffdisk\r")
        e.sees("file was deleted on disk")
        e.send("y")
        e.saved(self.file)
        self.assertEqual(self.file.read_text(), "untouched\n")
        e.quit()

    def test_disk_preview_truncates_and_escape_leaves_each_side_untouched(self):
        e = self.start()
        e.send("iLocal ")
        e.send("\x1b")
        external = "long " + "雪" * 22000
        self.file.write_text(external)
        e.send(":diffdisk\r")
        e.sees("File changed on disk")
        e.send("\x1b[6~" * 64)
        e.sees("diff truncated")
        e.send("\x1b")
        e.sees("Local edits kept")
        e.sees("Local untouched")
        e.quit()
        self.assertEqual(self.file.read_text(), external)

    def test_syntax_picker_applies_aliases_and_returns_to_auto_detection(self):
        e = self.start()
        e.send(":ft\r")
        e.sees("Syntax")
        e.sees("Auto text (extension)")
        e.send("rust\r")
        e.sees("syntax: rust")
        e.send(":syntax PY3\r")
        e.sees("syntax: python")
        e.send(":syn off\r")
        e.sees("syntax: off")
        e.send(":syntax nonsense\r")
        e.sees('unknown syntax "nonsense"')
        e.send(":syntax auto\r")
        e.sees("syntax: auto")
        e.quit()

    def test_config_diagnostics_open_the_original_line_and_show_overrides(self):
        cfg = self.root / "config/red-k1/config.toml"
        cfg.parent.mkdir(parents=True)
        cfg.write_text("wrap=false\n# User note\nscrolloff=-1\n[search]\nwrong=true\n")
        e = self.start("-c", "tabstop=5", "example.txt")
        # Give the diagnostic code column room beside the full message.
        e.resize(220, 28)
        e.send(":config-diagnostics\r")
        e.sees("Configuration diagnostics")
        e.sees("value does not match the expected configuration type")
        # A long temporary path can also match the letters in scrolloff.
        e.send("cfg102 scrolloff")
        e.sees("CFG102  scrolloff")
        e.send("\r")
        e.sees("3:1")
        e.sees("# User note")
        e.send(":config-diagnostics\rtabstop")
        # The picker aligns every annotation to the widest visible label.
        e.sees("›   tabstop=5")
        self.assertRegex(e.screen, r"›   tabstop=5 +-c/--config\b")
        e.send("\r")
        e.sees("startup override -c tabstop=5")
        e.quit()
        self.assertIn("scrolloff=-1", cfg.read_text())

    def test_debug_commands_append_to_the_selected_log_without_running_commands(self):
        config = self.root / "config/red-k1"
        config.mkdir(parents=True)
        log = config / "inspect.log"
        log.write_bytes(b"keep existing log\n")
        (config / "config.toml").write_text('log_file="inspect.log"\n')
        e = self.start()
        for cmd in ("db", "dc", "di", "dh", "dt"):
            e.send(f":{cmd}\r")
        text = log.read_text()
        self.assertTrue(text.startswith("keep existing log\n"))
        self.assertEqual(text.count("[INFO]"), 5)
        for fragment in (
            "untouched", "client:", "positionEncodings", "server:",
            "JUMP LIST", "Timer Usage Statistics", "Total active timers:",
        ):
            self.assertIn(fragment, text)
        self.assertFalse((config / "red.log").exists())
        e.send(" ?logs")
        e.sees("View logs")
        e.send("\r")
        e.sees("keep existing log")
        e.quit()

    def test_symlinked_log_never_writes_to_the_target(self):
        config = self.root / "config/red-k1"
        config.mkdir(parents=True)
        (config / "red.log").symlink_to(self.file)
        e = self.start()
        e.send(":db\r")
        e.sees("No log file configured")
        e.quit()
        self.assertEqual(self.file.read_text(), "untouched\n")
