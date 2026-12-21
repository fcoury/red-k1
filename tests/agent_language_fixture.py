"""A local stdio language server for paired Agent workflows."""

import json
from pathlib import Path
import sys

from service_fixture import send


def point(line, column):
    return dict(line=line, character=column)


def span(line, start, end):
    return dict(start=point(line, start), end=point(line, end))


def diagnostics(uri):
    return [
        dict(message="first note", severity=2, code="unused", source="fixture", range=span(0, 3, 7),
             tags=[1], relatedInformation=[
                 dict(message="on this line", location=dict(uri=uri, range=span(1, 2, 5))),
                 dict(message="private", location=dict(
                     uri=(Path.cwd() / "notes.pem").as_uri(), range=span(0, 0, 3))),
             ]),
        dict(message="second note", severity=1, code=42, source="fixture", range=span(1, 2, 5), tags=[2]),
        dict(message="missing type", range=span(2, 0, 1)),
    ]


def incoming():
    stream = sys.stdin.buffer
    while True:
        size = None
        while True:
            header = stream.readline()
            if not header:
                return
            if not header.strip():
                break
            if header.lower().startswith(b"content-length:"):
                size = int(header.split(b":")[1])
        assert size is not None
        yield json.loads(stream.read(size))


def rename(uri, name):
    def replacement(start, end, text=name):
        return dict(range=span(0, start, end), newText=text)

    def local(path):
        return (Path.cwd() / path).as_uri()

    if name == "blank":
        return None
    if name == "nothing":
        return {"changes": {}}
    if name == "resource":
        return {"documentChanges": [dict(kind="create", uri=local("brand.txt"))]}
    targets = dict(protected="red.toml", secretFile="notes.pem", outside="../outside.rs", absent="absent.rs")
    if name in targets:
        path = (Path.cwd() / targets[name]).resolve()
        return {"changes": {path.as_uri(): [replacement(0, 0, "a")]}}
    if name == "same":
        return {"changes": {uri: [replacement(3, 7, "demo")]}}
    if name == "nul":
        return {"changes": {uri: [replacement(3, 7, "\0")]}}
    if name == "bad":
        return {"changes": {uri: [replacement(300, 302)]}}
    if name == "overlap":
        return {"changes": {uri: [replacement(3, 6), replacement(5, 7)]}}
    if name == "alias":
        return {"changes": {local(p): [replacement(0, 4)] for p in ("extra.rs", "same-file.rs")}}
    if name in ("document", "wrongVersion", "sequential"):
        version = 100 if name == "wrongVersion" else 1
        edits = [replacement(3, 7, "renamed"), dict(range=span(1, 6, 7), newText="abc")]
        changes = [dict(textDocument=dict(uri=uri, version=version), edits=edits)]
        if name == "sequential":
            changes.append(dict(textDocument=dict(uri=uri, version=None), edits=[replacement(3, 10, "twice")]))
        return {"documentChanges": changes}
    return {"changes": {uri: [replacement(3, 7)], local("extra.rs"): [replacement(0, 4)]}}


def respond(mode, msg):
    method = msg.get("method")
    params = msg.get("params") or {}
    doc = params.get("textDocument") or {}
    result = None
    if method == "initialize":
        caps = dict(
            textDocumentSync=2, definitionProvider=True, documentSymbolProvider=True,
            renameProvider={"prepareProvider": True}, hoverProvider=True, documentFormattingProvider=True,
            codeActionProvider=True, workspaceSymbolProvider=True, referencesProvider=True,
            signatureHelpProvider={"triggerCharacters": ["("], "retriggerCharacters": [","]},
        )
        if mode in ("pull", "mixed"):
            caps["diagnosticProvider"] = dict(interFileDependencies=False, workspaceDiagnostics=False)
        result = dict(capabilities=caps, serverInfo={"name": "red-local", "version": "1.0"})
    elif method == "textDocument/didOpen" and mode not in ("pull", "timeout"):
        uri = doc["uri"]
        items = diagnostics(uri) if uri.endswith("main.rs") else []
        if mode == "mixed":
            items = items[:2]
        send(dict(method="textDocument/publishDiagnostics", params=dict(
            uri=uri, diagnostics=items, version=doc["version"])))
        if mode == "workspace":
            for name in ("extra.rs", "notes.pem", "hidden.txt"):
                send(dict(method="textDocument/publishDiagnostics", params=dict(
                    uri=(Path.cwd() / name).as_uri(), diagnostics=items[:1])))
    elif method == "textDocument/prepareRename":
        column = params["position"]["character"]
        result = {1: None, 2: {"defaultBehavior": True}, 3: span(0, 3, 7)}.get(
            column, {"range": span(0, 3, 7), "placeholder": "demo"})
    elif method == "textDocument/rename":
        result = rename(doc["uri"], params["newName"])
    elif method == "textDocument/diagnostic":
        items = diagnostics(doc["uri"])
        if mode == "mixed":
            items = items[1:]
        result = dict(kind="full", resultId="data-1", items=items)
    if "id" in msg and method:
        send({"id": msg["id"], "result": result})


if __name__ == "__main__":
    # Keep the descriptor open. Late shutdown messages must not recreate
    # the log while the controlling process removes the temporary tree.
    with Path(sys.argv[1]).open("a") as log:
        for message in incoming():
            print(json.dumps(message), file=log, flush=True)
            if message.get("method") == "exit":
                break
            respond(sys.argv[2], message)
