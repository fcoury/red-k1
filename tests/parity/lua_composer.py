"""Replay Lua composers with a second plugin listening for the same event IDs."""

import argparse
import json
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lua_host import BINARY, check_live_only, difference, frame, settle, with_plugin

ESC, ENTER, CANCEL = "\x1b", "\r", "\x03"
UP, DOWN = ESC + "[A", ESC + "[B"
PASTE = ESC + "[200~line 1\r\nline 2 🌊" + ESC + "[201~"
CASES = {
    "callback": ["open", "typed", ENTER],
    "callback-cancel": ["open", "hello", CANCEL],
    "submit": ["open", "first 雪", ENTER],
    "cancel": ["open", "not sent", CANCEL],
    "escape": ["open", "not sent", ESC, ESC],
    "seed": ["open", ENTER],
    "empty": ["open", ENTER, "   ", ENTER, "now ready", ENTER],
    "paste": ["open", PASTE, ENTER],
    "edit": ["open", "alpha beta", ESC, "b", "dw", "u", "A", "!", ENTER],
    "arrows": ["open", "draft", UP, UP, DOWN, DOWN, ENTER],
    "history": ["open", "draft", "\x10", "\x10", "\x0e", "\x0e", ENTER],
    "recall": ["open", "\x10", ENTER],
    "narrow": ["open", "one two three " * 6, (48, 16), UP, ESC, "0", (113, 28), ENTER],
    "custom-id": ["save-query", "open", "answer", ENTER],
    "reserved-id": ["save-query", "save-other", "open", "answer", ENTER],
    "zero": ["open", "value", ENTER],
    "minimum": ["open", "value", ENTER],
    "maximum": ["open", "value", ENTER],
    "overflow": ["open", "value", ENTER],
    "string": ["open", "value", ENTER],
    "fraction": ["open", "value", ENTER],
    "cancel-history": ["save-query", "open", CANCEL],
    "repeat": ["open", "first", ENTER, "open", "second", CANCEL],
    "light": ["open", "draft", ESC, "dd", "u", ENTER],
    "helix": ["open", "abc", ESC, "0", "x", ENTER],
}

PLUGIN = r'''
local red = require("red")
local id = NUMBER
local records = red.array()
local function record(kind, text)
    records[#records+1]={kind=kind,text=text or red.json.null}
    red.storage.set("calls"..#records,records)
    red.ui.message("Recorded "..#records)
end
red.on("composer:submitted:"..id, function(_,text) record("sent",text) end)
red.on("composer:cancelled:"..id, function(_,value) record("cancel",value) end)
local function remember(ctx, key)
    ctx.ui.picker {title=tostring(key),items={{id="saved",label="prior"}},
        selected=function() ctx.ui.message("Query stored") end}
end
red.command {name="Remember",run=function(ctx) remember(ctx, id) end}
red.command {name="Another",run=function(ctx) remember(ctx, 301) end}
red.command {name="Compose",run=function(ctx)
    local seed = SEED
    local history = {"oldest","latest"}
    if MODERN then
        ctx.ui.open_composer("Review",seed,history,{
            submitted=function(text) record("sent",text) end,
            cancelled=function() record("cancel") end,
        })
    else
        local event = INPUT
        ctx.ui.open_agent_composer("Review",event,seed,history)
    end
end}
'''
OTHER = r'''
local red = require("red")
red.command {name="Ready",run=function(ctx) ctx.ui.message("Listener ready") end}
local function observed(ctx) ctx.storage.set("unexpected",true) end
red.on("composer:submitted:NUMBER",observed)
red.on("composer:cancelled:NUMBER",observed)
'''


def run(exe, reference, root, case):
    number = 802 if case in ("reserved-id", "cancel-history") else 301
    raw, number = {
        "zero": (0, 0), "minimum": (-2**31, -2**31), "maximum": (2**31-1, 2**31-1),
        "overflow": (2**31, 1), "string": ("309", 309), "fraction": (311.5, 311),
    }.get(case, (number, number))
    seed = "  first\n  next  " if case == "seed" else ""
    plugin = (PLUGIN.replace("NUMBER", str(number)).replace("SEED", json.dumps(seed))
              .replace("INPUT", json.dumps(raw)).replace("MODERN", str(case.startswith("callback")).lower()))
    if reference and case == "submit":
        check_live_only(exe, root.parent, plugin, "Compose")
    cfg = root / ("config/red" if reference else "config/red-k1")
    prefs = cfg / "preferences.json"

    def prepare(workspace, config):
        path = config / "other.lua"
        path.write_text(OTHER.replace("NUMBER", str(number)))
        with (config / "config.toml").open("a") as f:
            f.write(f"other={json.dumps(str(path))}\n")

    options = {"light": ["theme=red-light.json"], "helix": ["editing_model=helix"]}.get(case, [])
    frames = []
    queries = []
    recorded = 0
    with with_plugin(exe, reference, root, plugin, setup=prepare, options=options) as (ed, storage):
        ed.send(":Ready\r", frame=False)
        ed.sees("Listener ready")
        for step in CASES[case]:
            if step in ("save-query", "save-other"):
                key = number if step == "save-query" else 301
                ed.send(":Remember\r" if key == number else ":Another\r", frame=False)
                ed.sees("prior")
                ed.send("prior\r", frame=False)
                ed.sees("Query stored")
                q = json.loads(prefs.read_bytes())["picker_history"]
                assert q[f"picker:{key}"] == ["prior"], q
                queries.append(q)
            elif step == "open":
                ed.send(":Compose\r", frame=False)
                ed.sees("Review")
            elif isinstance(step, tuple):
                ed.resize(*step)
            else:
                ed.send(step, frame=False)
            settle(ed, 0.18)
            if f"Recorded {recorded + 1}" in ed.lines.get(ed.rows, ""):
                recorded += 1
            frames.append(frame(ed))
        total = 2 if case == "repeat" else 1
        calls = storage("calls" + str(total))
        assert len(calls) == total and recorded == total, (case, calls, ed.screen)
        data = json.loads(prefs.read_bytes()) if prefs.exists() else {}
        if reference:
            assert "other:unexpected" not in data.get("plugin_storage", {})
        else:
            assert not (root / "state/red-k1/plugin-other.unexpected.json").exists()
        queries.append(data.get("picker_history", {}))
        if case == "reserved-id":
            assert queries[-1] == {"picker:301": ["prior"]}, queries
        return frames, (calls, queries)


def compare(red, cases):
    total = failed = events = 0
    for name in cases:
        with tempfile.TemporaryDirectory(dir="/tmp", prefix="rk-composer-") as tmp:
            home = Path(tmp).resolve() / "home"
            original, expected = run(red, True, home, name)
            home.rename(home.with_name("rust"))
            port, actual = run(BINARY, False, home, name)
            assert expected == actual, (name, expected, actual)
            events += len(expected[0])
            for i, (a, b) in enumerate(zip(original, port, strict=True)):
                total += 1
                if reason := difference(a, b):
                    print(name, i, reason)
                    failed += 1
    print(f"{total-failed}/{total} composer grids, {events} owner replies and {len(cases)} history checks.")
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    args = parser.parse_args()
    compare(args.red.resolve(), args.cases or CASES)
