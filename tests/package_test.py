"""Exercise local installs without modifying the checkout or the user's config."""

import hashlib
import io
import json
import tarfile
from pathlib import Path
import shutil
import subprocess
import sys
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

    def test_install_without_bindings_preserves_builtin_window_and_motion_prefixes(self):
        manifest = self.manifest.read_text().split("[keymaps.normal]")[0]
        self.manifest.write_text(manifest)
        self.cli("install", "--path", self.lua)
        (self.root / "other.txt").write_text("left\nright\n")
        ed = self.editor()
        ed.send(":vs other.txt\r", frame=False)
        ed.sees("[2/2]")
        ed.send("\x17h", frame=False)
        ed.sees("[1/2]")
        ed.send("\x17l", frame=False)
        ed.sees("[2/2]")
        ed.send("G", frame=False)
        ed.sees("2:1")
        ed.send("gg", frame=False)
        ed.sees("1:1")
        ed.send("i!", frame=False)
        ed.sees("!left")
        ed.send("\x1b", frame=False)
        ed.sees("NORMAL")
        ed.quit(":wqa!\r")
        self.assertEqual((self.root / "file.txt").read_text(), "first\n")
        self.assertEqual((self.root / "other.txt").read_text(), "!left\nright\n")

    def catalog(
        self, *, bad_path=None, link=False, wrong_size=False, wrong_digest=False
    ):
        # Transfer fixtures are local. Use the production gzip and archive reader.
        curl = self.root / "curl"
        curl.write_text(
            '#!/bin/sh\ncase "$@" in\n'
            '*test-catalog.json) cat "$HOME/catalog.json" ;;\n'
            '*) cat "$HOME/package.tgz" ;;\nesac\n'
        )
        curl.chmod(0o755)
        self.env["PATH"] = f"{self.root}:/usr/bin:/bin"
        name = "language-test"
        archive = self.root / "package.tgz"
        with tarfile.open(archive, "w:gz", format=tarfile.USTAR_FORMAT) as stream:

            def add(path, data):
                info = tarfile.TarInfo(path)
                info.size = len(data)
                stream.addfile(info, io.BytesIO(data))

            add(
                "red-plugin.toml",
                b'[plugin]\nid="language-test"\nname="Language"\nversion="1.2.3"\n'
                b'red_api="^0.23.0"\n[languages.demo]\nextensions=["demo"]\n'
                b'[languages.demo.grammar]\nbuiltin="json"\n',
            )
            add("LICENSE", b"example")
            if bad_path:
                add(bad_path, b"rejected")
            if link:
                info = tarfile.TarInfo("other")
                info.type = tarfile.SYMTYPE
                info.linkname = "../outside"
                stream.addfile(info)
        payload = archive.read_bytes()
        artifact = dict(
            url="https://github.com/example/demo/releases/download/test/file.tar.gz",
            sha256="0" * 64 if wrong_digest else hashlib.sha256(payload).hexdigest(),
            size=len(payload) + int(wrong_size),
        )
        package = dict(
            id=name,
            name="Language",
            version="1.2.3",
            license="MIT",
            red_api="^0.23.0",
            resolved_commit="1" * 40,
            tier="curated",
            description="demo",
            repository="example/demo",
            source_path="pack",
            languages=["demo"],
            artifacts={
                platform: artifact
                for platform in ("aarch64-apple-darwin", "x86_64-unknown-linux-gnu")
            },
        )
        (self.root / "catalog.json").write_text(
            json.dumps(dict(schema_version=1, packages=[package]))
        )
        self.env["RED_PLUGIN_CATALOG_URL"] = (
            "https://github.com/example/demo/test-catalog.json"
        )

    def dismiss_manager(self, ed):
        # A catalog update can paint another picker frame before the terminal
        # decodes Escape. Wait for the editor before sending the next command.
        ed.send("\x1b")
        ed.wait(lambda: "Language packs" not in ed.screen and "NORMAL" in ed.lines.get(ed.rows - 1, ""))

    def manager(self):
        (self.root / "active.demo").write_text("{}\n")
        ed = Editor(self.root, ["-c", "lsp.enabled=false", "active.demo"], self.env)
        self.addCleanup(ed.close)
        ed.sees("NORMAL")
        ed.send(":plugins\r")
        ed.sees("Language packs")
        return ed

    def test_manager_installs_catalog_and_reloads_the_language(self):
        self.catalog()
        ed = self.manager()
        ed.sees("1 pack")
        ed.send("curated\r")
        ed.sees("Install language pack")
        ed.send("\r")
        ed.sees("Language definitions reloaded.")
        record = self.dir / "language-test/.red-install.json"
        self.assertEqual(json.loads(record.read_text())["source"]["kind"], "catalog")
        self.dismiss_manager(ed)
        self.assertIn("demo", ed.lines[25])
        ed.quit()

    def test_manager_rejects_changed_release_after_choosing(self):
        self.catalog()
        ed = self.manager()
        ed.sees("1 pack")
        ed.send("language-test\r")
        ed.sees("No native grammar approval required")
        file = self.root / "catalog.json"
        changed = json.loads(file.read_text())
        changed["packages"][0]["resolved_commit"] = "a" * 40
        file.write_text(json.dumps(changed))
        ed.send("\r")
        ed.sees("Catalog entry changed")
        self.assertFalse((self.dir / "language-test").exists())
        self.dismiss_manager(ed)
        ed.quit()

    def test_manager_confirmation_only_covers_the_displayed_grammar(self):
        self.catalog()
        self.manifest.write_text(
            '[plugin]\nid="local-grammar"\nname="Local grammar"\nversion="0.1.0"\nred_api="^0.23.0"\n'
            '[languages.extra]\nextensions=["extra"]\n'
            '[languages.extra.grammar]\npath="grammar.so"\n'
        )
        native = self.lua / "grammar.so"
        native.write_bytes(b"fixture text, not a binary")
        digest = hashlib.sha256(native.read_bytes()).hexdigest()
        self.cli("install", "--path", self.lua)
        ed = self.manager()
        ed.sees("1 pack")
        ed.send("local-grammar\r")
        ed.sees("Approve native grammar")
        ed.send("approve\r")
        ed.sees("Current SHA-256")
        ed.sees(digest)
        trust = self.dir.parent / "trusted-grammars.json"
        ed.send("\r")
        ed.sees("Current SHA-256")
        self.assertFalse(trust.exists())
        native.write_bytes(b"changed between review and confirmation")
        ed.send("y")
        ed.sees("Native grammar changed")
        self.assertFalse(trust.exists())
        self.dismiss_manager(ed)
        ed.quit()

    def test_finished_install_does_not_replace_a_new_command(self):
        self.catalog()
        curl = self.root / "curl"
        curl.write_text(curl.read_text().replace(
            '*) cat "$HOME/package.tgz"',
            '*) touch "$HOME/downloading"; while [ ! -e "$HOME/ready" ]; do sleep 0.05; done; cat "$HOME/package.tgz"',
        ))
        ed = self.manager()
        ed.sees("1 pack")
        ed.send("curated language-test\r")
        ed.sees("Install language pack")
        ed.send("\r")
        ed.wait(lambda: (self.root / "downloading").exists(), timeout=10)
        ed.send(":file draft")
        ed.sees(":file draft")
        (self.root / "ready").touch()
        ed.wait(lambda: (self.dir / "language-test/.red-install.json").exists(), timeout=10)
        ed.wait(lambda: "demo" in ed.lines[25] and ":file draft" in ed.screen)
        ed.send("-still-typing")
        ed.sees(":file draft-still-typing")
        ed.send("\x1b")
        ed.sees("NORMAL")
        ed.send(":messages\r")
        ed.sees("Installed Language")
        ed.send("\x1b")
        ed.quit()

    def test_manager_unavailable_target_and_prior_api(self):
        self.catalog()
        data = json.loads((self.root / "catalog.json").read_text())
        package = data["packages"][0]
        package["red_api"] = "^0.19.0"
        package["artifacts"] = {"unsupported": next(iter(package["artifacts"].values()))}
        (self.root / "catalog.json").write_text(json.dumps(data))
        ed = self.manager()
        ed.sees("1 pack")
        ed.sees("Unavailable on this platform")
        ed.send("language-test\r")
        ed.sees("Language pack `language-test` is unavailable for")
        ed.sees("Add custom source")
        self.assertFalse((self.dir / "language-test").exists())
        self.dismiss_manager(ed)
        ed.quit()

    def test_manager_reports_unavailable_api_without_installing(self):
        self.catalog()
        file = self.root / "catalog.json"
        data = json.loads(file.read_text())
        data["packages"][0]["red_api"] = "^99.0.0"
        file.write_text(json.dumps(data))
        ed = self.manager()
        ed.sees("Requires Red API ^99.0.0")
        ed.send("language-test\r")
        ed.sees("requires Red API `^99.0.0`")
        ed.sees("Add custom source")
        self.assertFalse((self.dir / "language-test").exists())
        self.dismiss_manager(ed)
        ed.quit()

    def test_manager_shows_missing_tools_without_executing_them(self):
        self.catalog()
        file = self.root / "catalog.json"
        data = json.loads(file.read_text())
        tool = self.root / "present-tool"
        tool.write_text('#!/bin/sh\ntouch "$HOME/executed"\n')
        tool.chmod(0o755)
        data["packages"][0]["requirements"] = [
            dict(command="present-tool", purpose="Available command"),
            dict(command="absent-lsp", purpose="Language server"),
            dict(command="no-fmt", purpose="Formatting", optional=True),
        ]
        file.write_text(json.dumps(data))
        ed = self.manager()
        ed.sees("1 pack")
        ed.send("absent-lsp\r")
        ed.sees("Missing absent-lsp required, no-fmt optional")
        self.assertFalse((self.root / "executed").exists())
        ed.sees("Back to language packs")
        ed.send("back\r")
        ed.sees("Language packs")
        self.assertFalse((self.dir / "language-test").exists())
        self.dismiss_manager(ed)
        ed.quit()

    def test_manager_cancel_never_installs_or_prompts_again(self):
        self.catalog()
        ed = self.manager()
        ed.sees("1 pack")
        ed.send("curated\r")
        ed.sees("Install language pack")
        ed.sees("Curated · v1.2.3 · demo · Tools ready")
        ed.sees("Back to language packs")
        ed.send("back\r")
        ed.sees("Language packs")
        self.dismiss_manager(ed)
        ed.send("iTyped")
        ed.sees("Typed{}")
        self.assertFalse((self.dir / "language-test").exists())
        ed.send("\x1b")
        ed.quit()

    def test_manager_distinguishes_catalog_upgrades_from_local_id_collisions(self):
        self.catalog()
        self.cli("install", "--catalog", "language-test")
        catalog = self.root / "catalog.json"
        data = json.loads(catalog.read_text())
        data["packages"][0]["version"] = "1.12.0"
        catalog.write_text(json.dumps(data))
        ed = self.manager()
        ed.sees("1 pack")
        ed.sees("Curated · v1.2.3 → v1.12.0")
        self.dismiss_manager(ed)
        ed.quit()
        self.cli("remove", "language-test")
        self.manifest.write_text(
            '[plugin]\nid="language-test"\nname="Local"\nversion="0.1.0"\nred_api="^0.23.0"\n'
            '[languages.local]\nextensions=["local"]\n'
        )
        self.cli("install", "--path", self.lua)
        ed = self.manager()
        ed.sees("1 pack")
        ed.sees("Custom · v0.1.0 · Enabled")
        ed.sees("Custom v0.1.0 installed")
        self.assertNotIn("→ v1.12.0", ed.screen)
        ed.send("curated\r")
        ed.sees("Replaces custom install")
        ed.send("back\r")
        ed.sees("Custom · v0.1.0 · Enabled")
        self.assertIn("0.1.0", self.cli("list").stdout)
        self.dismiss_manager(ed)
        ed.quit()

    def test_catalog_update_fails_closed_on_bad_archives(self):
        self.catalog()
        self.assertIn("language-test", self.cli("catalog").stdout)
        self.cli("install", "--catalog", "language-test")
        folder = self.dir / "language-test"
        record = folder / ".red-install.json"
        self.assertEqual((folder / "LICENSE").read_bytes(), b"example")
        original = record.read_bytes()
        for scenario in (
            dict(bad_path="../outside"),
            dict(bad_path="LICENSE"),
            dict(bad_path=".red-install.json"),
            dict(link=True),
            dict(wrong_digest=True),
            dict(wrong_size=True),
        ):
            with self.subTest(scenario=scenario):
                self.catalog(**scenario)
                failed = self.cli("update", "language-test", check=False)
                self.assertNotEqual(failed.returncode, 0)
                self.assertEqual(record.read_bytes(), original)
                self.assertFalse((self.dir / "outside").exists())
                self.assertFalse(list(self.dir.glob(".red-stage-*")))
        self.catalog()
        self.cli("update", "language-test")
        self.cli("remove", "language-test")
        self.assertFalse(folder.exists())

    def test_verified_artifact_and_failed_update(self):
        self.catalog()
        artifact = self.root / "package.tgz"
        artifact.write_bytes(b"fixture grammar")
        checksum = hashlib.sha256(artifact.read_bytes()).hexdigest()
        machine = (
            "aarch64-apple-darwin"
            if sys.platform == "darwin"
            else "x86_64-unknown-linux-gnu"
        )
        self.manifest.write_text(
            '[plugin]\nid="lang"\nname="Test"\nversion="0.1.0"\nred_api="^0.23.0"\n'
            f"[languages.custom.grammar.targets.{machine}]\n"
            'url="https://github.com/example/demo/release"\n'
            f'sha256="{checksum}"\n'
        )
        self.cli("install", "--path", self.lua)
        (dest,) = (self.lua / ".red/grammars" / machine).glob("custom.*")
        self.assertEqual(dest.read_bytes(), b"fixture grammar")
        self.assertFalse((self.dir.parent / "trusted-grammars.json").exists())
        artifact.write_bytes(b"different bytes")
        result = self.cli("update", "lang", "--trust-native-grammars", check=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(dest.read_bytes(), b"fixture grammar")
        self.assertFalse((self.dir.parent / "trusted-grammars.json").exists())

    def test_local_lifecycle_and_activation(self):
        self.assertEqual(self.cli("list").stdout, "No external plugins installed.\n")
        self.cli("install", "--path", self.lua)
        record = self.dir / "hello-panel/.red-install.json"
        self.assertEqual(json.loads(record.read_text())["package_root"], str(self.lua))
        e = self.editor()
        e.send(" H")
        e.dismiss_panel("Hello from a package")
        e.quit()
        self.assertEqual((self.root / "file.txt").read_bytes(), b"first\n")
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
        e.sees('× unknown command "HelloPanel"')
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
        # A file:saved subscription does not start this plugin on launch.
        # Its first invocation must run once the worker is ready.
        e.send(":RpcStorage\r")
        e.sees("Persistent RPC count: 1")
        e.send(":w\r")
        e.saved(self.root / "file.txt")
        e.send(":RpcLastEvent\r")
        e.sees("Last RPC event: file:saved")
        e.quit()
        self.cli("remove", "rpc-hello")
        self.cli("install", "--path", rpc)
        e = self.editor()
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
        (self.dir.parent / "config.toml").write_text("[languages.extra]\ntabstop=2\n")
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
