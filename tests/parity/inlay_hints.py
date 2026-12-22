"""Exercise the Lua inlay API and bundled end-of-line hints against a local server."""

import argparse
import json
from pathlib import Path
import re
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
from agent_language_fixture import incoming, point, span
from lua_host import BINARY, difference, frame, settle, with_plugin
from service_fixture import send
from welcome import first_launch

SOURCE = "fn main() {\n    let x = greet(42);\n    let other = x;\n}\n"
WHOLE = ":AllHints\r"
READ = ":ReadHints\r"
PAIR = ":PairHints\r"
METHOD = "textDocument/inlayHint"
CASES = {
    "basic": [READ],
    "whole": [WHOLE],
    "unicode": [WHOLE],
    "crlf": [WHOLE],
    "options": [READ],
    "rich": [READ],
    "empty": [READ],
    "null": [READ],
    "bad-list": [READ],
    "bad-label": [READ],
    "bad-position": [READ],
    "bad-kind": [READ],
    "bad-tooltip": [READ],
    "bad-padding": [READ],
    "empty-parts": [READ],
    "unknown": [READ],
    "missing-arguments": [READ],
    "bad-edit": [READ],
    "missing-position": [READ],
    "missing-label": [READ],
    "error": [READ],
    "cancelled": [READ],
    "changed": [READ],
    "unsupported": [READ],
    "disabled": [READ],
    "scratch": [":enew\r", READ],
    "repeat": [READ, WHOLE, READ],
    "reordered": [PAIR],
    "bundled": ["j", "j", "gg"],
    "bundled-parameter": ["j", "k"],
    "bundled-edit": ["j", "A;", "\x1b", "u"],
    "bundled-retry": ["j", "k"],
    "bundled-bounded": ["j", "k"],
    "bundled-stale": ["j", "k"],
    "bundled-empty": ["j", "k"],
}
PLUGIN = r'''
local red = require("red")
local total = 0
local function record(data, id)
    total = total + 1
    if data.request_id ~= nil then
        assert(data.request_id == id)
        data.request_id = "request"
    end
    red.storage.set("reply"..total, data)
    red.ui.message("Received "..total)
end
red.command {name="PairHints",run=function(ctx)
    local expected = {}
    local function check(data,id)
        assert(data.hints[1].label == expected[id])
        record(data,id)
    end
    for i=1,2 do
        local id=ctx.lsp.inlay_hints({start={line=i,character=0},["end"]={line=i+1,character=0}},check)
        expected[id]="hint-"..i
    end
end}
red.command {name="AllHints",run=function(ctx) ctx.lsp.inlay_hints(record) end}
red.command {name="ReadHints",run=function(ctx)
    ctx.lsp.inlay_hints({start={line=1,character=3},["end"]={line=3,character=0}},record)
end}
'''


def hints(name, uri):
    label = [{"value": ": "}, {"value": "Vec<雪>"}]
    item = dict(position=point(1, 9), label=label, kind=1)
    if name == "bundled-bounded":
        return [dict(position=point(1, i), label=chr(65 + i) if i < 24 else "overflow", kind=1)
                for i in range(512)]
    if name in ("empty", "bundled-empty"):
        return []
    if name == "null":
        return None
    if name == "bad-list":
        return {"items": [item]}
    if name == "missing-label":
        return [dict(position=point(1, 4))]
    if name == "missing-position":
        return [dict(label="missing")]
    if name == "bad-position":
        item["position"] = {"line": -1, "character": 2}
    if name == "bad-kind":
        item["kind"] = "type"
    if name == "bad-tooltip":
        item["tooltip"] = {"kind": "other", "value": "bad"}
    if name == "bad-padding":
        item["paddingLeft"] = 3
    if name == "empty-parts":
        item["label"] = []
    if name == "unknown":
        item["textEdits"] = None
        item["data"] = None
        item["location"] = {"uri": "ignored"}
        item["position"]["extra"] = True
        label[0]["extra"] = "unknown field"
        label[0]["tooltip"] = "example"
    if name == "missing-arguments":
        label[1]["command"] = {"title": "Example", "command": "example"}
    if name == "bad-edit":
        item["textEdits"] = [{"range": span(1, 0, 3)}]
    if name == "bad-label":
        return [item, dict(position=point(1, 4), label=[{"value": 42}])]
    if name == "rich":
        item.update(data={"nestedKey": {"URLValue": "v", "serverID": "ok"}, "myList": [{"kValue": 2}]},
                    tooltip="hover", paddingLeft=True, paddingRight=False,
                    textEdits=[{"range": span(1, 9, 9), "newText": ": Vec<雪>"}], ignored=True)
        label[0].update(tooltip={"kind": "markdown", "value": "**hello**"},
                        location={"uri": uri, "range": span(1, 4, 7)},
                        command={"title": "Details", "command": "example.show", "arguments": [1, {"URLId": 2}]})
    return [dict(position=point(1, 18), label="count:", kind=2),
            dict(position=point(1, 14), label=": usize", kind=1, paddingLeft=True),
            item, dict(position=point(2, 13), label="opaque")]


def serve(folder, name):
    sent = 0
    held = None
    with (folder / "log.jsonl").open("a") as log:
        for msg in incoming():
            method = msg.get("method")
            if method == "exit":
                return
            print(json.dumps(msg), file=log, flush=True)
            params = msg.get("params", {})
            result = None
            if method == "initialize":
                caps = {"textDocumentSync": 1}
                if name != "unsupported":
                    caps["inlayHintProvider"] = {"resolveProvider": True} if name == "options" else True
                result = {"capabilities": caps}
            elif method == "textDocument/didOpen":
                (folder / "opened").touch()
            elif method == METHOD:
                sent += 1
                if name == "bundled-stale" and sent == 1:
                    held = {"id": msg["id"], "result": [dict(position=point(1, 8), label="obsolete", kind=1)]}
                    continue
                if name == "timeout":
                    continue
                if name == "reordered":
                    reply = {"id": msg["id"], "result": [dict(position=point(sent, 3), label=f"hint-{sent}")]}
                    if held is None:
                        held = reply
                    else:
                        send(reply)
                        send(held)
                    continue
                code = {"changed": -32801, "cancelled": -32800, "error": -32000}.get(name)
                if name == "bundled-retry" and sent == 1:
                    code = -32801
                if code:
                    send({"id": msg["id"], "error": {"code": code, "message": "request expired"}})
                    continue
                result = hints(name, params["textDocument"]["uri"])
            if method and "id" in msg:
                send({"id": msg["id"], "result": result})
                if name == "bundled-stale" and method == METHOD and held:
                    send(held)
                    held = None


def requests(folder):
    path = folder / "log.jsonl"
    if not path.exists():
        return []
    return [msg["params"] for line in path.read_bytes().split(b"\n")[:-1]
            if (msg := json.loads(line)).get("method") == METHOD]


def options(folder, name):
    if name == "disabled":
        return []
    args = ["-B", str(Path(__file__).resolve()), "--serve", str(folder), name]
    return ["lsp.enabled=true", f"lsp.servers.rust.command={json.dumps(sys.executable)}",
            f"lsp.servers.rust.args={json.dumps(args)}"]


def direct(exe, reference, home, name):
    text = {"unicode": "a\n🌊é", "crlf": "a\r\n🌊é\r\n"}.get(name, SOURCE)
    work = home / "work"
    replies, frames = [], []
    with with_plugin(exe, reference, home, PLUGIN, content=text, name="main.rs",
                     options=options(work, name)) as (ed, stored):
        if name != "disabled":
            ed.wait((work / "opened").exists)
            init = json.loads((work / "log.jsonl").read_text().splitlines()[0])
            assert init["params"]["capabilities"]["textDocument"]["inlayHint"] == {"dynamicRegistration": False}
        for step in CASES[name]:
            start = time.monotonic()
            ed.send(step, frame=False)
            if step in (READ, WHOLE, PAIR):
                if name == "timeout":
                    ed.wait(lambda: "Received 1" in ed.screen, timeout=42)
                for _ in range(2 if step == PAIR else 1):
                    replies.append(stored("reply" + str(len(replies) + 1)))
                if name == "timeout":
                    elapsed = time.monotonic() - start
                    error = replies[-1]["error"]
                    duration = re.fullmatch(r"LSP request timed out after (\d+(?:\.\d{1,9})?)s", error)
                    assert duration and 30 <= float(duration[1]) <= elapsed + 0.05 < 42, (elapsed, error)
                    print(exe.name, error, "wall seconds", round(elapsed, 3))
                    replies[-1]["error"] = "LSP request timed out after $elapsed"
                if step == PAIR:
                    assert [data["hints"][0]["label"] for data in replies] == ["hint-2", "hint-1"]
                ed.sees("Received " + str(len(replies)))
            settle(ed, 0.2)
            frames.append(frame(ed))
        return frames, replies, requests(work)


def bundled(exe, reference, home, name):
    opts = options(home, name)
    if name in ("bundled-parameter", "bundled-stale"):
        opts.append("plugin_config.inlay_hints.parameter_hints=true")
    with first_launch(exe, reference, home=home, options=opts, name="main.rs", content=SOURCE,
                      enable_plugins=("inlay_hints",)) as (ed, _):
        ed.send("q")
        ed.wait((home / "opened").exists)
        if name == "bundled-empty":
            ed.wait(lambda: bool(requests(home)))
        elif name == "bundled-bounded":
            ed.sees("=> A,B,C")
        else:
            ed.sees("=> Vec<雪>,usize")
        settle(ed, 0.4)
        if name == "bundled-bounded":
            assert "=> " + ",".join("ABCDEFGHIJKLMNOPQRSTUVWX") in ed.screen
            assert "overflow" not in ed.screen
        if name == "bundled-stale":
            assert "<- (count) => Vec<雪>,usize" in ed.screen and "obsolete" not in ed.screen
        frames = [frame(ed)]
        for step in CASES[name]:
            ed.send(step, frame=False)
            settle(ed, 0.45)
            frames.append(frame(ed))
        return frames, [], requests(home)


def compare(red, names):
    screens = failed = replies = traffic = 0
    for name in names:
        run = bundled if name.startswith("bundled") else direct
        with tempfile.TemporaryDirectory(dir="/tmp", prefix="rk-hint-") as tmp:
            root = Path(tmp).resolve() / "home"
            left, expected, sent = run(red, True, root, name)
            root.rename(root.with_name("rust"))
            right, actual, requests_made = run(BINARY, False, root, name)
            if expected != actual or sent != requests_made:
                print(name, "replies", expected, actual, "requests", sent, requests_made)
                failed += 1
            replies += len(expected)
            traffic += len(sent)
            for i, (a, b) in enumerate(zip(left, right, strict=True)):
                screens += 1
                if diff := difference(a, b):
                    print(name, i, diff)
                    failed += 1
    print(f"{screens} hint grids, {replies} callbacks, {traffic} requests, {failed} differences.")
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    if sys.argv[1] == "--serve":
        serve(Path(sys.argv[2]), sys.argv[3])
    else:
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("red", type=Path)
        parser.add_argument("cases", nargs="*")
        args = parser.parse_args()
        if "timeout" in args.cases:
            CASES["timeout"] = [READ]
        compare(args.red.resolve(), args.cases or CASES)
