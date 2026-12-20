"""The public plugin API is data. Test lookup independently of plugin execution."""

import json
from pathlib import Path
import subprocess
import tempfile
import unittest

from terminal_test import BINARY, ROOT


class PluginCatalogTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="red-k1-catalog-")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.env = dict(
            HOME=tmp.name,
            XDG_CONFIG_HOME=str(self.root / "config"),
            PATH="/usr/bin:/bin",
        )

    def cli(self, *args, check=True):
        return subprocess.run(
            [BINARY, *args],
            cwd=self.root,
            env=self.env,
            capture_output=True,
            check=check,
            timeout=10,
            text=True,
        )

    def data(self, *args):
        result = json.loads(self.cli("plugin", *args, "--json").stdout)
        self.assertTrue(result["ok"])
        self.assertEqual(result["host_api"], "0.23.0")
        return result["data"]

    def test_lookup_by_symbol_and_host(self):
        info = self.data("api", "describe", "GetEditorInfo")
        for name in ["editor.info", "ctx.editor.info", "red.editor.info"]:
            self.assertEqual(self.data("api", "describe", name), info)
        self.assertIn("RedEditorInfo", info["signature"])
        bad = self.cli(
            "plugin", "api", "describe", "editor.ifno", "--json", check=False
        )
        self.assertNotEqual(bad.returncode, 0)
        self.assertIn("editor.info", json.loads(bad.stdout)["diagnostic"]["message"])

    def test_schema_and_events(self):
        symbols = self.data("api", "list")
        self.assertEqual(len(symbols), 208)
        schema = json.loads((ROOT / "runtime/host_api.json").read_text())
        self.assertEqual(
            {s["host"] for s in symbols if s["host"]},
            {s["name"] for s in schema["calls"]},
        )
        self.assertEqual(self.data("api", "events"), schema["events"])
        matches = self.data("api", "search", "picker")
        self.assertLessEqual(len(matches), 12)
        self.assertTrue(any("picker" in hit["symbol"] for hit in matches))
        self.assertIn("file:saved", self.data("api", "events", "file:"))

    def test_export_api_and_scaffold_all_templates(self):
        dest = Path(self.cli("plugin", "sdk", "export", ".").stdout.strip())
        sdk = (self.root / dest / "red.lua").read_bytes()
        self.assertIn(b"RedBuffer", sdk)
        templates = self.cli("plugin", "example").stdout.splitlines()
        self.assertEqual(len(templates), 7)
        for name in templates:
            plugin = self.root / ("sample-" + name)
            data = self.data("new", str(plugin), "--template", name)
            self.assertEqual(data["template"], name)
            self.assertEqual((plugin / ".red-sdk/red.lua").read_bytes(), sdk)
            self.assertIn("red.test", (plugin / "tests/main.lua").read_text())
            self.assertNotEqual(
                self.cli("plugin", "new", str(plugin), check=False).returncode, 0
            )

    def test_shell_completions(self):
        for shell in ("bash", "zsh", "fish", "powershell", "elvish"):
            script = self.cli("completions", shell).stdout
            self.assertIn("red-k1", script)
            self.assertIn("plugin", script)
        self.assertNotEqual(
            self.cli("completions", "missing", check=False).returncode, 0
        )
