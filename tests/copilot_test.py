"""Consent, document boundaries and real JSON-RPC with a local stand-in."""

import json
from pathlib import Path
import sys
import tempfile
import unittest

from terminal_test import Editor


MOCK = Path(__file__).with_name("copilot_fixture.py").resolve()


class CopilotTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="red-inline-")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve() / "repo"
        self.root.mkdir()
        self.source = self.root / "main.txt"
        self.source.write_bytes(b"text\n")
        self.log = self.root / "events.jsonl"
        self.cfg = self.root / "config/red-k1/config.toml"
        self.cfg.parent.mkdir(parents=True)

    def start(self, file=None, *options, mode="normal"):
        flags = [
            f"copilot.command={json.dumps(sys.executable)}",
            f"copilot.args={json.dumps([str(MOCK), str(self.log), mode])}",
            "copilot.debounce_ms=50", "lsp.enabled=false",
            "clipboard.enabled=false", "updates.mode=off", *options,
        ]
        args = [token for flag in flags for token in ("-c", flag)]
        e = Editor(self.root, [*args, file or self.source])
        self.addCleanup(e.close)
        e.sees("NORMAL")
        return e

    def records(self, method=None):
        if not self.log.exists():
            return []
        rows = self.log.read_text().split("\n")[:-1]
        return [msg for row in rows if (msg := json.loads(row)) and
                (method is None or msg.get("method") == method)]

    def expect(self, e, method, n=1):
        e.wait(lambda: len(self.records(method)) >= n)
        return self.records(method)[n - 1]["params"]

    def test_global_disable_and_invalid_rules_prevent_requests(self):
        for options in (("disable_ai=true",), ('copilot.excluded_patterns=["["]',),
                        ("copilot.max_file_bytes=2",)):
            with self.subTest(options=options):
                e = self.start(None, "copilot.enabled=true", *options)
                e.send("ix\x1b\\")
                e.sees("disabled" if options[0].startswith("disable") else "excluded")
                e.send("\x1b")
                e.quit()
                self.assertFalse(self.log.exists())

    def test_file_aliases_do_not_bypass_exclusions(self):
        secret = self.root / ".env.test"
        secret.write_text("placeholder\n")
        (self.root / ".env").symlink_to(self.source)
        (self.root / "alias.txt").symlink_to(secret)
        other = self.root.parent / "outside.txt"
        other.write_text("other\n")
        (self.root / "outside.txt").symlink_to(other)
        (self.root / "generated").mkdir()
        (self.root / "generated/safe.txt").write_text("generated\n")
        for path in (".env.test", ".env", "alias.txt", "outside.txt", "generated/safe.txt"):
            with self.subTest(path=path):
                e = self.start(path, "copilot.enabled=true", 'copilot.excluded_patterns=["generated/"]')
                e.send("ix\x1b\\")
                e.sees("excluded")
                e.send("\x1b")
                e.quit()
                self.assertFalse(self.log.exists())
