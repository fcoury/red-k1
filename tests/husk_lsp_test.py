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
    proc = subprocess.run(
        [binary, "husk", "lsp", "--stdio"],
        input=request,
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
        self.assertEqual(
            data["completion"]["items"][0]["insertText"], "add(${1})"
        )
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
        editor = Editor(self.root, [self.path.name])
        self.addCleanup(editor.close)
        editor.sees("language server ready")
        editor.send(":format\r")
        editor.sees("language server edits")
        self.assertEqual(self.path.read_text(), source)
        editor.send("u")
        editor.send("\x12")
        editor.quit(":wq\r")
        self.assertEqual(self.path.read_text(), source.replace("\nstd", "\n    std"))
