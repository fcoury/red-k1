"""Compare Lua text decorations, ownership and anchor positions across real editors."""

import argparse
import json
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lua_host import BINARY, difference, frame, settle, with_plugin

ESC, ENTER = "\x1b", "\r"
PLAIN = "    alpha beta\n   second line\n\n  \nlast line\n"
LONG = ("    " + "many words " * 10 + "here\n") * 3
WIDE = "\tfirst🌊é\n  é雪🙂last\nsecond\n\n  🌊 end\n"
CASES = {
    "column": ["Column", "j", "j", "Clear"],
    "edge": ["Edge", "j", "Clear"],
    "end": ["End", "j", "$", "Clear"],
    "right": ["Right", (41, 12), "j", (121, 16), "Clear"],
    "style": ["Face", "j", "k", "Clear"],
    "color": ["Color", "j", "k", "Clear"],
    "light": ["Color", "End", "Clear"],
    "grid": ["Column", "End", "Right", "Clear"],
    "priorities": ["Above", "Below", "DropAbove", "DropBelow"],
    "reverse": ["Below", "Above", "DropBelow", "DropAbove"],
    "tied": ["Below", "Tie", "Again", "DropBelow", "DropAbove"],
    "inline-order": ["Order", "Reverse", "Same", "Clear"],
    "blank": ["Space", "jj", "Clear"],
    "tabs": ["Space", "j", "Clear"],
    "unicode": ["Column", "End", "Right", "Clear"],
    "split": ["End", ":vs\r", "j", "Right", "\x17w", "Clear"],
    "split-different": ["Column", ":vs other.txt\r", "Other", "\x17w", "Clear"],
    "buffer": ["Column", ":e other.txt\r", ":b#\r", "Clear"],
    "active": ["Face", "j", "v", "5l", ESC, "Clear"],
    "visual": ["Overlay", "j", "0", "v", "4l", ESC, "Clear"],
    "search": ["Overlay", "/second\r", ":noh\r", "Clear"],
    "helix": ["Column", "j", "l", "Clear"],
    "helix-color": ["Color", "j", "v", "4l", ESC, "Clear"],
    "helix-light": ["Color", "j", "v", "4l", ESC, "Clear"],
    "helix-ayu": ["Color", "j", "v", "4l", ESC, "Clear"],
    "helix-atom": ["Color", "j", "v", "4l", ESC, "Clear"],
    "wrapped-column": [(40, 16), "Column", "gj", "j", "Clear"],
    "wrapped-end": [(40, 16), "End", "gj", "j", "Clear"],
    "wrapped-right": [(40, 16), "Right", "j", "Clear"],
    "wrapped-space": [(40, 16), "Repeat", "j", "Clear"],
    "wrapped-repeat": [(40, 16), "Every", "j", "Clear"],
    "wrapped-flat": [(40, 16), "Repeat", "j", "Clear"],
    "horizontal": [(40, 16), "Column", "$", "0", "Clear"],
    "off-end": [(40, 16), "End", "$", "0", "Clear"],
    "off-right": [(40, 16), "Right", "$", "0", "Clear"],
    "off-repeat": [(40, 16), "Every", "$", "0", "Clear"],
    "shrink": ["Repeat", (30, 10), (106, 20), "Clear"],
    "markdown": ["End", "jj", "Right", "gg", "Clear"],
}

COMMANDS = {
    "Column": 'put({{line=0,column=2,text="!"},{line=1,text="#"},{line=2,column=0,text="X"}})',
    "Edge": 'put({{line=0,column=14,text="!"},{line=1,column=52,text="X"},{line=2,column=1,text="+"}})',
    "End": 'put(all({anchor="eol",text=" :hint",column=2,style=face}))',
    "Right": 'put(all({anchor="right_align",text="☃ tail",column=7}))',
    "Face": 'put(all({text="Hi",column=2,style=face}))',
    "Color": 'put(all({text="é",column=2,style=colored}))',
    "Overlay": 'put(all({text="SAMPLE",column=3,style=face}))',
    "Above": 'set("above",all({column=2,text="H",priority=15}))',
    "Below": 'set("below",all({column=2,text="L",priority=-5}))',
    "Tie": 'set("above",all({column=2,text="T",priority=-5}))',
    "Again": 'set("below",all({column=2,text="A",priority=-5}))',
    "Order": 'put({{line=1,text="H",priority=13},{line=1,text="L",priority=2}})',
    "Reverse": 'put({{line=1,text="L",priority=2},{line=1,text="H",priority=13}})',
    "Same": 'put({{line=1,text="A"},{line=1,text="B"}})',
    "Space": 'put(all({text="||||||||",only_whitespace=true,style=face}))',
    "Repeat": 'put(all({text="· · ·",only_whitespace=true,repeat_linebreak=true,style=face}))',
    "Every": 'put(all({text="XX",column=7,repeat_linebreak=true}))',
    "Other": 'put({{buffer_index=0,line=1,column=1,text="A"},{buffer_index=1,line=1,column=1,text="B"}})',
    "DropAbove": 'clear("above")',
    "DropBelow": 'clear("below")',
    "Clear": 'clear("demo")',
}

PLUGIN = r'''
local red = require("red")
local set,clear = red.ui.set_decorations,red.ui.clear_decorations
local face = {fg={Rgb={r=35,g=171,b=64}},bg=red.json.null,bold=true,italic=true}
local colored = {fg={Rgb={r=12,g=172,b=230}},bg={Rgb={r=74,g=45,b=137}},bold=false,italic=false,underline=true}
local function put(rows)
    set("demo",rows)
end
local function all(fields)
    local items=red.array()
    for i=0,4 do
        local row={line=i}
        for k,v in pairs(fields) do row[k]=v end
        table.insert(items,row)
    end
    return items
end
''' + "".join(
    f'red.command {{name="Mark{name}",run=function(ctx) {body} ctx.ui.message("Marked {name}") end}}\n'
    for name, body in COMMANDS.items()
)


def prepare(root, _cfg):
    (root / "other.txt").write_text("unchanged\nother file\n")


def run(exe, reference, home, name):
    options = []
    source, path = PLAIN, "sample.txt"
    if name == "markdown":
        source, path = "First\n\nThis is **bold** with [label](path).\n\nOther line\n", "sample.md"
    if name in ("tabs", "unicode"):
        source = WIDE
    if name.startswith("wrapped-") or name == "shrink":
        options.append("wrap=true")
        source = LONG
    if name.startswith("off-") or name == "horizontal":
        options.append("wrap=false")
        source = LONG
    if name == "wrapped-flat":
        options.append("breakindent=false")
    if name.startswith("helix"):
        options.append("editing_model=helix")
    if name in ("light", "helix-light"):
        options.append("theme=red-light.json")
    if name == "helix-ayu":
        options.append("theme=ayu-dark.json")
    if name == "helix-atom":
        options.append("theme=atom-one-light.json")
    frames = []
    with with_plugin(exe, reference, home, PLUGIN, options=options, name=path,
                     content=source, setup=prepare) as (ed, _):
        for step in CASES[name]:
            if step in COMMANDS:
                ed.send(":Mark" + step + ENTER, frame=False)
                ed.sees("Marked " + step)
            elif isinstance(step, tuple):
                ed.resize(*step)
            else:
                ed.send(step, frame=False)
            settle(ed, 0.16)
            frames.append(frame(ed))
        assert (home / "work/other.txt").read_text() == "unchanged\nother file\n"
    return frames


def compare(red, cases):
    count = failed = 0
    for name in cases:
        with tempfile.TemporaryDirectory(prefix="rk-decorations-", dir="/tmp") as tmp:
            root = Path(tmp).resolve() / "home"
            expected = run(red, True, root, name)
            root.rename(root.with_name("rust"))
            actual = run(BINARY, False, root, name)
            for i, (a, b) in enumerate(zip(expected, actual, strict=True)):
                count += 1
                if reason := difference(a, b):
                    print(name, i, reason)
                    failed += 1
    print(f"{count-failed}/{count} decoration grids across {len(cases)} workflows.")
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    args = parser.parse_args()
    compare(args.red.resolve(), args.cases or CASES)
