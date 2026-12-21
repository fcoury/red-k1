"""A local symbol provider with stable UTF-16 ranges and controllable reply order."""

import json
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from agent_language_fixture import incoming, point, span
from service_fixture import send


def outline(uri, case):
    if case == "null":
        return None
    if case == "empty":
        return []
    if case == "invalid":
        return [dict(name="broken", kind=50, range=span(0, 0, 8))]
    if case == "flat":
        return [
            dict(name="Outer", kind=12, containerName="measure", location=dict(uri=uri, range=span(1, 0, 16))),
            dict(name="Inner", kind=6, location=dict(uri=uri, range=span(5, 0, 17))),
        ]
    inner = dict(name="inner", kind=12, range=span(5, 0, 17), selectionRange=span(5, 7, 12))
    outer = dict(name="outer", kind=12, detail="fn()", range=dict(start=point(1, 0), end=point(4, 5)),
                 selectionRange=span(1, 7, 12), children=[
                     dict(name="count", kind=13, range=span(2, 0, 22), selectionRange=span(2, 12, 17))
                 ])
    if case == "utf16":
        outer["selectionRange"] = span(1, 14, 19)
    return [dict(name="measure", kind=2, range=dict(start=point(0, 0), end=point(6, 1)),
                 selectionRange=span(0, 4, 11), children=[outer, inner])]


def serve(case):
    root = Path.cwd()
    previous = []
    changed = False
    for msg in incoming():
        with (root / "server.log").open("a") as log:
            print(json.dumps(msg), file=log)
        method = msg.get("method")
        if method == "exit":
            return
        if method == "textDocument/didOpen":
            (root / "opened").touch()
        if method == "textDocument/didChange":
            changed = True
        if "id" not in msg or not method:
            continue
        params = msg.get("params", {})
        result = None
        if method == "initialize":
            caps = {"textDocumentSync": 1}
            if case != "unsupported":
                caps.update(documentSymbolProvider=True, workspaceSymbolProvider=True)
            result = {"capabilities": caps}
        elif method == "textDocument/documentSymbol":
            result = outline(params["textDocument"]["uri"], case)
            if case == "hold" and changed and not (root / "blocked").exists():
                result[0]["name"] = "old"
                (root / "blocked").touch()
                deadline = time.monotonic() + 10
                while not (root / "release").exists():
                    if time.monotonic() >= deadline:
                        return
                    time.sleep(0.005)
            if case == "reordered" and changed and not (root / "blocked").exists():
                result[0]["name"] = "old"
                previous.append(dict(id=msg["id"], result=result))
                (root / "blocked").touch()
                continue
        elif method == "workspace/symbol":
            result = outline((root / "sample.rs").as_uri(), "flat")
        send(dict(id=msg["id"], result=result))
        if method == "textDocument/documentSymbol":
            while previous:
                send(previous.pop())
            (root / "sent").touch()


if __name__ == "__main__":
    serve(sys.argv[1])
