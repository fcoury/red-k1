"""Compare live directory subscriptions and shared Lua dialog handles."""

import argparse
import json
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lua_host import BINARY, difference, frame, settle, with_plugin
from lua_timers import command
from lua_timers import run as offline

WATCH = r"""
local red = require("red")
local seen, watches = red.array(), {}
local function handler(_, data)
    table.insert(seen, data)
    red.ui.message("Changed "..#seen)
end
red.command {name="Watch", args={kind="string"}, run=function(ctx,p)
    local watch = ctx.workspace.watch_directory(
        {path="sub", interval_ms=100, recursive=p.kind=="tree"}, handler)
    table.insert(watches,watch)
    if p.kind=="reuse" then
        watch:close()
        ctx.workspace.watch("sub",watch.id,false,100)
    end
    ctx.ui.message("Watching "..watch.id)
end}
red.command {name="Close",run=function(ctx)
    for _,watch in ipairs(watches) do watch:close() end
    ctx.ui.message("Closed "..#watches)
end}
red.command {name="Inspect",args={key="string"},run=function(ctx,p)
    ctx.storage.set(p.key,seen)
    ctx.ui.message("Recorded "..p.key.." "..#seen)
end}
"""
HANDLES = r"""
local red = require("red")
local function nothing() end
red.command {name="HandleTAG",args={key="string",kind="string"},run=function(ctx,p)
    local result
    if p.kind=="watch" then
        local watch=ctx.workspace.watch_directory({path="sub"},nothing)
        watch:close()
        result=watch.id
    elseif p.kind=="confirm" then
        result=ctx.ui.open_confirm("Choose","Hello",{selected=nothing})
    elseif p.kind=="input" then
        result=ctx.ui.open_input("Enter","value",{submitted=nothing})
    else
        result=ctx.ui.open_picker("Action",{{id="a",label="Apple"}},{},{selected=nothing})
    end
    ctx.storage.set(p.key,result)
    ctx.ui.message("Handle "..result)
end}
"""
SEQUENCE = [
    ("A", "picker", 1),
    ("B", "picker", 2),
    ("A", "confirm", 3),
    ("B", "input", 1),
    ("A", "input", 2),
    ("B", "confirm", 4),
    ("A", "watch", -5),
    ("B", "watch", -6),
    ("A", "picker", 7),
    ("A", "watch", -8),
]
CASES = {
    "handles": [],
    "offline": [],
    "flat": ["new.txt", "海.txt"],
    "tree": ["deep/child.txt", "deep/other"],
    "rewrite": ["deep/child.txt", "deep/child.txt"],
    "ignored": [".gitignore", "ignored.log"],
    "nested-flat": ["deep/child.txt"],
    "reuse": ["new.txt"],
    "closed": ["next"],
    "reopen": ["before", "after"],
    "two": ["both"],
    "missing": ["created"],
}


def handles(exe, reference, root):
    def setup(work, config):
        (work / "sub").mkdir()
        path = config / "second.lua"
        path.write_text(HANDLES.replace("TAG", "B"))
        with (config / "config.toml").open("a") as out:
            out.write(f"second={json.dumps(str(path))}\n")

    frames, records = [], []
    with with_plugin(exe, reference, root, HANDLES.replace("TAG", "A"), setup=setup) as (ed, stored):
        for i, (tag, kind, number) in enumerate(SEQUENCE):
            key = f"reply{i}"
            ed.send(f":Handle{tag} key={key} kind={kind}\r", frame=False)
            ed.sees(f"Handle {number}")
            settle(ed, 0.13)
            frames.append(frame(ed))
            if tag == "A":
                value = stored(key)
            elif reference:
                data = json.loads((root / "config/red/preferences.json").read_text())
                value = data["plugin_storage"]["second:" + key]
            else:
                value = json.loads((root / f"state/red-k1/plugin-second.{key}.json").read_text())
            assert value == number, (tag, kind, value)
            records.append(value)
            if kind in ("input", "confirm"):
                ed.send("j", frame=False)
                settle(ed, 0.12)
                frames.append(frame(ed))
            if kind != "watch":
                ed.send("\x1b", frame=False)
                settle(ed, 0.15)
                frames.append(frame(ed))
    return frames, records


def run(exe, reference, root, name):
    if name == "handles":
        return handles(exe, reference, root)
    if name == "offline":
        root.mkdir()
        body = 'local w=ctx.workspace.watch_directory({path="sub"},function()end); return w.id'
        reply = offline(exe, root, command(body))
        assert reply["code"] == 1 and "watch_id requires a live service" in reply["error"], reply
        return [], [reply]
    folder = root / "work/sub"

    def setup(work, config):
        if name != "missing":
            (folder / "deep").mkdir(parents=True)

    frames, records = [], []
    with with_plugin(exe, reference, root, WATCH, setup=setup) as (ed, stored):

        def send(key, expect):
            ed.send(":" + key + "\r", frame=False)
            ed.sees(expect)
            settle(ed, 0.13)
            frames.append(frame(ed))

        kind = "tree" if name in ("tree", "rewrite") else "reuse" if name == "reuse" else "flat"
        send("Watch kind=" + kind, "Watching -1")
        if name == "two":
            send("Watch kind=flat", "Watching -2")
        if name == "closed":
            send("Close", "Closed 1")
        count = 0
        for i, relative in enumerate(CASES[name], 1):
            if name == "reopen" and i == 2:
                send("Close", "Closed 1")
                send("Watch kind=flat", "Watching -2")
            if name == "missing":
                folder.mkdir()
            path = folder / relative
            contents = "ignored.log\n" if relative == ".gitignore" else "xyz" * i
            path.write_text(contents)
            if kind == "tree":
                # Compare the actual recursive metadata. Set the same mtime
                # on both filesystems including the changed parent directory.
                tick = 1_700_000_000_000_000_000 + i * 1_000_000_000
                for item in (path, path.parent):
                    os.utime(item, ns=(tick, tick))
            if name in ("reuse", "closed", "nested-flat"):
                ed.pump_for(0.46)
            else:
                count += 2 if name == "two" else 1
                ed.sees(f"Changed {count}")
                settle(ed, 0.12)
            frames.append(frame(ed))
            key = f"result{i}"
            send("Inspect key=" + key, f"Recorded {key} ")
            history = stored(key)
            assert len(history) == count, (name, history)
            assert path.read_text() == contents
            records.append(history)
        send("Close", "Closed 2" if name in ("two", "reopen") else "Closed 1")
        (folder / "later").write_text("ignored")
        ed.pump_for(0.40)
        send("Inspect key=done", "Recorded done ")
        assert stored("done") == records[-1]
    return frames, records


def compare(red, cases):
    grids = results = failures = 0
    for case in cases:
        with tempfile.TemporaryDirectory(prefix="dw", dir="/tmp") as tmp:
            root = Path(tmp).resolve() / "dir"
            expected, records = run(red, True, root, case)
            root.rename(root.with_name("rust"))
            actual, got = run(BINARY, False, root, case)
            for i, (a, b) in enumerate(zip(records, got, strict=True)):
                results += 1
                if a != b:
                    failures += 1
                    print(case, i, a, b)
            for i, (a, b) in enumerate(zip(expected, actual, strict=True)):
                grids += 1
                if diff := difference(a, b):
                    print(case, i, diff)
                    failures += 1
    print(f"{grids} watch screens, {results} records, {failures} differences.")
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    args = parser.parse_args()
    compare(args.red.resolve(), args.cases or CASES)
