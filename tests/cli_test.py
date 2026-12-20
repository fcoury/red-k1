"""CLI checks use temporary directories and local stand-ins for providers."""

import json
from pathlib import Path
import subprocess
import tempfile
import unittest

from terminal_test import BINARY


class UtilityTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="red-k1-cli-")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.home = self.root / "config/red-k1"
        self.home.mkdir(parents=True)
        self.env = dict(
            HOME=tmp.name, PATH="/usr/bin:/bin", XDG_CONFIG_HOME=str(self.home.parent)
        )

    def cli(self, *args, check=True):
        return subprocess.run(
            [BINARY, *args],
            text=True,
            env=self.env,
            cwd=self.root,
            capture_output=True,
            check=check,
            timeout=8,
        )

    def test_offline_agent_check(self):
        provider = self.root / "provider"
        option = "agent.command=" + json.dumps(str(provider))
        report = self.cli("--agent-check", "--strict", "-c", option, check=False)
        self.assertEqual(report.returncode, 1)
        self.assertIn("Codex was not found", report.stdout)
        provider.write_text(
            '#!/bin/sh\n[ "$1" = --version ] || exit 2\necho codex-cli 0.180.1\n'
        )
        provider.chmod(0o755)
        ready = self.cli("--agent-check", "--strict", "--config-override=" + option)
        self.assertIn("agent-edit readiness: ready", ready.stdout)
        provider.write_text("#!/bin/sh\ntouch invoked\necho codex-cli 0.144.0\n")
        report = self.cli("--agent-check", "-c", option, "-cdisable_ai=true")
        self.assertIn("agent support: disabled", report.stdout)
        self.assertFalse((self.root / "invoked").exists())
        self.assertIn("not ready", self.cli("--agent-check", "-c", option).stdout)
        self.assertTrue((self.root / "invoked").exists())

    def test_strict_and_session_conflicts(self):
        for args in [
            ("--strict",),
            ("--check-config", "example"),
            ("--stop", "test", "example"),
            ("--self-check", "example"),
            ("--attach", "test", "--detach"),
            ("--runtime-files", "example"),
        ]:
            with self.subTest(args=args):
                self.assertNotEqual(self.cli(*args, check=False).returncode, 0)

    def test_clipboard_report_does_not_copy(self):
        result = self.cli("-c", "clipboard.enabled=false", "clipboard")
        self.assertIn("Clipboard backend: None", result.stdout)
        self.assertNotIn("\x1b]52;", result.stdout)

    def test_process_editor_replaces_exactly_one_target(self):
        target = self.root / "msg"
        target.write_text("before")
        for args in [(), ("msg",), ("msg", "other")]:
            self.assertNotEqual(
                self.cli("--process-editor-replace", *args, check=False).returncode, 0
            )
        self.assertEqual(target.read_text(), "before")
        self.env["RED_PROCESS_EDITOR_CONTENT"] = "α staged\n"
        self.cli("--process-editor-replace", "msg")
        self.assertEqual(target.read_text(), "α staged\n")
