"""Exercise the embedded language through Red's public CLI in an isolated home."""

import subprocess
import tempfile
import unittest
from pathlib import Path

from terminal_test import BINARY


class HuskTest(unittest.TestCase):
    def setUp(self):
        workspace = tempfile.TemporaryDirectory(prefix="red-k1-husk-")
        self.addCleanup(workspace.cleanup)
        self.root = Path(workspace.name).resolve()
        self.script = self.root / "script.hk"

    def husk(self, *args, code=0, stdin=""):
        result = subprocess.run(
            [BINARY, "husk", *args],
            cwd=self.root,
            env={"HOME": str(self.root), "PATH": "/usr/bin:/bin"},
            input=stdin,
            text=True,
            capture_output=True,
            timeout=6,
        )
        self.assertEqual(result.returncode, code, result)
        return result

    def test_new_and_install(self):
        self.assertIn("Compile and run Husk scripts", self.husk("--help").stdout)
        self.husk("new", "hello")
        project = self.root / "hello"
        header = 'schema_version = 1\n\n[package]\nname = "hello"\nversion = "0.1.0"\n'
        self.assertEqual(
            (project / "Husk.toml").read_text(), header + 'entry = "src/main.hk"\n'
        )
        lock = project / "Husk.lock"
        self.assertEqual(lock.read_text(), header + "\n[extensions]\n")
        self.assertEqual((project / ".gitignore").read_text(), "/.husk/\n")
        self.assertEqual(
            (project / "src/main.hk").read_text(),
            'fn main() {\n    std::println("Hello from Husk!");\n}\n',
        )
        self.husk("install", "--locked", "--offline", "--package", project)
        self.assertTrue((project / ".husk/extensions").is_dir())
        lock.write_text(lock.read_text().replace("hello", "stale"))
        self.husk("install", "--locked", "--offline", "--package", project, code=1)
        self.assertIn("stale", lock.read_text())

    def test_preserve_existing_files(self):
        ignore = self.root / ".gitignore"
        ignore.write_text("scratch")
        self.husk("new", ".", "--name", "demo")
        self.assertEqual(ignore.read_text(), "scratch\n/.husk/\n")
        source = self.root / "src/main.hk"
        source.write_text("existing")
        self.husk("new", ".", code=1)
        self.assertEqual(source.read_text(), "existing")
        self.husk("new", "bad", "--name", "../bad", code=1)
        self.assertFalse((self.root / "bad").exists())
