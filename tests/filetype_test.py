"""End-to-end filetype selection in an isolated config and workspace."""

import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from terminal_test import BINARY, Editor


class FiletypeTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="redft")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.env = dict(
            HOME=tmp.name,
            XDG_CONFIG_HOME=str(self.root / "config"),
            PATH="/usr/bin:/bin",
        )

    def detect(self, *args, data=b"", check=True):
        return subprocess.run(
            [BINARY, "language", "detect", *args],
            cwd=self.root,
            env=self.env,
            input=data,
            check=check,
            capture_output=True,
            timeout=10,
        )

    def test_indent_fixtures_report_the_first_wrong_decision(self):
        def check(path):
            return subprocess.run(
                [BINARY, "language", "check-indent", path],
                cwd=self.root,
                env=self.env,
                capture_output=True,
                text=True,
                timeout=10,
            )

        fixture = Path(__file__).with_name("indent.json")
        self.assertEqual(check(fixture).stdout, "Passed 20 indentation fixtures\n")
        data = json.loads(fixture.read_text())
        data[1]["expected"] = 1
        bad = self.root / "invalid.json"
        bad.write_text(json.dumps(data))
        result = check(bad)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(
            "python nested suite: expected 1 columns, got Columns(8)", result.stderr
        )

    def test_multiple_sources_preserve_names_and_use_stdin_once(self):
        (self.root / "config.cfg").write_text("test\n")
        out = self.detect(
            "--json",
            "--name",
            "from-pipe.py",
            "config.cfg",
            "-",
            data=b"# vim: syntax=lua\n",
        )
        a, b = map(json.loads, out.stdout.splitlines())
        self.assertEqual(a["path"], "config.cfg")
        self.assertEqual(b["path"], "from-pipe.py")
        self.assertEqual(b["filetype"], "python")
        self.assertEqual(b["syntax"], "lua")
        self.assertEqual(b["highlighter"], "lua")
        for args in [("-", "-"), ("--name", "oops", "config.cfg")]:
            self.assertNotEqual(self.detect(*args, check=False).returncode, 0)

    def test_shebang_and_modeline(self):
        out = self.detect("--json", "-", data=b"#!/usr/bin/env -S python3 -u\n")
        result = json.loads(out.stdout)
        self.assertEqual(result["filetype"], "python")
        self.assertEqual(result["origin"], "shebang")
        self.assertIsNone(result["path"])
        out = self.detect("--json", "-", data=b"# vim: ft=rust: !touch bad\n")
        self.assertEqual(json.loads(out.stdout)["filetype"], "rust")
        self.assertFalse((self.root / "bad").exists())
        self.assertNotEqual(self.detect("-", data=b"\xff", check=False).returncode, 0)

    def test_configured_and_automatic_highlighting_use_the_same_rules(self):
        path = self.root / "config/red-k1/config.toml"
        path.parent.mkdir(parents=True)
        path.write_text('[languages.rust]\nextensions=["rs", "rkx"]\n')
        (self.root / "input.rkx").write_text("fn example() {}\n")
        self.assertEqual(
            self.detect("input.rkx").stdout,
            b"input.rkx  rust (configured)  highlighter rust\n",
        )
        editor = Editor(self.root, ["input.rkx"])
        self.addCleanup(editor.close)
        editor.wait(lambda: editor.frames > 0)
        editor.send(":ft\r")
        editor.sees("Auto rust (configured)")
        editor.send("\x1b")
        editor.quit()
