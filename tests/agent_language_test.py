"""Run the editor and Agent against independent local protocol fixtures."""

import json
from pathlib import Path
import sys

from agent_language_fixture import point
from agent_tools_test import AgentFixture, request


SOURCE = "fn demo() {\n  let x = 5;\n}\n"
EXTRA = "demo();\n"
FIXTURE = Path(__file__).with_name("agent_language_fixture.py").resolve()


def setup_server(root, cfg, case):
    cfg.mkdir(parents=True, exist_ok=True)
    config = cfg / "config.toml"
    text = config.read_text() if config.exists() else ""
    text = text.replace("[lsp]\nenabled = false", "[lsp]\nenabled = true")
    args = [str(FIXTURE), str(root / "language-log"), case]
    config.write_text(text + f"""
[lsp.servers.rust]
language_id = "rust"
file_extensions = ["rs"]
command = {json.dumps(sys.executable)}
args = {json.dumps(args)}
""")
    (root / "main.rs").write_text(SOURCE)
    (root / "extra.rs").write_text(EXTRA)


def events(root, method):
    log = root / "language-log"
    if not log.exists():
        return []
    return [
        msg.get("params", {}) for line in log.read_bytes().split(b"\n")[:-1]
        if (msg := json.loads(line)).get("method") == method
    ]


def status(path):
    return request("lsp_status", path=path)


def diag(scope, **params):
    return request("lsp_diagnostics", scope=scope, **params)


def file(**params):
    return diag("file", path="main.rs", **params)


def extent(start, end):
    return dict(start=point(*start), end=point(*end))


def queries(case):
    if case == "page":
        return [
            file(limit=1), file(offset=1, limit=1, expected_generation=1),
            file(offset=2, limit=1, expected_generation=1), file(offset=3, expected_generation=1),
            file(offset=1, expected_generation=2), file(refresh=True),
            file(source="fixture", severity=1), file(code="unused"),
            file(range=extent((0, 7), (0, 7))), file(range=extent((0, 7), (1, 2))),
            file(range=extent((2, 1), (2, 1))), request("get_editor_state"),
        ]
    if case in ("timeout", "stale", "undo", "redo", "intersect", "above"):
        return [file(), file(refresh=True), file(refresh=True, wait_ms=100), file(), request("get_editor_state")]
    if case == "hidden":
        return [
            file(), request("read_file", path="extra.rs"),
            diag("file", path="extra.rs", refresh=True, wait_ms=200),
            diag("file", path="unknown.rs", refresh=True), diag("file", path="hidden.txt", refresh=True),
            status("extra.rs"), request("get_editor_state"),
        ]
    return [
        status("main.rs"), status("extra.rs"), status("demo.txt"), file(), diag("open_buffers"),
        diag("workspace"), file(severity=2), file(code="42"), file(source="other"), file(limit=1),
        file(range=extent((0, 7), (1, 3))), file(refresh=True, wait_ms=1000),
        file(), request("get_editor_state"),
    ]


def invalid_options():
    return [
        status("demo.txt"), status("dir/notes.txt"), status("missing.rs"), status("hidden.txt"),
        diag("file", path="demo.txt"), diag("open_buffers"), diag("workspace"),
        diag("file", path="missing.txt"), diag("file", path="dir/notes.txt"),
        diag("file"), diag("open_buffers", path="demo.txt"), diag("workspace", refresh=True),
        diag("other"), file(offset=1), file(limit=0), file(limit=101), file(severity=5),
        file(wait_ms=20001), file(expected_generation=100),
        diag("file", path="demo.txt", refresh=True), file(range=extent((1, 2), (0, 0))),
        diag("workspace", range=extent((0, 0), (1, 0))), request("get_editor_state"),
    ]


class LanguageFixture(AgentFixture):
    lsp = True
    mode = "push"

    def configure(self):
        setup_server(self.root, self.root / "config/red-k1", self.mode)

    def open_source(self):
        ed = self.editor
        ed.send(":edit main.rs\r", frame=False)
        ed.wait(lambda: "fn demo" in ed.screen and events(self.root, "textDocument/didOpen"))
        if self.mode not in ("timeout", "pull"):
            ed.sees("first note")


class WorkspaceReportsTest(LanguageFixture):
    mode = "workspace"

    def test_workspace_filters_unopened_sensitive_files_and_related_locations(self):
        self.open_source()
        rows = self.ask(queries(self.mode))
        self.assertEqual(rows[0]["status"], "ready")
        self.assertEqual(rows[1]["status"], "ready")
        self.assertEqual(rows[2]["status"], "unsupported")
        self.assertEqual(rows[4]["total"], 3)
        self.assertEqual(rows[5]["total"], 4)
        self.assertEqual({d["path"] for d in rows[5]["documents"]}, {"main.rs", "extra.rs"})
        self.assertNotIn("private", str(rows[5]))
        self.assertEqual(rows[7]["items"][0]["code"], 42)
        self.assertIsNone(rows[-1]["context"]["diagnostics"][2]["severity"])
        self.assertIn("line 3 Diagnostic: missing type", rows[-1]["context"]["text"])


class MixedReportsTest(LanguageFixture):
    mode = "mixed"

    def test_mixed_refresh_replaces_only_one_channel_and_deduplicates(self):
        self.open_source()
        rows = self.ask(queries(self.mode))
        self.assertEqual(rows[3]["total"], 2)
        self.assertEqual(rows[11]["refresh_status"], "received")
        self.assertEqual(rows[12]["total"], 3)
        self.assertEqual(len(events(self.root, "textDocument/diagnostic")), 1)


class StaleReportsTest(LanguageFixture):
    mode = "stale"

    def test_stale_refresh_is_not_a_clean_report(self):
        self.open_source()
        self.editor.send("iλ")
        self.editor.send("\x1b")
        self.editor.sees("λfn")
        rows = self.ask(queries(self.mode))
        self.assertEqual(rows[0]["items"][0]["range"]["start"]["character"], 4)
        self.assertEqual(rows[0]["documents"][0]["freshness"], "stale")
        self.assertEqual(rows[2]["status"], "timeout")
        self.assertFalse(rows[2]["ok"])
        self.assertEqual(rows[2]["total"], 3)
        self.assertEqual((self.root / "main.rs").read_text(), SOURCE)


class HiddenReportsTest(LanguageFixture):
    mode = "hidden"

    def test_hidden_refresh_does_not_switch_active_buffer(self):
        self.open_source()
        rows = self.ask(queries(self.mode))
        self.assertEqual(rows[2]["refresh_status"], "received")
        self.assertEqual(rows[3]["error"]["code"], "not_found")
        self.assertEqual(rows[-1]["file"], "main.rs")
        self.assertEqual(len(events(self.root, "textDocument/didOpen")), 2)
