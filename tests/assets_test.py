"""Exercise embedded assets with no checkout in the process's working directory."""

import json
from pathlib import Path
import subprocess
import tempfile
import unittest

from terminal_test import BINARY, Editor, ROOT


class RuntimeTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="rka")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.user = self.root / "config/red-k1"
        self.runtime = self.root / "external"
        self.env = dict(
            HOME=temp.name,
            XDG_CONFIG_HOME=str(self.user.parent),
            RED_RUNTIME=str(self.runtime),
            PATH="/usr/bin:/bin",
        )

    def cli(self, *args, check=True):
        return subprocess.run(
            [BINARY, *args],
            env=self.env,
            cwd=self.root,
            check=check,
            timeout=10,
            capture_output=True,
            text=True,
        )

    def test_runtime_listing_and_precedence(self):
        first = self.cli("--runtime-files").stdout
        self.assertEqual(first.count("embedded\n"), 147)
        settings = {"colors": {"editor.background": "#182736"}, "tokenColors": []}
        path = self.runtime / "themes/red.json"
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps(settings))
        self.cli("--eject", "red.json")
        override = self.user / "themes/red.json"
        self.assertEqual(override.read_bytes(), path.read_bytes())
        override.write_text('{"colors":{"editor.background":"#183858"},"tokenColors":[]}')
        self.assertNotEqual(self.cli("--eject", "red.json", check=False).returncode, 0)
        self.assertRegex(
            self.cli("--runtime-files").stdout,
            r"red\.json +user +\(shadows runtime, embedded\)",
        )
        app = Editor(self.root, [], self.env)
        self.addCleanup(app.close)
        app.wait(lambda: app.frames > 0)
        self.assertIn(b"24;56;88", app.raw)
        app.quit()
        self.cli("--eject-force", "themes/red.json")
        self.assertEqual(override.read_bytes(), path.read_bytes())

    def test_module_closure_and_legacy_spelling(self):
        self.cli("--eject", "plugins/neotree.hk")
        plugin = self.user / "plugins"
        for original in (ROOT / "runtime/plugins").glob("neotree*/**/*.lua"):
            relative = original.relative_to(ROOT / "runtime/plugins")
            self.assertEqual((plugin / relative).read_bytes(), original.read_bytes())
        self.assertTrue((plugin / "neotree/navigation.lua").exists())
        self.assertTrue((plugin / "neotree.lua").exists())
        (plugin / "neotree.lua").rename(plugin / "neotree.hk")
        self.assertRegex(
            self.cli("--runtime-files").stdout,
            r"neotree\.hk +user +\(shadows embedded\)",
        )

    def test_preflight_leaves_existing_modules_untouched(self):
        module = self.user / "plugins/git/commands.lua"
        module.parent.mkdir(parents=True)
        module.write_text("-- local\n")
        self.assertNotEqual(self.cli("--eject", "git.lua", check=False).returncode, 0)
        self.assertEqual(module.read_text(), "-- local\n")
        self.assertFalse((self.user / "plugins/git.lua").exists())
        self.assertEqual(list(module.parent.iterdir()), [module])

    def test_rejects_escape_and_symlink_destinations(self):
        destination = self.user / "themes"
        destination.mkdir(parents=True)
        other = self.root / "other"
        other.write_text("unchanged")
        (destination / "red.json").symlink_to(other)
        for name in [
            "red.json",
            "../red.json",
            "plugins/../git.lua",
            "themes/sub/red.json",
            "/absolute.json",
            "themes/git.lua",
            "../../.ssh/foo.lua",
        ]:
            with self.subTest(name=name):
                self.assertNotEqual(
                    self.cli("--eject-force", name, check=False).returncode, 0
                )
        self.assertEqual(other.read_text(), "unchanged")
