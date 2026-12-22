"""Compare namespaced Lua signs on their own and alongside language diagnostics."""

import argparse
import json
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import diagnostics
from lua_host import BINARY, difference, frame, settle, with_plugin

PLAIN = "first line\nsecond row\nthird 🌊\nlast\n"
LONG = ("many words " * 13 + "\n") * 4
SPLIT = "\x17v"
CASES = {
    "defaults": ["Set", "j", "Erase"],
    "style": ["Paint", "j", "Refresh", "Erase"],
    "light": ["Paint", "Set", "Erase"],
    "unicode": ["Wide", "jj", "Set", "Erase"],
    "priority": ["High", "Low", "ClearHigh", "ClearLow"],
    "reverse": ["Low", "High", "ClearLow", "ClearHigh"],
    "same-set": ["Clash", "Reverse", "Erase"],
    "tie": ["Alpha", "Zulu", "ClearAlpha", "ClearZulu"],
    "tie-back": ["Zulu", "Alpha", "ClearZulu", "ClearAlpha"],
    "equal": ["Twice", "Refresh", "Erase"],
    "empty": ["Set", "None", "Set", "Erase"],
    "negative": ["Low", "Negative", "ClearLow", "Erase"],
    "replace": ["High", "Set", "Lower", "Erase", "ClearHigh"],
    "split": ["Set", SPLIT, "j", "\x17h", "Paint", "Erase"],
    "relative": ["Set", "G", "gg", "Erase"],
    "helix": ["Set", "j", "j", "Erase"],
    "nowrap": ["Paint", (44, 15), "$", "0", "Erase"],
    "wrap": [(46, 16), "Paint", "j", "gj", "G", "gg", "Erase"],
    "bounds": ["Set", "Elsewhere", "Set", "Erase"],
    "peer": ["Low", "Peer", "High", "ClearHigh", "ClearPeer", "ClearLow"],
    "peer-tie": ["Peer", "TiePeer", "Erase", "ClearPeer"],
    "notes": ["Low", "High", "ClearHigh", "ClearLow"],
    "notes-ties": ["Before", "After", "ClearAlpha", "ClearZulu"],
    "notes-hidden": ["Low", "ClearLow"],
    "notes-none": ["Low", "ClearLow"],
    "notes-levels": ["Mixed", "Erase"],
}
COMMANDS = {
    "Set": 'set("main", {mark(0,"A"),mark(1,"!"),mark(2,"99")})',
    "Erase": 'clear("main")',
    "None": 'set("main", red.array())',
    "Paint": 'set("main", {mark(0,"X",1,face),mark(1,"YZ",2,colored),mark(3,"🌊",3,face)})',
    "Refresh": 'set("main", {mark(1,"r",10,face)})',
    "Wide": 'set("main", {mark(0,"雪"),mark(1,"🌊"),mark(2,"é!"),mark(3,"█")})',
    "High": 'set("high", rows("H",51))',
    "Lower": 'set("high", rows("h",1))',
    "Low": 'set("low", rows("L",10))',
    "Negative": 'set("main", rows("-", -20))',
    "ClearHigh": 'clear("high")',
    "ClearLow": 'clear("low")',
    "TiePeer": 'set("main", rows("M", 15))',
    "Clash": 'set("main", {mark(1,"H",33),mark(1,"L",10)})',
    "Reverse": 'set("main", {mark(1,"L",10),mark(1,"H",33)})',
    "Twice": 'set("main", {mark(0,"A"),mark(0,"B"),mark(1,"c",10),mark(1,"d")})',
    "Alpha": 'set("alpha", rows("A", 10))',
    "Zulu": 'set("zulu", rows("Z", 10))',
    "Before": 'set("alpha", levels("B",0))',
    "After": 'set("zulu", levels("A",0))',
    "ClearAlpha": 'clear("alpha")',
    "ClearZulu": 'clear("zulu")',
    "Mixed": 'set("main", {mark(0,"a",39),mark(1,"b",31),mark(2,"c",19),mark(3,"d",16)})',
    "Elsewhere": 'set("main", {mark(100,"M"),{buffer_index=5,line=0,text="Z"}})',
}
PLUGIN = r'''
local red = require("red")
local set,clear = red.ui.set_gutter_signs,red.ui.clear_gutter_signs
local face = {fg={Rgb={r=14,g=190,b=65}},bg=red.json.null,bold=true,italic=true}
local colored = {fg={Rgb={r=14,g=190,b=65}},bg={Rgb={r=130,g=30,b=90}},bold=false,italic=false}
local function mark(line,text,priority,style)
    return {buffer_index=0,line=line,text=text,priority=priority,style=style}
end
local function rows(text,priority)
    return {mark(0,text,priority),mark(1,text,priority),mark(2,text,priority),mark(3,text,priority)}
end
local function levels(text,extra)
    return {mark(0,text,40+extra),mark(1,text,30+extra),mark(2,text,20+extra),mark(3,text,15+extra)}
end
''' + "".join(
    f'red.command {{name="Sign{name}",run=function(ctx) {body} ctx.ui.message("Posted {name}") end}}\n'
    for name, body in COMMANDS.items()
)


PEER = r'''
local red = require("red")
red.command {name="SignPeer",run=function(ctx)
    ctx.ui.set_gutter_signs("peer",{{buffer_index=0,line=1,priority=15,text="P"}})
    ctx.ui.message("Posted Peer")
end}
red.command {name="SignClearPeer",run=function(ctx)
    ctx.ui.clear_gutter_signs("peer")
    ctx.ui.message("Posted ClearPeer")
end}
'''


def prepare_peer(work, cfg):
    script = cfg / "peer.lua"
    script.write_text(PEER)
    with (cfg / "config.toml").open("a") as file:
        file.write(f"peer={json.dumps(str(script))}\n")


def run(exe, reference, home, case):
    source = LONG if case in ("nowrap", "wrap") else PLAIN
    filename = "sample.txt"
    options = {
        "relative": ["relative_line_numbers=true"], "light": ["theme=red-light.json"],
        "helix": ["editing_model=helix"], "wrap": ["wrap=true"], "nowrap": ["wrap=false"],
        "notes-none": ["diagnostics.icon_style=none"], "notes-hidden": ["diagnostics.gutter_signs=false"],
    }.get(case, [])
    notes = case.startswith("notes")
    if notes:
        args = [str(diagnostics.FIXTURE), "events", "notes.json"]
        options.extend(["lsp.enabled=true", f"lsp.servers.rust.command={json.dumps(sys.executable)}",
                        f"lsp.servers.rust.args={json.dumps(args)}"])
        filename, source = "main.rs", diagnostics.SOURCE

    setup = prepare_peer if case.startswith("peer") else diagnostics.prepare if notes else None
    frames = []
    with with_plugin(exe, reference, home, PLUGIN, options=options, name=filename, content=source,
                     setup=setup) as (ed, _):
        if notes:
            ed.sees("missing name")
        for step in CASES[case]:
            if step in COMMANDS or step in ("Peer", "ClearPeer"):
                ed.send(":Sign" + step + "\r", frame=False)
                ed.sees("Posted " + step)
            elif isinstance(step, tuple):
                ed.resize(*step)
            else:
                ed.send(step, frame=False)
            settle(ed, 0.16)
            frames.append(frame(ed))
    return frames


def compare(red, cases):
    count = failed = 0
    for name in cases:
        with tempfile.TemporaryDirectory(prefix="rk-signs-", dir="/tmp") as tmp:
            root = Path(tmp).resolve() / "home"
            expected = run(red, True, root, name)
            root.rename(root.with_name("rust"))
            actual = run(BINARY, False, root, name)
            for i, (a, b) in enumerate(zip(expected, actual, strict=True)):
                count += 1
                if reason := difference(a, b):
                    print(name, i, reason)
                    failed += 1
    print(f"{count-failed}/{count} gutter sign grids across {len(cases)} workflows.")
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    args = parser.parse_args()
    compare(args.red.resolve(), args.cases or CASES)
