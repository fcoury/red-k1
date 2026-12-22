"""Local, gateable LSP replies for the Helix document and window tests."""

import json
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from agent_language_fixture import incoming, span
from service_fixture import send


def capabilities(case):
    caps = {
        "textDocumentSync": {"change": 2, "save": {"includeText": True}},
        "documentHighlightProvider": True,
        "documentRangeFormattingProvider": True,
        "definitionProvider": True,
        "hoverProvider": True,
        "renameProvider": {"prepareProvider": True},
        "codeActionProvider": True,
        "executeCommandProvider": {"commands": ["local.fixture"]},
        "documentFormattingProvider": True,
        "implementationProvider": True,
        "declarationProvider": True,
        "typeDefinitionProvider": True,
        "referencesProvider": True,
        "signatureHelpProvider": {"triggerCharacters": ["("]},
    }
    if case == "overloads":
        caps["signatureHelpProvider"]["retriggerCharacters"] = [","]
    if case in ("combined", "additional", "overlap", "snippet", "multiline", "mirror"):
        caps["completionProvider"] = {"triggerCharacters": ["."]}
    if case == "hover-no-types":
        caps.pop("typeDefinitionProvider")
    if case == "unsupported":
        caps = {"textDocumentSync": caps["textDocumentSync"]}
    return dict(capabilities=caps)


def reply(method, params, case):
    uri = params["textDocument"]["uri"]
    if case == "empty":
        return []
    if method == "codeAction":
        at = span(0, 5, 8)

        def replace(name):
            return {"changes": {uri: [dict(range=at, newText=name)]}}

        command = dict(title="Fixture command", command="local.fixture", arguments=[{"value": "hello"}])
        if case == "preferred":
            return [
                dict(title="Rename value", isPreferred=True, kind="refactor.rename", edit=replace("other")),
                dict(title="Hide", disabled={"reason": "read only"}, edit=replace("bad")),
                dict(title="Ignore"),
                dict(title="Replace letter", edit=replace("BOX")),
            ]
        if case == "unavailable":
            return [dict(title="Hidden", disabled={"reason": "unavailable"}, command="local.nothing"),
                    dict(title="Ignore")]
        if case == "command":
            return [command]
        if case == "edit-command":
            return [dict(title="Edit first", kind="source.fixAll", command=command, edit=replace("BOX"))]
        choices = [("Change foo to BOX", "BOX"), ("Use an alternate name", "other")]
        if case == "single":
            choices = choices[:1]
        return [dict(title=title, kind="quickfix", edit=replace(name)) for title, name in choices]
    if method == "formatting":
        return [dict(range=span(0, 5, 8), newText="much_larger" if case == "growth" else "BOX")]
    if method == "rename":
        edits = [dict(range=span(0, start, start + 3), newText=params["newName"]) for start in (5, 11)]
        return {"changes": {uri: edits}}
    if method == "hover":
        if case == "hover-links":
            dest = dict(uri=uri, range=span(0, 11, 14))
            return dict(contents="Follow the symbol.", actions=[dict(commands=[
                dict(title="foo", command="rust-analyzer.gotoLocation", arguments=[dest]),
                dict(title="ignore", command="rust-analyzer.unsupported", arguments=[]),
            ])])
        if case == "hover-plain":
            return dict(contents=dict(kind="plaintext",value="**literal**  # header\ncode: `a`"))
        if case == "hover-legacy":
            return dict(contents=["First *paragraph*",dict(language="rust",value="fn demo() {}"),"    "])
        if case == "hover-list":
            return dict(contents=dict(kind="markdown", value="### A heading\n\nFirst.\n\n---\n\n> note\n\n1. text\n2. second"))
        if case == "hover-code":
            return dict(contents=dict(kind="markdown",value="# Title\n\n```rust\nfn demo() { let x = 2; }\n```\n\n- **bold** and *italic*\n- [local](docs/a)"))
        if case == "hover-scroll":
            return dict(contents=dict(kind="markdown",value="\n\n".join("Paragraph " + str(i) for i in range(25))))
        if case == "hover-wrap":
            return dict(contents=dict(kind="markdown",value="One sentence " * 13))
        if case == "hover-blank":
            return dict(contents=[])
        return dict(contents={"kind":"markdown","value":"**foo** is a value.\n\n`bar()` returns 👋."},
                    range=span(0,5,8))
    if method == "documentHighlight":
        # The first range deliberately bisects a surrogate pair. Ignore
        # that one, reversed and empty results, and retain both valid words.
        return [
            dict(range=span(0, 1, 3)), dict(range=span(0, 11, 14), kind=2),
            dict(range=span(0, 5, 8), kind=3), dict(range=span(1, 3, 3)),
            dict(range=span(0, 6, 2)), dict(range=span(20, 1, 2)),
        ]
    if method == "rangeFormatting":
        return [dict(range=params["range"], newText="FOO")]
    if method == "completion":
        if case in ("additional", "overlap"):
            where = span(0, 0, 2) if case == "additional" else span(1, 4, 5)
            return [dict(label="Filled", textEdit=dict(range=span(1, 0, 1), newText="Filled"),
                         additionalTextEdits=[dict(range=where, newText="λ")])]
        if case == "mirror":
            return [dict(label="function", insertTextFormat=2, insertText="fun(${1:alpha}, $1, ${2:other})$0")]
        if case == "snippet":
            return [dict(label="function", insertTextFormat=2,
                         insertText="function(${1:value}, ${2:other})$0")]
        if case == "multiline":
            return [dict(label="fruit", textEdit=dict(range=span(0, 0, 1), newText="one\ntwo"))]
        return [dict(label=name, insertText=name, kind=6) for name in ("firstArg", "secondArg", "finalArg")]
    if method == "signatureHelp":
        if case == "nested":
            pos = params["position"]["character"]
            if pos >= 19:
                return None
            name = "inner" if 12 <= pos < 15 else "outer"
            return dict(signatures=[dict(label=name + "(left, right)")])
        if case == "overloads":
            return dict(signatures=[
                dict(label="call(int, int)", documentation="The whole function",
                     parameters=[dict(label="int"), dict(label="int", documentation="Second\n  parameter")]),
                dict(label="bar(👋: T, value: i32)", activeParameter=0,
                     parameters=[dict(label=[4, 9]), dict(label=[11, 21])],
                     documentation=dict(kind="markdown", value="A  short  **description**.")),
            ], activeSignature=0, activeParameter=1)
        if case == "wrapped":
            label = "long_function(" + "very_wide_parameter, " * 10 + "last: i32)"
            return dict(signatures=[dict(label=label, parameters=[dict(label="last: i32")])])
        if case == "surrogate":
            return dict(signatures=[dict(label="f(👋, x)", parameters=[dict(label=[3, 5])])])
        if case == "reordered":
            return dict(signatures=[dict(label="offset_" + str(params["position"]["character"]) + "(arg)")])
        return dict(signatures=[dict(label="bar(value: i32)", parameters=[dict(label="value: i32")])],
                    activeSignature=0, activeParameter=0)
    if method in ("definition", "typeDefinition", "implementation", "declaration", "references"):
        destinations = [dict(uri=uri, range=span(1, 2, 5))]
        if case in ("many", "hover-types"):
            destinations.append(dict(uri=uri, range=span(0, 11, 14)))
        return destinations
    return None


def main(case):
    root = Path.cwd()
    ready = root / "opened"
    withheld = None
    for msg in incoming():
        method = msg.get("method", "")
        params = msg.get("params") or {}
        with (root / "server.log").open("a") as output:
            print(json.dumps(msg), file=output)
        if method == "exit":
            break
        if method == "textDocument/didOpen":
            if case == "many-notes":
                uri = params["textDocument"]["uri"]
                notes = [
                    dict(message="unused name", severity=2, code="unused", source="local", range=span(0, 5, 8)),
                    dict(message="unknown symbol\nexpected a declaration", severity=1, code=42, source="demo",
                         range=span(0, 11, 14), relatedInformation=[dict(
                             message="other usage", location=dict(uri=uri, range=span(1, 2, 5))
                         )]),
                    dict(message="unknown severity", range=span(2, 0, 5)),
                    dict(message="missing fix", severity=4, range=span(1, 2, 5)),
                    dict(message="zero", severity=3, range=span(0, 0, 0)),
                ]
                send(dict(method="textDocument/publishDiagnostics", params=dict(uri=uri, diagnostics=notes)))
            if case == "unopened" and params["textDocument"]["uri"].endswith("/sample.rs"):
                other = root / "other.rs"
                other.write_text("fn main() {}\n")
                send(dict(method="textDocument/publishDiagnostics", params=dict(
                    uri=other.as_uri(), diagnostics=[dict(message="other file", severity=1, range=span(0, 3, 7))]
                )))
            if case == "diagnostics":
                send(dict(jsonrpc="2.0", method="textDocument/publishDiagnostics",
                          params=dict(uri=params["textDocument"]["uri"], diagnostics=[
                              dict(message="unused name", severity=2, code="unused", source="local",
                                   range=span(0, 5, 8)),
                              dict(message="missing handler", severity=1, source="rust", range=span(1, 2, 5)),
                              dict(message="interesting note", severity=3, range=span(2, 0, 5)),
                          ])))
            ready.touch()
        if "id" not in msg or not method:
            continue
        request = {"id": msg["id"]}
        if method == "initialize":
            request["result"] = capabilities(case)
        elif method.startswith("textDocument/"):
            action = method.split("/")[1]
            if case == "hold" or (case == "hold-types" and action == "typeDefinition"):
                (root / "blocked").touch()
                deadline = time.monotonic() + 8
                while not (root / "release").is_file():
                    if time.monotonic() > deadline:
                        return
                    time.sleep(0.005)
            if case == "reject":
                request["error"] = dict(code=-32603, message="fixture rejected request")
            else:
                request["result"] = reply(action, params, case)
            if case == "reordered" and withheld is None:
                withheld = request
                continue
            if case != "hold-types" or action == "typeDefinition":
                (root / "sent").touch()
        else:
            request["result"] = None
        send(request)
        if withheld is not None:
            send(withheld)
            withheld = None


if __name__ == "__main__":
    main(sys.argv[1])
