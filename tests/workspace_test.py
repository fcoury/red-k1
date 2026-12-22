"""Live workspace, picker and source-rendering behaviors."""

import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from terminal_test import BINARY, Editor


class WorkspaceTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="red-k1-workspace-")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        (self.root / "src").mkdir()
        (self.root / "src/main.rs").write_text("fn main() {\n    let value = 42;\n}\n")
        (self.root / "a.txt").write_text("hello\n")

    def start(self, *args):
        env = {"PATH": "/usr/bin:/bin"}
        e = Editor(self.root, list(args), env)
        self.addCleanup(e.close)
        e.wait(lambda: e.frames > 0)
        return e

    def test_file_rename_does_not_replace_disk(self):
        target = self.root / "existing.txt"
        target.write_text("other\n")
        e = self.start("a.txt")
        e.send(":file existing.txt\r")
        e.send(":w\r")
        e.sees("changed")
        self.assertEqual(target.read_text(), "other\n")
        e.send(":file new name.txt\r")
        e.send(":w\r")
        self.assertEqual((self.root / "new name.txt").read_text(), "hello\n")
        self.assertEqual((self.root / "a.txt").read_text(), "hello\n")
        e.quit()

    def test_write_all_keeps_going_after_an_unnamed_buffer(self):
        e = self.start("a.txt")
        e.send(":enew\riunsaved")
        e.send("\x1b")
        e.sees("NORMAL")
        e.send(":edit src/main.rs\riX")
        e.send("\x1b")
        e.sees("NORMAL")
        e.send(":wa\r")
        e.sees("No file name")
        self.assertTrue((self.root / "src/main.rs").read_text().startswith("Xfn"))
        e.quit()

    def test_ex_aliases_and_buffer_do(self):
        e = self.start("a.txt", "src/main.rs")
        e.send(":bufdo %s/^/test /g\r")
        e.send(":wa\r")
        self.assertEqual((self.root / "a.txt").read_text(), "test hello\n")
        self.assertTrue((self.root / "src/main.rs").read_text().startswith("test fn"))
        e.send(":b a.txt\r")
        e.sees("test hello")
        e.send(":b#\r")
        e.sees("test fn")
        e.quit(":exi\r")

    def test_find_aliases_are_opt_in_and_the_default_key_remains_available(self):
        e = self.start("-c", "k1_file_picker_commands=true", "a.txt")
        for command in (":find main\r", ":FilePicker main\r", "\x10main"):
            e.send(command, frame=False)
            e.sees("Find Files")
            e.sees("main.rs")
            e.send("\x1b", frame=False)
            e.wait(lambda: "Find Files" not in e.screen)
        e.quit()

    def test_picker_preview_split_and_source_highlight(self):
        e = self.start("-c", "vim_file_picker_splits=true", "a.txt")
        e.send("\x10mr")
        e.sees("Find Files")
        e.sees("fn main()")
        e.send("\x16")
        e.sees("NORMAL")
        e.sees("src/main.rs")
        e.wait(lambda: "a.txt" in e.lines.get(1, "") and "main.rs" in e.lines.get(1, ""))
        left, right = e.lines[1].split("│")
        self.assertIn("a.txt", left)
        self.assertIn("main.rs", right)
        # The Rust query resolves fn and the function name to distinct
        # token scopes. The block caret can cover the first letter.
        e.sees("fn main()")
        row = next(y for y, text in e.lines.items() if "fn main()" in text)
        self.assertRegex(e.ansi_rows[row], rb"38;2;229;102;107;48;2;[\d;]+m(?:f)?n")
        self.assertRegex(e.ansi_rows[row], rb"38;2;143;168;200;48;2;[\d;]+mmain")
        e.quit()

    def test_tree_help_can_be_chosen_and_cancelled_without_closing_the_worker(self):
        path = self.root / "src/main.rs"
        original = path.read_bytes()
        e = self.start("src/main.rs")
        e.send("\x05", frame=False)
        e.wait(lambda: " src" in e.screen and " main.rs" in e.screen and e.cursor is None)
        for close in ("\r", "\x1b", "\r"):
            e.send("?", frame=False)
            e.sees("Neo-tree keys")
            e.send(close, frame=False)
            e.wait(lambda: "Neo-tree keys" not in e.screen and " src" in e.screen and e.cursor is None)
            self.assertNotIn("stopped for this session", e.screen)
        e.send("q", frame=False)
        e.wait(lambda: " src" not in e.screen and e.cursor is not None)
        e.quit()
        self.assertEqual(path.read_bytes(), original)

    def test_tree_owns_keys_arriving_with_the_open_shortcut(self):
        path = self.root / "src/main.rs"
        before = path.read_bytes()
        e = self.start("src/main.rs")
        # In Vim x deletes a character. In the tree it only marks a path.
        e.send("\x05x", frame=False)
        e.wait(lambda: " src" in e.screen and " main.rs" in e.screen and e.cursor is None, timeout=10)
        self.assertNotIn("[+]", e.screen)
        e.send("\x1b", frame=False)
        e.wait(lambda: e.cursor is not None)
        e.send(":w\r")
        e.saved(path)
        self.assertEqual(path.read_bytes(), before)
        e.send("\x05", frame=False)
        e.wait(lambda: " " not in e.screen and e.cursor is not None and e.cursor[0] == 5)
        e.quit()

    def test_fast_search_cannot_delete_or_move_files_while_the_tree_opens(self):
        source = self.root / "src/main.rs"
        before = {path: path.read_bytes() for path in (source, self.root / "a.txt")}
        e = self.start("src/main.rs")
        e.send("\x05/qdxp", frame=False)
        e.wait(lambda: "/qdxp" in e.screen and "No matches" in e.screen, timeout=10)
        e.send("\x15main", frame=False)
        e.wait(lambda: e.lines.get(e.rows - 2, "").startswith("/main") and " main.rs" in e.screen, timeout=10)
        e.send("\x1b", frame=False)
        e.wait(lambda: e.cursor is None and not e.lines.get(e.rows - 2, "").startswith("/"))
        e.send("q", frame=False)
        e.wait(lambda: " " not in e.screen and e.cursor is not None and e.cursor[0] == 5)
        e.send(":w\r")
        e.saved(source)
        e.quit()
        for path, data in before.items():
            self.assertEqual(path.read_bytes(), data)

    def test_tree_focus_and_mouse(self):
        e = self.start("-c", "k1_file_tree=true", "a.txt")
        e.send("\x05")
        e.sees("▸ src")
        # The temporary home can also contain a newly created config
        # folder. Count actual entries below the project heading.
        row = next(i for i, line in e.lines.items() if "▸ src" in line)
        e.send("g" + "j" * (row - 2) + "lj\r")
        e.sees("fn main()")
        self.assertIn("Ctrl-E", e.screen)
        e.send("\x05q")
        self.assertNotIn("Ctrl-E", e.screen)
        # Click the 'e' in "let", measured from the actual four-cell gutter.
        self.assertTrue(e.lines[3].startswith("  2     let value"))
        x = e.lines[3].index("let") + 2
        e.send(f"\x1b[<0;{x};3M")
        e.sees("2:6")
        self.assertEqual(e.cursor, (x, 3))
        e.send(f"\x1b[<32;{x+3};3M\x1b[<0;{x+3};3m")
        e.sees("VISUAL")
        e.sees("2:9")
        # An unrelated redraw can still show the selection. Wait until
        # Escape is decoded before sending the colon that starts :qa!.
        e.send("\x1b", frame=False)
        e.wait(lambda: " NORMAL " in e.lines.get(e.rows - 1, ""))
        e.quit()

    def test_lexical_colors_without_a_grammar_are_opt_in(self):
        (self.root / "demo.c").write_text("int total(void) {\n    return 42;\n}\n")
        for extra, colored in (([], False), (["-c", "k1_lexical_highlighting=true"], True)):
            with self.subTest(colored=colored):
                e = self.start("-c", "lsp.enabled=false", *extra, "demo.c")
                e.sees("return 42;")
                row = next(y for y, text in e.lines.items() if "return 42;" in text)
                self.assertEqual(b"230;185;113" in e.ansi_rows[row], colored)
                self.assertIn(" c ", e.lines[e.rows - 1])
                e.quit()

    def test_config_and_palette(self):
        cfg = self.root / "config/red-k1/config.toml"
        cfg.parent.mkdir(parents=True)
        cfg.write_text('theme = "red-light.json"\nwrap = false\ntabstop = 3\n')
        e = self.start("-c", "tabstop=8", "-c", "k1_set_options=true")
        self.assertIn(b"250;248;247", e.raw)
        cmd = subprocess.run(
            [BINARY, "--print-config", "-c", "tabstop=8"],
            env=e.env,
            capture_output=True,
            check=True,
        )
        self.assertIn(b"tabstop = 8\n", cmd.stdout)
        e.send(" ?wrap\r")
        e.send(":set wrap?\r")
        e.sees("wrap=true")
        e.quit()
        cfg.write_text("tabstop = 0")
        cmd = subprocess.run([BINARY, "--check-config"], env=e.env, capture_output=True)
        self.assertEqual(cmd.returncode, 1)
        self.assertIn(b"CFG102 error at tabstop", cmd.stdout)
        self.assertIn(b"configuration validation failed", cmd.stderr)

    def test_project_search(self):
        e = self.start()
        e.send(" gvalue")
        e.sees("main.rs src/:2:9")
        e.send("\r")
        e.sees("2:9")
        e.quit()

    def test_git_inspect_stage_and_unstage(self):
        def git(*args):
            return subprocess.check_output(
                ["git", *args],
                cwd=self.root,
                env={
                    "HOME": str(self.root),
                    "PATH": "/usr/bin:/bin",
                },
            )

        git("init", "-q")
        git("add", "a.txt", "src/main.rs")
        git(
            "-c",
            "user.name=Fixture",
            "-c",
            "user.email=fixture@example.invalid",
            "commit",
            "-qm",
            "initial",
        )
        (self.root / "a.txt").write_text("new text\n")
        e = self.start("-c", "k1_git_commands=true", "a.txt")
        e.send(" G")
        e.sees("Git changes")
        e.send("a.txt\x04")
        e.sees("+new text")
        e.send("\x1b")
        e.send(":GitStage\r")
        e.sees("Staged a.txt")
        self.assertEqual(git("diff", "--cached", "--name-only").strip(), b"a.txt")
        e.send(":GitUnstage\r")
        e.sees("Unstaged")
        self.assertFalse(git("diff", "--cached", "--name-only"))
        e.quit()

    def test_helix_filter_discards_stale_selections_and_stops(self):
        e = self.start("-c", "editing_model=helix", "a.txt")
        e.send("|sleep .2; printf replacement\r")
        e.send("l")
        e.sees("Discarded shell result")
        self.assertIn("hello", e.screen)
        e.send("|sleep 10; printf replacement\r")
        e.send("\x03")
        e.sees("Command stopped")
        e.quit(":wq\r")
        self.assertEqual((self.root / "a.txt").read_bytes(), b"hello\n")

    def test_helix_rejects_late_output_after_moving_back_to_the_same_range(self):
        e = self.start("-c", "editing_model=helix", "a.txt")
        e.send("|touch started; while ! test -f go; do sleep .02; done; printf stale\r", frame=False)
        try:
            e.wait((self.root / "started").exists)
            e.send("l")
            e.sees("1:2")
            e.send("h")
            e.sees("1:1")
        finally:
            (self.root / "go").touch()
        e.sees("Discarded shell result")
        e.quit(":wq\r")
        self.assertEqual((self.root / "a.txt").read_bytes(), b"hello\n")

    def test_helix_register_copy_requires_an_explicit_binding(self):
        configured = self.start("-c", "editing_model=helix", "-c", "clipboard.enabled=false",
                                "-c", 'keys.normal.F12="FelixCopyBetweenRegisters"', "a.txt")
        configured.send('"ay')
        configured.send("\x1b[24~")
        configured.sees("Copy from register:")
        configured.send("a")
        configured.sees("Copy into register:")
        configured.send('bl"bp')
        configured.sees("hehllo")
        configured.send("u")
        configured.quit(":wq\r")
        self.assertEqual((self.root / "a.txt").read_bytes(), b"hello\n")

    def test_helix_multiple_cursors_through_real_keys(self):
        source = self.root / "a.txt"
        source.write_bytes("foo 👋 foo\r\n".encode())
        e = self.start("-c", "editing_model=helix", "a.txt")
        e.send("%sfoo\rcbar")
        e.send("\x1b")
        e.sees("bar 👋 bar")
        e.sees("NOR 1/2")
        e.send("u")
        e.sees("foo 👋 foo")
        e.send("U")
        e.quit(":wq\r")
        self.assertEqual(source.read_bytes(), "bar 👋 bar\r\n".encode())

    def test_variable_tab_cursor_and_mouse_share_the_same_columns(self):
        target = self.root / "a.txt"
        target.write_text("\t雪\tend\n\tAB\tghi\n")
        e = self.start("-c", "vartabstop=[3,5,2]", "a.txt")
        e.send("3l")
        # Red shows grapheme indices on the status line and uses actual
        # display cells for both the terminal cursor and mouse targeting.
        e.sees("1:4")
        self.assertEqual(e.cursor, (13, 2))
        e.send("j")
        e.sees("2:5")
        self.assertEqual(e.cursor, (13, 3))
        e.send("\x1b[<0;8;2M\x1b[<0;8;2m")
        e.sees("1:2")
        self.assertEqual(e.cursor, (8, 2))
        e.send("i!")
        e.send("\x1b")
        e.quit(":wq\r")
        self.assertEqual(target.read_text(), "\t!雪\tend\n\tAB\tghi\n")

    def test_shiftwidth_alone_keeps_default_insert_tab_width(self):
        e = self.start("-c", "languages.rust.shiftwidth=2", "src/main.rs")
        e.send("i\t")
        e.send("\x1b")
        e.quit(":wq\r")
        self.assertTrue((self.root / "src/main.rs").read_bytes().startswith(b"    fn"))

    def test_language_tabs_and_keymap(self):
        cfg = self.root / "config/red-k1/config.toml"
        cfg.parent.mkdir(parents=True)
        cfg.write_text(
            "k1_buffer_picker=true\n[languages.rust]\nshiftwidth=2\nsofttabstop=-1\nexpandtab=true\n"
            '[keys.normal." "]\ns="Save"\n[keys.insert]\n"Ctrl-s"=[{ EnterMode="Normal" }, "Save"]\n'
        )
        e = self.start("src/main.rs")
        e.send("i\t\x13")
        e.saved(self.root / "src/main.rs")
        self.assertTrue((self.root / "src/main.rs").read_text().startswith("  fn"))
        e.send(" s")
        e.saved(self.root / "src/main.rs")
        e.send(" b")
        e.sees("Open buffers")
        e.send("\x1b", frame=False)
        e.wait(lambda: "Open buffers" not in e.screen)
        e.quit()

    def test_filter_is_undoable_and_late_output_is_rejected(self):
        e = self.start("a.txt")
        e.send(":%!tr a-z A-Z\r")
        e.sees("Jobs · all")
        e.sees("Filter applied")
        e.send("\x1b")
        e.wait(lambda: "Jobs · all" not in e.screen)
        e.sees("HELLO")
        e.send("u")
        e.sees("hello")
        e.send(":%!sleep 0.3; tr a-z A-Z\r")
        e.sees("Jobs · all")
        e.send("\x1b")
        e.wait(lambda: "Jobs · all" not in e.screen)
        e.send("iQ")
        e.sees("Filter target changed")
        # A late job reply can redraw the previous mode. Wait for each
        # focus transition before sending the next command.
        e.send("\x1b", frame=False)
        e.wait(lambda: " NORMAL " in e.lines.get(e.rows - 1, "") and "Qhello" in e.screen)
        e.send(":jobs\r", frame=False)
        e.wait(lambda: "Jobs · all" in e.screen and "HELLO" in e.screen)
        e.send("\x1b", frame=False)
        e.wait(lambda: "Jobs · all" not in e.screen and " NORMAL " in e.lines.get(e.rows - 1, "")
               and "Qhello" in e.screen)
        self.assertEqual((self.root / "a.txt").read_bytes(), b"hello\n")
        e.quit(":wq\r")
        self.assertEqual((self.root / "a.txt").read_bytes(), b"Qhello\n")

    def test_helix_cancels_stale_selection_on_reload(self):
        source = self.root / "a.txt"
        source.write_bytes(b"first first first\n")
        e = self.start("-c", "editing_model=helix", "a.txt")
        e.send("%sfirst")
        e.sees("NOR 1/3")
        source.write_bytes(b"z\n")
        e.wait(lambda: "first first first" not in e.screen)
        e.send("\r")
        e.sees("Selection search cancelled")
        e.quit(":qa\r")
        self.assertEqual(source.read_bytes(), b"z\n")

    def test_custom_theme(self):
        themes = self.root / "config/red-k1/themes"
        themes.mkdir(parents=True)
        (themes / "example.json").write_text(
            json.dumps(
                {
                    "name": "example",
                    "type": "dark",
                    "tokenColors": [],
                    "colors": {
                        "editor.background": "#131724",
                        "editor.foreground": "#cae5cf",
                        "terminal.ansiBrightRed": "#ed6377",
                    },
                }
            )
        )
        e = self.start("a.txt")
        e.send(" texample", frame=False)
        e.sees("example")
        e.send("\r", frame=False)
        e.wait(lambda: "Filter themes" not in e.screen and "Themes" not in e.screen)
        self.assertIn('theme = "example.json"', (themes.parent / "config.toml").read_text())
        # Red uses the editor foreground for both the prefix and the draft.
        e.send(":echo")
        e.wait(lambda: e.lines.get(e.rows, "") == ":echo")
        self.assertIn(b"\x1b[0;38;2;202;229;207;48;2;19;23;36m:echo", e.ansi_rows[e.rows])
        self.assertEqual(e.native_cursor, (6, e.rows))
        e.send("\x1b")
        e.quit()

    def test_opt_in_named_register_survives_another_yank_and_cancel(self):
        file = self.root / "a.txt"
        file.write_bytes(b"untouched\nsecond\n")
        e = self.start("-c", "vim_register_prefix=true", "-c", "clipboard.enabled=false", "a.txt")
        e.send('"ayy')
        self.assertIn("NORMAL", e.screen)
        self.assertNotIn("[+]", e.screen)
        e.send('jyy"')
        e.send("\x1b")
        e.send('"ap')
        e.sees("[+]")
        e.send("p")
        e.quit(":wq\r")
        self.assertEqual(file.read_bytes(), b"untouched\nsecond\nuntouched\nsecond\n")

    def test_default_double_quote_keeps_the_next_normal_mode_command(self):
        for flags in ((), ("-c", "vim_register_prefix=false")):
            with self.subTest(flags=flags):
                file = self.root / "a.txt"
                file.write_bytes(b"hello\n")
                e = self.start(*flags, "a.txt")
                e.send('"ap')
                e.sees("hpello")
                e.send("\x1b")
                e.quit(":wq\r")
                self.assertEqual(file.read_bytes(), b"hpello\n")

    def test_disabled_clipboard_is_silent_for_local_yanks_only(self):
        e = self.start(
            "-c", "vim_register_prefix=true", "-c", "clipboard.enabled=false",
            "-c", "clipboard.sync_on_yank=true", "a.txt",
        )
        e.send("vly")
        self.assertNotIn("Clipboard disabled", e.screen)
        self.assertNotIn("Yanked", e.screen)
        e.send("p")
        e.sees("hheello")
        e.send("u")
        e.send('"+yy')
        e.sees("Clipboard disabled")
        self.assertNotIn(b"\x1b]52;", e.raw)
        e.quit(":q\r")
        self.assertEqual((self.root / "a.txt").read_bytes(), b"hello\n")

    def test_explicit_osc52_clipboard(self):
        e = self.start(
            "-c",
            "vim_register_prefix=true",
            "-c",
            "clipboard.backend=osc52",
            "-c",
            "clipboard.sync_on_yank=false",
            "a.txt",
        )
        e.send("yy")
        self.assertNotIn(b"\x1b]52;", e.raw)
        e.send('"+yy')
        e.wait(lambda: b"\x1b]52;c;aGVsbG8K\x1b\\" in e.raw)
        e.quit()

    def test_search_and_confirmed_substitute(self):
        e = self.start("src/main.rs")
        e.send("/val.e\r")
        e.sees("2:9")
        e.send(":%s/([0-9]+)/n$1/gc\r")
        e.sees("y / n / a / q / l")
        e.send("y")
        e.sees("value = n42")
        e.send("u")
        e.sees("value = 42")
        e.quit()

    def test_invalid_document_still_allows_editing_without_launching_tools(self):
        config = self.root / "config/red-k1"
        config.mkdir(parents=True)
        (config / "config.toml").write_text("wrap=[")
        provider = self.root / "mock-server"
        provider.write_text("#!/bin/sh\ntouch invoked\n")
        provider.chmod(0o755)
        e = self.start(
            "-c", "lsp.enabled=true",
            "-c", f"lsp.servers.rust.command={json.dumps(str(provider))}",
            "src/main.rs",
        )
        e.sees("Config: 1 problem; fallbacks active")
        e.sees("Configuration diagnostics")
        e.send("cfg002")
        e.sees("the user configuration contains malformed TOML")
        e.send("\x1b")
        e.wait(lambda: "Configuration diagnostics" not in e.screen)
        self.assertIn("needs attention", e.screen)
        e.send("i// new")
        e.send("\x1b")
        e.quit(":wq\r")
        self.assertFalse((self.root / "invoked").exists())
        self.assertTrue((self.root / "src/main.rs").read_text().startswith("// newfn"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
