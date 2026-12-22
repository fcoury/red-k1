"""Check the Lua row contracts before a sign or decoration replaces its namespace."""

import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lua_host import BINARY

ROWS = {
    "default": 'buffer_index=0,line=0,text="a"',
    "missing-buffer": 'line=0,text="a"',
    "null-buffer": 'buffer_index=red.json.null,line=0,text="a"',
    "negative-buffer": 'buffer_index=-1,line=0,text="b"',
    "negative-line": 'buffer_index=0,line=-1,text="x"',
    "missing-line": 'buffer_index=0,text="x"',
    "text-line": 'buffer_index=0,line="1",text="x"',
    "missing-text": "buffer_index=0,line=0",
    "number": "buffer_index=0,line=0,text=1",
    "unknown": 'buffer_index=0,line=0,text="x",other=true',
    "column": 'buffer_index=0,line=0,text="x",column=2',
    "overflow": 'buffer_index=0,line=0,text="x",priority=2147483648',
    "underflow": 'buffer_index=0,line=0,text="x",priority=-2147483649',
    "fraction": 'buffer_index=0,line=0,text="x",priority=1.5',
    "negative": 'buffer_index=0,line=0,text="x",priority=-2147483648',
    "empty-text": 'buffer_index=0,line=0,text=""',
}
STYLES = {
    "missing-bold": "{italic=false}",
    "missing-italic": "{bold=true}",
    "string-bold": '{bold="yes",italic=false}',
    "numeric-underline": "{bold=false,italic=false,underline=1}",
    "unknown": "{bold=true,italic=false,other=true}",
    "null": "red.json.null",
    "string": '"active"',
    "bad-variant": '{bold=true,italic=false,fg="#ff0000"}',
    "bad-type": "{bold=true,italic=false,bg=1}",
    "missing-blue": "{bold=true,italic=false,bg={Rgb={r=30,g=20}}}",
    "negative-channel": "{bold=true,italic=false,bg={Rgb={r=-1,g=3,b=7}}}",
    "missing-alpha": "{bold=true,italic=false,fg={Rgba={r=1,g=3,b=4}}}",
    "long-channel": "{bold=true,italic=false,fg={Rgb={r=256,g=3,b=4}}}",
    "rgba": "{bold=true,italic=false,fg={Rgba={r=1,g=3,b=4,a=200}}}",
}
DECORATIONS = {
    "bad-anchor": 'anchor="right"',
    "bad-column": "column=-1",
    "end": 'anchor="eol"',
    "repeat": 'repeat_linebreak="yes"',
    "space": "only_whitespace=1",
}
CASES = {}
for kind in ("gutter_signs", "decorations"):
    fields = {**ROWS, **{"style-" + key: ROWS["default"] + ",style=" + value for key, value in STYLES.items()}}
    if kind == "decorations":
        fields.update({key: ROWS["default"] + "," + extra for key, extra in DECORATIONS.items()})
    for key, body in fields.items():
        CASES[kind + "-" + key] = kind, "{{" + body + "}}"
    CASES[kind + "-bad-row"] = kind, "{false}"
    CASES[kind + "-bad-list"] = kind, "{other=1}"
    CASES[kind + "-empty"] = kind, "red.array()"


def run(exe, root, source):
    (root / "mark.lua").write_text(source)
    env = {"HOME": str(root), "XDG_CONFIG_HOME": str(root), "PATH": "/usr/bin:/bin"}
    result = subprocess.run([exe, "plugin", "try", "mark.lua", "Mark", "--json"],
                            env=env, cwd=root, text=True, capture_output=True, timeout=10)
    data = json.loads(result.stdout)
    assert result.returncode in (0, 1) and data["ok"] == (result.returncode == 0), result
    return result.returncode, data, result.stderr


def compare(red, cases):
    matched = rejected = 0
    with tempfile.TemporaryDirectory(prefix="rk-mark-", dir="/tmp") as tmp:
        root = Path(tmp)
        for key in cases:
            kind, rows = CASES[key]
            source = (
                'local red = require("red")\n'
                'red.command {name="Mark",run=function(ctx)\n'
                f'    local rows = {rows}\n'
                f'    ctx.ui.set_{kind}("demo",rows)\n'
                'end}\n'
            )
            expected = run(red, root, source)
            actual = run(BINARY, root, source)
            rejected += expected[0]
            if expected == actual:
                matched += 1
            else:
                print(key, repr(expected[2] or expected[1]["data"]["screen"][0]),
                      repr(actual[2] or actual[1]["data"]["screen"][0]))
    print(f"{matched}/{len(cases)} mark argument replies matched, {rejected} rejected by Rust.")
    if matched != len(cases):
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    args = parser.parse_args()
    compare(args.red.resolve(), args.cases or CASES)
