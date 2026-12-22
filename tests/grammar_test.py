"""Native grammars must be explicitly approved and immutable when loaded."""

from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from terminal_test import BINARY, Editor, ROOT


class GrammarTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="red-grammar-")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.config = self.root / "config/red-k1"
        self.config.mkdir(parents=True)
        self.store = self.config / "trusted-grammars.json"
        self.env = dict(
            HOME=str(self.root),
            XDG_CONFIG_HOME=str(self.root / "config"),
            PATH="/usr/bin:/bin",
        )

    def cli(self, *args, check=True):
        p = subprocess.run(
            [BINARY, *args],
            cwd=self.root,
            env=self.env,
            timeout=15,
            text=True,
            capture_output=True,
        )
        if check:
            self.assertEqual(p.returncode, 0, p.stderr)
        else:
            self.assertNotEqual(p.returncode, 0)
        return p

    def fixture(self, trust=False):
        # Compile only the already checksum-pinned parser used by the main build.
        deps = json.loads((ROOT / "vendor/sources.json").read_text())
        dep = next(item for item in deps if item["name"] == "tree-sitter-json")
        src = ROOT / ".cache/sources" / dep["checksum"][:16]
        parser = src / f'tree-sitter-json-{dep["version"]}/src/parser.c'
        mac = sys.platform == "darwin"
        output = self.config / ("example.dylib" if mac else "example.so")
        subprocess.run(
            ["cc", "-dynamiclib" if mac else "-shared", "-fPIC", parser, "-o", output],
            check=True,
            cwd=self.root,
            timeout=60,
        )
        (self.config / "config.toml").write_text(
            '[languages.sample]\nextensions=[".ACME"]\naliases=["custom"]\n'
            'shebangs=["sample-runtime"]\nindent_width=3\n'
            "[languages.sample.grammar]\n"
            f'path="{output.name}"\n'
            'symbol="tree_sitter_json"\nindents=["indent.scm"]\n'
            'highlights=["highlight.scm"]\ntextobjects=["objects.scm"]\n'
            f"trusted={str(trust).lower()}\n"
        )
        (self.config / "highlight.scm").write_text("(number) @comment\n")
        (self.config / "objects.scm").write_text("(object) @function.around\n")
        (self.config / "indent.scm").write_text(
            '["[" "{"] @indent.begin\n["]" "}"] @indent.end\n'
        )
        return output

    def test_explicit_trust_cache_and_revoke(self):
        path = self.fixture()
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        self.assertIn("not approved", self.cli("--check-config", check=False).stderr)
        self.assertFalse(self.store.exists())
        self.assertIn(digest, self.cli("language", "trust", "sample").stdout)
        self.assertEqual(self.store.stat().st_mode & 0o777, 0o600)
        self.assertEqual(
            json.loads(self.store.read_bytes())["grammars"], {str(path): digest}
        )
        self.cli("--check-config")
        cached = self.config / "grammar-cache" / (digest + path.suffix)
        self.assertEqual(cached.read_bytes(), path.read_bytes())
        self.assertEqual(cached.stat().st_mode & 0o777, 0o500)
        cached.chmod(0o600)
        cached.write_bytes(b"unexpected cache change")
        self.assertIn("approved digest", self.cli("--check-config", check=False).stderr)
        self.cli("language", "untrust", path)
        self.assertEqual(json.loads(self.store.read_bytes())["grammars"], {})
        self.assertIn("not approved", self.cli("--check-config", check=False).stderr)

    def test_consent_is_bound_to_the_original_file(self):
        path = self.fixture(trust=True)
        self.cli("--check-config")
        approved = self.store.read_bytes()
        path.write_bytes(b"other bytes")
        self.assertIn("changed since", self.cli("--check-config", check=False).stderr)
        self.assertEqual(self.store.read_bytes(), approved)

    def test_parallel_trust_updates_preserve_all_paths(self):
        files = [self.root / f"test-{n}" for n in range(6)]
        for item in files:
            item.write_text(item.name)
        with ThreadPoolExecutor(max_workers=4) as pool:
            list(pool.map(lambda path: self.cli("language", "trust", path), files))
        data = json.loads(self.store.read_bytes())["grammars"]
        self.assertEqual(set(data), set(map(str, files)))
        self.cli("language", "untrust", files[-1])
        self.assertEqual(len(json.loads(self.store.read_bytes())["grammars"]), 5)
        self.store.write_bytes(b"broken")
        self.cli("language", "trust", files[-1], check=False)
        self.assertEqual(self.store.read_bytes(), b"broken")

    def test_trusted_parser_controls_rendering_and_indentation(self):
        self.fixture(trust=True)
        target = self.root / "demo.acme"
        target.write_text('{"answer": 42}\n')
        self.assertEqual(
            json.loads(self.cli("language", "detect", "--json", target).stdout)[
                "highlighter"
            ],
            "sample",
        )
        spec = self.root / "sample.json"
        spec.write_text(
            json.dumps(
                [
                    dict(
                        name="custom",
                        language="custom",
                        source="{\n\n}",
                        line=1,
                        expected=3,
                        width=3,
                    )
                ]
            )
        )
        self.cli("language", "check-indent", spec)
        (self.config / "themes").mkdir()
        (self.config / "themes/fixture.json").write_text(
            '{"type":"dark","colors":{"descriptionForeground":"#123456"},"tokenColors":[]}'
        )
        e = Editor(self.root, ["-c", "theme=fixture.json", "demo.acme"])
        self.addCleanup(e.close)
        e.sees("answer")
        self.assertRegex(e.raw, rb"18;52;86[^\x1b]*42")
        e.send("0a\r")
        e.send("\x1b")
        e.quit(":wq\r")
        self.assertEqual(target.read_text(), '{\n   "answer": 42}\n')
        (self.config / "indent.scm").write_text("(object) @indent.typo")
        self.assertIn(
            "indentation query", self.cli("--check-config", check=False).stderr
        )

    def test_bundled_alias_needs_no_native_permission(self):
        (self.config / "config.toml").write_text(
            '[languages.sample]\nfilenames=["SPECIAL"]\n[languages.sample.grammar]\nbuiltin="json"\n'
        )
        (self.root / "SPECIAL").write_text("{}")
        info = self.cli("language", "detect", "--json", "SPECIAL")
        self.assertEqual(json.loads(info.stdout)["highlighter"], "sample")
        self.assertFalse(self.store.exists())
