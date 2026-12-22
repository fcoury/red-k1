"""Check live Lua command arguments and the next invocation after a rejection."""

import argparse
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lua_host import BINARY, difference, frame, settle, with_plugin

PLUGIN = r'''
local red=require("red")
local function show(ctx,args)
    ctx.ui.message("received "..ctx.json.encode(args))
end
red.command {name="Typed",args={word="string?",count="integer",list="array?",meta="object?",ok="boolean?"},run=show}
red.command {name="Raw",arguments=true,run=show}
red.command {name="Empty",run=show}
'''
NEXT = "Typed count=7 word=done"
CASES = {
    "text": ["Typed word=雪 count=42"],
    "tokens": ["Typed count=-3 word=false ok=true"],
    "tables": ['Typed count=1 list=[1,2] meta={"a":false}'],
    "spaces": ["Typed count=1\u2003word=green"],
    "wrong": ["Typed count=wrong", NEXT],
    "absent": ["Typed", NEXT],
    "extra": ["Typed n=1 count=3", NEXT],
    "duplicate": ["Typed count=3 count=4", NEXT],
    "token": ["Typed word", NEXT],
    "array": ["Typed count=1 list={}", NEXT],
    "object": ["Typed count=1 meta=[]", NEXT],
    "null": ["Typed count=1 ok=null", NEXT],
    "raw": ["Raw alpha  β x=y", "Raw"],
    "empty": ["Empty", "Empty extra", "Empty"],
}


def run(exe, reference, root, name):
    frames = []
    with with_plugin(exe, reference, root, PLUGIN) as (ed, _):
        ed.resize(150, 24)
        for command in CASES[name]:
            ed.send(":" + command + "\r", frame=False)
            settle(ed, 0.22)
            frames.append(frame(ed))
    return frames


def compare(red, cases):
    count = failed = 0
    for name in cases:
        with tempfile.TemporaryDirectory(dir="/tmp", prefix="rk-command-") as tmp:
            root = Path(tmp).resolve() / "editor"
            original = run(red, True, root, name)
            root.rename(root.with_name("rust"))
            port = run(BINARY, False, root, name)
            for command, expected, actual in zip(CASES[name], original, port, strict=True):
                count += 1
                if reason := difference(expected, actual):
                    print(name, repr(command), reason)
                    failed += 1
    print(f"{count-failed}/{count} live Lua argument screens matched.")
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    args = parser.parse_args()
    compare(args.red.resolve(), args.cases or CASES)
