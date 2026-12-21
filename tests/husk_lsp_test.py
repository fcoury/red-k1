"""Husk language server tests over length-prefixed JSON-RPC."""

import json
from pathlib import Path
import subprocess
import tempfile
import unittest

from terminal_test import BINARY, Editor

SOURCE = """// Test docs
fn add(a:i32,b:i32) -> i32 {
a+b
}
fn main() -> i32 {
    let n = 42;
    add(n, 5)
}
"""


def position(line, column):
    return {"line": line, "character": column}


def extent(line, start, end):
    return {"start": position(line, start), "end": position(line, end)}


def conversation(root, source=SOURCE):
    rows = []
    document = {"uri": (root / "demo.hk").as_uri()}

    def message(method, params, request=True):
        msg = {"jsonrpc": "2.0", "method": method, "params": params}
        if request:
            msg["id"] = len(rows)
        rows.append(msg)

    message("initialize", {"rootUri": root.as_uri(), "capabilities": {}})
    message("initialized", {}, False)
    item = {**document, "languageId": "husk", "version": 1, "text": source}
    message("textDocument/didOpen", {"textDocument": item}, False)
    params = {
        "textDocument": document,
        "options": {"tabSize": 2, "insertSpaces": True},
        "range": {"start": position(0, 0), "end": position(8, 0)},
        "positions": [position(6, 6)],
        "context": {"includeDeclaration": True},
        "newName": "sum",
    }
    for key in (
        "hover",
        "signatureHelp",
        "definition",
        "references",
        "documentHighlight",
        "prepareRename",
        "rename",
        "documentSymbol",
        "semanticTokens/full",
        "inlayHint",
        "foldingRange",
        "selectionRange",
        "codeAction",
        "formatting",
        "rangeFormatting",
        "prepareCallHierarchy",
        "diagnostic",
        "completion",
        "typeDefinition",
        "declaration",
        "implementation",
    ):
        cursor = position(6, 10 if key == "signatureHelp" else 6)
        message("textDocument/" + key, {**params, "position": cursor})
    message("workspace/symbol", {"query": "add"})
    message("workspace/diagnostic", {})
    for op, name in [("incomingCalls", "add"), ("outgoingCalls", "main")]:
        data = {"symbolId": f"crate::demo::Function::{name}"}
        message("callHierarchy/" + op, {"item": {"data": data}})
    message(
        "textDocument/didChange",
        {
            "textDocument": {**document, "version": 2},
            "contentChanges": [{"range": extent(5, 14, 15), "text": ""}],
        },
        False,
    )
    message("textDocument/codeAction", params)
    message("textDocument/didClose", {"textDocument": document}, False)
    message("shutdown", {})
    message("exit", {}, False)
    return rows


def exchange(root, messages, binary=BINARY):
    methods = {msg["id"]: msg["method"] for msg in messages if "id" in msg}
    request = bytearray()
    for msg in messages:
        payload = json.dumps(msg, ensure_ascii=False).encode()
        request.extend(f"Content-Length: {len(payload)}\r\n\r\n".encode())
        request.extend(payload)
    # macOS pipes can block the writer in both processes when request
    # and response batches exceed the pipe buffers at the same time.
    # Replay the transcript on stdin while collecting stdout continuously.
    with tempfile.TemporaryFile(dir=root) as stream:
        stream.write(request)
        stream.seek(0)
        proc = subprocess.run(
            [binary, "husk", "lsp", "--stdio"],
            stdin=stream,
            env={"HOME": str(root), "PATH": "/usr/bin:/bin"},
            cwd=root,
            timeout=12,
            capture_output=True,
            check=True,
        )
    responses = []
    data = proc.stdout
    while data:
        header, data = data.split(b"\r\n\r\n", 1)
        length = int(header.split(b": ")[1])
        msg = json.loads(data[:length])
        data = data[length:]
        key = methods[msg["id"]] if "id" in msg else msg["method"]
        responses.append((key, msg))
    return responses


class ServerTest(unittest.TestCase):
    def setUp(self):
        home = tempfile.TemporaryDirectory(prefix="red-husk-")
        self.addCleanup(home.cleanup)
        self.root = Path(home.name).resolve()
        self.path = self.root / "demo.hk"
        self.doc = {"uri": self.path.as_uri()}

    def test_features(self):
        responses = exchange(self.root, conversation(self.root))
        self.assertEqual(len(responses), 31)
        data = {k.split("/")[-1]: m.get("result") for k, m in responses}
        self.assertEqual(
            data["initialize"]["capabilities"]["positionEncoding"], "utf-16"
        )
        self.assertEqual(data["definition"]["range"], extent(1, 3, 6))
        self.assertEqual(data["declaration"], data["definition"])
        self.assertIn(
            "fn add(a: i32, b: i32) -> i32", data["hover"]["contents"]["value"]
        )
        self.assertEqual(data["signatureHelp"]["activeParameter"], 1)
        self.assertEqual(len(data["references"]), 2)
        self.assertEqual(data["completion"]["items"][0]["insertText"], "add(${1})")
        self.assertEqual(len(data["rename"]["changes"][self.doc["uri"]]), 2)
        self.assertEqual(data["incomingCalls"][0]["from"]["name"], "main")
        self.assertEqual(data["outgoingCalls"][0]["to"]["name"], "add")
        self.assertEqual(data["inlayHint"][0]["label"], ": i32")
        self.assertEqual(data["selectionRange"][0]["range"], extent(6, 4, 7))
        self.assertIn("\n  a+b\n", data["formatting"][0]["newText"])
        diagnostics = [
            r["params"]["diagnostics"]
            for _, r in responses
            if r.get("method") == "textDocument/publishDiagnostics"
        ]
        self.assertEqual(diagnostics[0], [])
        self.assertEqual(diagnostics[1][0]["code"], "HUSK-P0001")
        self.assertEqual(diagnostics[2], [])
        self.assertFalse(self.path.exists())

    def test_unsaved_utf16_change_and_reopen(self):
        disk = "fn saved() {}\n"
        self.path.write_text(disk)
        source = 'fn main() { let s = "💡"; saved(); }\n'
        prefix = source.index("saved") + 1
        rows = conversation(self.root, source)
        first = rows[:3]
        change = {
            "textDocument": {**self.doc, "version": 2},
            "contentChanges": [
                {"range": extent(0, prefix, prefix + 5), "text": "other"},
                {"range": extent(0, prefix + 5, prefix + 5), "text": "_value"},
            ],
        }
        first.append(
            {"jsonrpc": "2.0", "method": "textDocument/didChange", "params": change}
        )
        first.append(
            {
                "id": 4,
                "jsonrpc": "2.0",
                "method": "textDocument/formatting",
                "params": {"textDocument": self.doc, "options": {"tabSize": 2}},
            }
        )
        first.append(rows[-3])
        first.append(
            {
                "id": 6,
                "jsonrpc": "2.0",
                "method": "textDocument/documentSymbol",
                "params": {"textDocument": self.doc},
            }
        )
        responses = exchange(self.root, first + rows[-2:])
        diagnostic = [
            msg["params"]
            for key, msg in responses
            if key == "textDocument/publishDiagnostics"
            and msg["params"].get("version") == 2
        ][0]
        self.assertIn("other_value", diagnostic["diagnostics"][0]["message"])
        symbols = dict(responses)["textDocument/documentSymbol"]["result"]
        self.assertEqual(symbols[0]["name"], "saved")
        self.assertEqual(self.path.read_text(), disk)

    def test_editor_starts_bundled_server_without_path_entry(self):
        config = self.root / "config/red-k1/config.toml"
        config.parent.mkdir(parents=True)
        config.write_text('[formatting]\nprovider="lsp"\non_save=false\n')
        source = 'fn main() {\nstd::println("💡");\n}\n'
        self.path.write_text(source)
        editor = Editor(self.root, ["-c", "k1_lsp_commands=true", self.path.name])
        self.addCleanup(editor.close)
        editor.sees("language server ready")
        editor.send(":format\r")
        editor.sees("language server edits")
        self.assertEqual(self.path.read_text(), source)
        editor.send("u")
        editor.send("\x12")
        editor.quit(":wq\r")
        self.assertEqual(self.path.read_text(), source.replace("\nstd", "\n    std"))

    def organize(self, source):
        rows = conversation(self.root, source)
        request = {
            "jsonrpc": "2.0",
            "id": 3,
            "method": "textDocument/codeAction",
            "params": {
                "textDocument": self.doc,
                "range": extent(0, 0, 0),
                "context": {"diagnostics": [], "only": ["source.organizeImports"]},
            },
        }
        result = dict(exchange(self.root, rows[:3] + [request] + rows[-2:]))
        actions = result["textDocument/codeAction"]["result"]
        if not actions:
            return source, 0
        self.assertEqual(len(actions), 1)
        self.assertEqual(actions[0]["kind"], "source.organizeImports")
        changes = actions[0]["edit"]["changes"]
        self.assertEqual(list(changes), [self.doc["uri"]])
        edits = changes[self.doc["uri"]]

        def offset(pos):
            lines = source.splitlines(keepends=True)
            row, units = pos["line"], pos["character"]
            prefix = "".join(lines[:row])
            line = lines[row] if row < len(lines) else ""
            part = line.encode("utf-16-le")[: units * 2].decode("utf-16-le")
            return len(prefix) + len(part)

        # LSP ranges all refer to the original text, including when an earlier
        # group shrinks. Applying in reverse order keeps those offsets valid.
        spans = [
            (offset(e["range"]["start"]), offset(e["range"]["end"]), e["newText"])
            for e in edits
        ]
        updated = source
        boundary = len(source)
        for start, end, replacement in sorted(spans, reverse=True):
            self.assertLessEqual(start, end)
            self.assertLessEqual(end, boundary)
            updated = updated[:start] + replacement + updated[end:]
            boundary = start
        return updated, len(edits)

    def test_imports_never_span_unrelated_content(self):
        for separator in (
            "fn must_survive() {}\n",
            "// unrelated 💡\n",
            "\n",
            "use crate::w; // keep the note\n",
            "struct Keep { id: i32 }\n",
        ):
            with self.subTest(separator=separator):
                source = f"use crate::z;\n{separator}use crate::a;\n"
                self.assertEqual(self.organize(source), (source, 0))

    def test_sort_each_group_preserving_line_endings_and_final_newline(self):
        for newline in ("\n", "\r\n"):
            for final in ("", newline):
                for between in ("\n", "fn keep() {}\n", "// group two 💡\n"):
                    barrier = between.replace("\n", newline)
                    source = (
                        "use crate::z;\nuse crate::a;\nuse crate::z;\n".replace(
                            "\n", newline
                        )
                        + barrier
                        + "\tuse crate::c;\n\tuse crate::b;".replace("\n", newline)
                        + final
                    )
                    expected = (
                        "use crate::a;\nuse crate::z;\n".replace("\n", newline)
                        + barrier
                        + "\tuse crate::b;\n\tuse crate::c;".replace("\n", newline)
                        + final
                    )
                    with self.subTest(newline=newline, final=final, between=between):
                        self.assertEqual(self.organize(source), (expected, 2))
                        self.assertEqual(self.organize(expected), (expected, 0))

    def test_inline_and_mixed_indent_groups(self):
        for source, expected in (
            ("use z;  use a;\n", "use a;  use z;\n"),
            ("\tuse z;  \r\n    use a;", "\tuse a;  \r\n    use z;"),
            ("use z::{A, B};\nuse a::*;", "use a::*;\nuse z::{A, B};"),
        ):
            with self.subTest(source=source):
                self.assertEqual(self.organize(source), (expected, 1))
                self.assertEqual(self.organize(expected), (expected, 0))

    def test_incomplete_and_attributed_imports_stay_in_place(self):
        for source in (
            "use z\nuse a;\n",
            "#[cfg(test)]\nuse z;\nuse a;\n",
            "use z as alias;\nuse a;\n",
        ):
            with self.subTest(source=source):
                self.assertEqual(self.organize(source), (source, 0))

    def test_duplicates_preserve_spacing_on_surviving_lines(self):
        for source, expected in (
            ("use a;  \r\n    use a;\t\n\tuse b;\n", "use a;  \r\n\tuse b;\n"),
            ("use z; use z;\nuse b;\nfn keep() {}\n", "use b;\nuse z;\nfn keep() {}\n"),
            ("use z;\t\r\nuse a;   \nuse a;", "use a;\t\r\nuse z;   "),
        ):
            with self.subTest(source=source):
                self.assertEqual(self.organize(source), (expected, 1))
                self.assertEqual(self.organize(expected), (expected, 0))
