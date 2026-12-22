"""Compare plugin actions through local language servers and verify requests."""

import argparse
import json
from pathlib import Path
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
from service_fixture import send
from agent_language_fixture import incoming, span
from lua_navigation import probe, PLUGIN, BACK, ESC
from lua_host import with_plugin, BINARY, settle, frame, difference

SOURCE = "fn main() {\n    call();\n}\nfn call() {}\n"
CASES = {
    "pull": [probe("RefreshDiagnostics"), probe("Diagnostics"), ESC],
    "push": [probe("RefreshDiagnostics"), probe("Diagnostics"), ESC],
    "hover": [probe("Hover"), ESC],
    "goto": ["j5l", probe("Definition"), BACK],
    "combine": [probe("RefreshDiagnostics"), "j5l", probe("Definition"), BACK, probe("Hover"), ESC],
    "repeat": [probe("RefreshDiagnostics"), probe("RefreshDiagnostics"), probe("RefreshDiagnostics")],
    "disabled": [probe("Definition"), probe("Hover"), probe("RefreshDiagnostics")],
    "cancelled": [probe("Show")],
    "modified": [probe("Show")],
    "server-cancel": [probe("Show")],
    "suppress-retry": [probe("Show")],
    "unchanged": [probe("RefreshDiagnostics"), probe("Diagnostics"), ESC],
    "change": ["A!", ESC, "u", "j", "k"],
    "mode": ["i", ESC, "v", ESC, ":set nu\r", ":", ESC],
    "server-refresh": [probe("Hover"), ESC],
    "late": [probe("Show"), "A!", ESC, "u"],
    "coalesced": [probe("RefreshDiagnostics"), probe("RefreshDiagnostics"), "release"],
    "change-save": ["A!", ESC, ":w\r", "u", ":w\r"],
}


def server(folder, scenario):
    explicit = folder / "request"
    pulls = 0
    delayed = None
    with (folder / "traffic").open("a") as log:
        for msg in incoming():
            method = msg.get("method")
            print(json.dumps([explicit.read_text() if explicit.exists() else "", msg]), file=log, flush=True)
            if method == "exit":
                return
            params = msg.get("params") or {}
            doc = params.get("textDocument") or {}
            result = None
            if method == "initialize":
                caps = dict(textDocumentSync=2, hoverProvider=True, definitionProvider=True)
                if scenario not in ("push", "hover", "goto"):
                    caps["diagnosticProvider"] = dict(identifier="local", interFileDependencies=False,
                                                       workspaceDiagnostics=False)
                result = dict(capabilities=caps)
            elif method == "textDocument/didOpen":
                if scenario == "push":
                    send(dict(method="textDocument/publishDiagnostics", params=dict(
                        uri=doc["uri"], diagnostics=[diagnostic("published warning")], version=doc["version"])))
                (folder / "opened").touch()
            elif method == "textDocument/diagnostic":
                pulls += 1
                if pulls == 1:
                    codes = {"cancelled": -32800, "modified": -32801, "server-cancel": -32802, "suppress-retry": -32802}
                    if scenario in codes:
                        error = dict(code=codes[scenario], message="delayed diagnostics")
                        if scenario == "suppress-retry":
                            error["data"] = {"retriggerRequest": False}
                        send(dict(id=msg["id"], error=error))
                        continue
                    if scenario == "late":
                        delayed = msg["id"]
                        continue
                    if scenario == "coalesced":
                        deadline = time.monotonic() + 6
                        while not (folder / "release").exists() and time.monotonic() < deadline:
                            time.sleep(0.005)
                if scenario == "unchanged" and pulls > 1:
                    result = dict(kind="unchanged", resultId="known")
                else:
                    result = dict(kind="full", resultId="known",
                                  items=[diagnostic("requested warning")] if explicit.exists() else [])
            elif method == "textDocument/didChange" and delayed is not None:
                send(dict(id=delayed, result=dict(kind="full", items=[diagnostic("obsolete warning")])))
                delayed = None
            elif method == "textDocument/hover":
                if scenario == "server-refresh":
                    send(dict(id="refresh", method="workspace/diagnostic/refresh"))
                result = dict(contents=dict(kind="plaintext", value="Notes from the local server."))
            elif method == "textDocument/definition":
                result = dict(uri=doc["uri"], range=span(3, 3, 7))
            if "id" in msg and method:
                send(dict(id=msg["id"], result=result))


def diagnostic(text):
    return dict(message=text, severity=2, range=span(0, 3, 7), source="local")


def calls(folder):
    log = folder / "traffic"
    return [json.loads(line) for line in log.read_bytes().split(b"\n")[:-1]] if log.exists() else []


def run(exe, reference, home, name):
    folder = home / "work"
    args = ["-B", str(Path(__file__).resolve()), "--serve", str(folder), name]
    options = [] if name == "disabled" else [
        "lsp.enabled=true", f"lsp.servers.rust.command={json.dumps(sys.executable)}",
        f"lsp.servers.rust.args={json.dumps(args)}",
    ]
    views = []
    with with_plugin(exe, reference, home, PLUGIN, options=options, name="main.rs", content=SOURCE) as (ed, _):
        if options:
            ed.wait((folder / "opened").exists)
        settle(ed, 0.35)
        for index, step in enumerate(CASES[name]):
            (folder / "request").write_text(str(index))
            if step == "release":
                (folder / "release").touch()
            else:
                ed.send(step, frame=False)
            settle(ed, 0.55)
            if step == ":w\r":
                expected = SOURCE.replace("fn main() {", "fn main() {!") if index == 2 else SOURCE
                assert (folder / "main.rs").read_bytes() == expected.encode()
            views.append(frame(ed))
        traffic = []
        for active, msg in calls(folder):
            method = msg.get("method")
            if method in ("textDocument/diagnostic", "textDocument/definition", "textDocument/hover"):
                traffic.append((active, method, msg["params"]))
            if msg.get("id") == "refresh":
                traffic.append((active, "refresh", msg.get("result"), msg.get("error")))
        if name == "late":
            assert "obsolete warning" not in ed.screen
        if name == "coalesced":
            assert len(traffic) == 2, traffic
    return views, traffic


def compare(red, names):
    failed = total = replies = traffic = 0
    for name in names:
        with tempfile.TemporaryDirectory(dir="/tmp", prefix="rk-lang-") as tmp:
            home = Path(tmp).resolve() / "owner"
            left, before = run(red, True, home, name)
            home.rename(home.with_name("rust"))
            right, after = run(BINARY, False, home, name)
            for i, (a, b) in enumerate(zip(left, right, strict=True)):
                total += 1
                if diff := difference(a, b):
                    failed += 1
                    print(name, i, diff)
            replies += len(before)
            if before != after:
                traffic += 1
                print(name, "requests", before, after)
    print(f"{total-failed}/{total} styled language screens, {replies} requests and {traffic} differing traces.")
    if failed or traffic:
        raise SystemExit(1)


if __name__ == "__main__":
    if sys.argv[1:2] == ["--serve"]:
        server(Path(sys.argv[2]), sys.argv[3])
    else:
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("red", type=Path)
        parser.add_argument("cases", nargs="*")
        args = parser.parse_args()
        compare(args.red.resolve(), args.cases or CASES)
