"""Interactive configuration changes, including cancel and filesystem boundaries."""

from pathlib import Path
import stat
import subprocess
import tempfile
import unittest

from terminal_test import Editor


class SettingsEditorTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="red-settings-")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.home = self.root / "config/red-k1"
        self.home.mkdir(parents=True)
        self.settings = self.home / "config.toml"
        self.note = self.root / "demo.txt"
        self.note.write_text("seed\n")

    def start(self, *args):
        e = Editor(self.root, list(args or ("demo.txt",)))
        self.addCleanup(e.close)
        e.wait(lambda: e.frames > 0)
        return e

    def test_preview_cancel_persist_and_restart(self):
        e = self.start()
        baseline = e.lines[e.rows - 1]
        e.send(":statusline\r")
        e.sees("Statusline Layout")
        e.sees("Available")
        e.send("lLK")
        preview = e.lines[e.rows - 1]
        self.assertGreater(preview.index("NORMAL"), preview.index("demo.txt"))
        self.assertFalse(self.settings.exists())
        e.send("\x1b")
        self.assertEqual(e.lines[e.rows - 1], baseline)
        self.assertFalse(self.settings.exists())
        e.send(":statusline\rlLKs")
        e.sees("saved status-line layout")
        self.assertEqual(e.lines[e.rows - 1], preview)
        expected = (
            '[statusline]\nleft = ["diagnostics", "git_branch", "filename"]\n'
            'right = ["position", "syntax", "mode", "agent_activity"]\n\n'
            '[statusline.icons]\nstyle = "nerd_font"\ncolor = true\n'
        )
        self.assertEqual(self.settings.read_text(), expected)
        e.quit()
        e = self.start()
        self.assertEqual(e.lines[e.rows - 1], preview)
        e.quit()

    def test_stable_symlink_permissions_crlf_and_unrelated_comments(self):
        target = self.root / "external.toml"
        original = (
            "# Custom config\r\n# [statusline] example\r\n"
            "wrap=false # retain this\r\n"
            "[statusline] # Keep\r\n"
            "left = [\r\n 'mode', 'filename'\r\n] # Original order\r\n"
            "right=['position']\r\n[statusline.icons]\r\nstyle='ascii'\r\ncolor=false\r\n"
            "[plugin_config.demo]\r\nvalue = '''\r\n[statusline]\r\nleft = []\r\n'''\r\n"
        )
        target.write_bytes(original.encode())
        target.chmod(0o640)
        self.settings.symlink_to(target)
        e = self.start()
        e.send(":statusline\r")
        e.sees("Statusline Layout")
        # Simulate a separate editor saving an unrelated change while the
        # preview is open. The writer must work against the latest file.
        target.write_bytes(original.replace("wrap=false", "wrap=true").encode())
        e.send("lLs")
        e.sees("saved status-line layout")
        self.assertTrue(self.settings.is_symlink())
        self.assertEqual(stat.S_IMODE(target.stat().st_mode), 0o640)
        data = target.read_bytes()
        self.assertNotIn(b"\n", data.replace(b"\r\n", b""))
        self.assertIn(b"wrap=true # retain this", data)
        self.assertIn(b"[statusline] # Keep", data)
        self.assertIn(b'left = ["filename"] # Original order', data)
        self.assertIn(b'right=["position", "mode"]', data)
        self.assertIn(b'[statusline]\r\nleft = []\r\n', data)
        self.assertFalse(list(self.root.glob(".red-save-*")))
        e.quit()

    def test_bad_file_is_unchanged_and_the_preview_can_be_cancelled(self):
        self.settings.write_text("bad=[")
        e = self.start()
        e.sees("Configuration diagnostics")
        e.send("\x1b")
        e.wait(lambda: "Configuration diagnostics" not in e.screen)
        e.send(":statusline\rlLs")
        e.sees("could not save status-line layout")
        self.assertIn("Statusline Layout", e.screen)
        e.send("\x1b")
        e.quit()
        self.assertEqual(self.settings.read_text(), "bad=[")

    def test_explicit_file_and_open_config_draft(self):
        other = self.root / "local.toml"
        other.write_text("wrap=true\n")
        e = self.start("--config-file", other, other)
        e.send("i# draft")
        e.send("\x1b")
        e.send(":statusline\rlLs")
        e.sees("Save the open config buffer first")
        e.send("\x1b")
        e.sees("# draft")
        e.quit()
        self.assertEqual(other.read_text(), "wrap=true\n")
        self.assertFalse(self.settings.exists())
        e = self.start("--config-file", other, "demo.txt")
        e.resize(54, 16)
        e.send(":statusline\r")
        e.sees("Statusline Layout")
        e.send("lJxs")
        e.sees("saved status-line layout")
        e.quit()
        self.assertIn("[statusline]", other.read_text())
        self.assertFalse(self.settings.exists())

    def test_status_indicators_refresh_without_a_keystroke(self):
        repo = self.root / "project"
        repo.mkdir()
        path = repo / "main.rs"
        path.write_text("one two one\n")
        self.settings.write_text(
            "[lsp]\nenabled=false\n"
            '[languages.rust.formatter]\nname="Test tool"\ncommand="/bin/cat"\n'
            '[statusline]\nleft=["git_branch","git_changes","formatter","file_size"]\n'
            'right=["clock","search_matches"]\n[statusline.icons]\nstyle="none"\n'
        )

        def git(*args):
            return subprocess.check_output(
                ["git", *args],
                cwd=repo,
                env={"HOME": str(self.root), "PATH": "/usr/bin:/bin"},
            )

        git("init", "-q")
        git("symbolic-ref", "HEAD", "refs/heads/branch-a")
        e = self.start(path)
        e.sees("branch-a")
        e.sees("+1 ~0 -0")
        e.sees("Test tool")
        e.sees("12 B")
        self.assertRegex(e.lines[e.rows - 1], r"\d\d:\d\d")
        git("symbolic-ref", "HEAD", "refs/heads/branch-b")
        git("add", "main.rs")
        (repo / "another").write_text("new")
        e.sees("branch-b")
        e.wait(lambda: "+2 ~0 -0" in e.screen, timeout=8)
        e.send("/one")
        e.sees("2/2")
        e.send("\x07")
        e.sees("1/2")
        e.send("\x14")
        e.sees("2/2")
        e.send("\r")
        e.send("x")
        e.sees("1/1")
        e.sees("11 B")
        e.quit()
        self.assertEqual(path.read_text(), "one two one\n")
