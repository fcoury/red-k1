"""Exercise local installs without modifying the checkout or the user's config."""

import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from terminal_test import BINARY, Editor, ROOT


class PackageTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="red-pkg-")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.env = {
            "PATH": "/usr/bin:/bin",
            "HOME": str(self.root),
            "XDG_CONFIG_HOME": str(self.root / "config"),
            "XDG_STATE_HOME": str(self.root / "state"),
        }
        self.dir = self.root / "config/red-k1/plugins"
        self.lua = self.root / "external"
        self.lua.mkdir()
        shutil.copy(ROOT / "tests/panel.lua", self.lua / "init.lua")
        self.manifest = self.lua / "red-plugin.toml"
        self.manifest.write_text(
            'schema_version = 1\n[plugin]\nid="hello-panel"\nname="Hello"\n'
            'version="0.1.0"\nred_api="^0.23.0"\nentry="init.lua"\n'
            '[activation]\ncommands=["HelloPanel"]\n'
            '[keymaps.normal]\n"Space H"="HelloPanel"\n'
        )
        (self.root / "file.txt").write_text("first\n")

    def cli(self, *args, check=True):
        return subprocess.run(
            [BINARY, "plugin", *args],
            check=check,
            env=self.env,
            cwd=self.root,
            timeout=15,
            capture_output=True,
            text=True,
        )

    def editor(self):
        e = Editor(self.root, ["file.txt"])
        self.addCleanup(e.close)
        e.sees("NORMAL")
        return e

    def test_local_lifecycle_and_activation(self):
        self.assertEqual(self.cli("list").stdout, "No external plugins installed.\n")
        self.cli("install", "--path", self.lua)
        record = self.dir / "hello-panel/.red-install.json"
        self.assertEqual(json.loads(record.read_text())["package_root"], str(self.lua))
        e = self.editor()
        e.send(" H")
        e.sees("Hello from a package")
        e.send("\x1b")
        e.quit()
        self.cli("disable", "hello-panel")
        self.assertEqual(self.cli("update", "--all").stdout, "")
        self.manifest.write_text(self.manifest.read_text().replace("0.1.0", "0.2.0"))
        self.assertIn(
            "Updated hello-panel to 0.2.0", self.cli("update", "hello-panel").stdout
        )
        self.assertFalse(json.loads(record.read_text())["enabled"])
        self.assertIn("disabled", self.cli("list").stdout)
        e = self.editor()
        e.send(":HelloPanel\r")
        e.sees("Unknown command")
        e.quit()
        self.cli("enable", "hello-panel")
        self.assertIn("enabled", self.cli("list").stdout)
        self.cli("remove", "hello-panel")
        self.assertTrue(self.manifest.exists())
        self.assertFalse(record.exists())

    def test_rejected_update_preserves_the_record(self):
        self.cli("install", "--path", self.lua)
        record = self.dir / "hello-panel/.red-install.json"
        saved = record.read_bytes()
        text = self.manifest.read_text()
        for old, new in [
            ("init.lua", "../bad.lua"),
            ("hello-panel", "other"),
            ("0.23.0", "0.24.0"),
        ]:
            self.manifest.write_text(text.replace(old, new))
            result = self.cli("update", "hello-panel", check=False)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(record.read_bytes(), saved)
        self.manifest.write_text(text)
        (self.lua / "init.lua").write_text("syntax error !")
        self.assertNotEqual(
            self.cli("update", "hello-panel", check=False).returncode, 0
        )
        self.assertEqual(record.read_bytes(), saved)

    def test_installed_rpc_and_data_purge(self):
        rpc = self.root / "rpc"
        shutil.copytree(ROOT / "tests/rpc-hello", rpc)
        self.cli("install", "--path", rpc)
        self.assertIn("JSON-RPC", self.cli("list").stdout)
        e = self.editor()
        e.sees("Loaded rpc-hello")
        e.send(":RpcStorage\r")
        e.sees("Persistent RPC count: 1")
        e.quit()
        self.cli("remove", "rpc-hello")
        self.cli("install", "--path", rpc)
        e = self.editor()
        e.sees("Loaded rpc-hello")
        e.send(":RpcStorage\r")
        e.sees("Persistent RPC count: 2")
        e.quit()
        self.cli("remove", "--purge", "rpc-hello")
        self.assertFalse(
            list((self.root / "state/red-k1").glob("plugin-rpc-hello.*.json"))
        )
        self.assertTrue((rpc / "plugin.py").exists())

    def test_language_pack_uses_local_queries_and_cannot_self_approve(self):
        self.manifest.write_text(
            '[plugin]\nid="sample-language"\nname="Sample"\nversion="0.1.0"\nred_api="^0.23.0"\n'
            '[languages.extra]\nextensions=["extra"]\n[languages.extra.grammar]\nbuiltin="json"\nindents=["indent.scm"]\n'
        )
        (self.lua / "indent.scm").write_text('"{" @indent.begin\n"}" @indent.end')
        self.cli("install", "--path", self.lua)
        (self.root / "test.extra").write_text("{}\n")
        result = subprocess.run(
            [BINARY, "language", "detect", "--json", "test.extra"],
            cwd=self.root,
            env=self.env,
            text=True,
            capture_output=True,
            check=True,
        )
        self.assertEqual(json.loads(result.stdout)["highlighter"], "extra")
        self.manifest.write_text(self.manifest.read_text() + "trusted=true\n")
        self.assertNotEqual(
            self.cli("update", "sample-language", check=False).returncode, 0
        )
        self.assertFalse((self.dir.parent / "trusted-grammars.json").exists())
