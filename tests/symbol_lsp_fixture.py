"""A local symbol provider with stable UTF-16 ranges and controllable reply order."""

import json
from pathlib import Path
import sys
import threading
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


def references(root, params, case):
    uri = params["textDocument"]["uri"]
    here = dict(uri=uri, range=span(1, 7, 12))
    current = dict(uri=uri, range=span(1, 0, 3))
    local = dict(uri=uri, range=span(3, 8, 13))
    second = dict(uri=uri, range=span(5, 7, 12))
    other = dict(uri=(root / "src/extra.rs").as_uri(), range=span(2, 7, 14))
    if case == "ref-none":
        return None
    if case == "ref-current":
        return [here, current]
    if case == "ref-one":
        return [here, local, current]
    if case == "ref-other":
        return [here, other]
    if case in ("ref-cross", "ref-parent", "ref-dir", "ref-path"):
        return [local, here, other]
    if case in ("ref-large", "ref-big-batch"):
        return [dict(uri=uri, range=span(n, 0, 1)) for n in range(100)]
    if case == "ref-order":
        return [second, current, local, here]
    return [here, current, local, second]


def wait_for(path):
    deadline = time.monotonic() + 12
    while not path.exists():
        if time.monotonic() >= deadline:
            raise TimeoutError(path.name)
        time.sleep(0.005)


def indexing(root):
    def progress(token, kind, **fields):
        send(dict(method="$/progress", params=dict(token=token, value=dict(kind=kind, **fields))))

    def finish():
        wait_for(root / "partial")
        progress("parse", "end", message="Parsed")
        (root / "one-ended").touch()
        wait_for(root / "release")
        progress(17, "end", message="Indexed")
        (root / "finished").touch()

    for token in ("parse", 17):
        send(dict(id=token, method="window/workDoneProgress/create", params={"token": token}))
    progress("parse", "begin", title="Parse")
    progress(17, "begin", title="Index", percentage="25", cancellable=True)
    progress(17, "report", message="Reading files", percentage=50)
    # Continue reading the wire so an early reference request is observable.
    threading.Thread(target=finish, daemon=True).start()


def serve(case):
    root = Path.cwd()
    requested = 0
    previous = []
    changed = False
    for msg in incoming():
        with (root / "server.log").open("a") as log:
            print(json.dumps(msg), file=log)
        method = msg.get("method")
        if method == "exit":
            return
        if method == "textDocument/didOpen":
            if case in ("ref-pending", "ref-busy-cancel", "ref-fidget", "ref-fidget-light"):
                indexing(root)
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
                if case != "ref-disabled":
                    caps["referencesProvider"] = True
            result = {"capabilities": caps}
        elif method == "textDocument/documentSymbol":
            result = outline(params["textDocument"]["uri"], case)
            if case.startswith("input-") and not (root / "blocked").exists():
                # The first response can arrive after cancellation or
                # after a second request. Keep reading the wire meanwhile.
                def delayed(request=msg["id"], symbols=result):
                    wait_for(root / "release")
                    if case == "input-fail":
                        send(dict(id=request, error=dict(code=-32603, message="fixture failure")))
                    else:
                        send(dict(id=request, result=[] if case == "input-empty" else symbols))
                    (root / "replied").touch()

                (root / "blocked").touch()
                threading.Thread(target=delayed, daemon=True).start()
                continue
            if case == "hold" and changed and not (root / "blocked").exists():
                result[0]["name"] = "old"
                (root / "blocked").touch()
                wait_for(root / "release")
            if case == "reordered" and changed and not (root / "blocked").exists():
                result[0]["name"] = "old"
                previous.append(dict(id=msg["id"], result=result))
                (root / "blocked").touch()
                continue
        elif method == "textDocument/references":
            requested += 1
            if case in ("ref-retry", "ref-timeout") and requested == 1:
                indexing(root)
                if case == "ref-timeout":
                    send(dict(id=msg["id"], error=dict(code=-32603, message="request timed out")))
                else:
                    send(dict(id=msg["id"], result=[]))
                continue
            if case == "ref-reject":
                send(dict(id=msg["id"], error=dict(code=-32603, message="offline failure")))
                continue
            if case in ("ref-cancel", "ref-late") and not (root / "blocked").exists():
                (root / "blocked").touch()
                wait_for(root / "release")
            result = references(root, params, case)
            if case == "ref-late":
                result = [result[2]]
        elif method == "workspace/symbol":
            result = outline((root / "sample.rs").as_uri(), "flat")
        send(dict(id=msg["id"], result=result))
        if method == "textDocument/documentSymbol":
            while previous:
                send(previous.pop())
            (root / "sent").touch()


if __name__ == "__main__":
    serve(sys.argv[1])
