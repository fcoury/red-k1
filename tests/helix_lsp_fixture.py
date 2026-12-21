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
        "implementationProvider": True,
        "declarationProvider": True,
        "typeDefinitionProvider": True,
        "referencesProvider": True,
        "signatureHelpProvider": {"triggerCharacters": ["("]},
    }
    if case == "unsupported":
        caps = {"textDocumentSync": caps["textDocumentSync"]}
    return dict(capabilities=caps)


def reply(method, params, case):
    uri = params["textDocument"]["uri"]
    if case == "empty":
        return []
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
    if method == "signatureHelp":
        return dict(signatures=[dict(label="bar(value: i32)", parameters=[dict(label="value: i32")])],
                    activeSignature=0, activeParameter=0)
    if method in ("definition", "typeDefinition", "implementation", "declaration", "references"):
        destinations = [dict(uri=uri, range=span(1, 2, 5))]
        if case == "many":
            destinations.append(dict(uri=uri, range=span(0, 11, 14)))
        return destinations
    return None


def main(case):
    root = Path.cwd()
    ready = root / "opened"
    for msg in incoming():
        method = msg.get("method", "")
        params = msg.get("params") or {}
        with (root / "server.log").open("a") as output:
            print(json.dumps(msg), file=output)
        if method == "exit":
            break
        if method == "textDocument/didOpen":
            ready.touch()
        if "id" not in msg or not method:
            continue
        request = {"id": msg["id"]}
        if method == "initialize":
            request["result"] = capabilities(case)
        elif method.startswith("textDocument/"):
            action = method.split("/")[1]
            if case == "hold":
                deadline = time.monotonic() + 8
                while not (root / "release").is_file():
                    if time.monotonic() > deadline:
                        return
                    time.sleep(0.005)
            if case == "reject":
                request["error"] = dict(code=-32603, message="fixture rejected request")
            else:
                request["result"] = reply(action, params, case)
            (root / "sent").touch()
        else:
            request["result"] = None
        send(request)


if __name__ == "__main__":
    main(sys.argv[1])
