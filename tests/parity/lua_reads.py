"""Compare the Lua buffer and selection APIs, including unsaved ranges and anchors."""

import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lua_host import BINARY, difference, frame, settle, with_plugin

TEXT = "a🌊écde\n  second line\n\tlast\n"
ESC, BLOCK = "\x1b", "\x16"
READ = ":ReadRows\r"
CALLBACK = ":ReadLater\r"
SHOW = ":Capture\r"
SELECT = "X"
LATER = "Z"
STEPS = {
    "empty": "", "one": "a", "terminated": "a\n", "tail": "a\nb",
    "mixed": "α\r\nβ\n終", "crlf": "零\r\n🌊\r\n\r\nlast\r\n",
    "carriage": "ab\rcd\ref", "separators": "a\u2028b\u2029c\nlast",
    "blank": "\n\ntwo\n\n", "unicode": "a🌊\né\n雪", "long": "a" * 8192 + "\nlast",
}
CASES = {
    **{name: [READ] for name in STEPS},
    "edit": [READ, "joadded", ESC, READ, "u", READ],
    "callback": [CALLBACK, "jdd", CALLBACK, "u", CALLBACK],
    "normal": [SHOW, "j", SELECT],
    "later": [LATER, "l", "v", "2l", LATER, ESC, LATER],
    "line-callback": ["j", "V", "k", LATER, ESC, SHOW],
    "selection-change": ["l", "v", "l", SELECT, "d", SHOW, "u", SHOW],
    "visual-step": ["j4l", "v", SELECT, "l", SELECT, "h", SELECT, ESC, SHOW],
    "visual": ["l", "v", SELECT, "2l", SELECT, "j", SELECT, ESC, SHOW],
    "reverse": ["j5l", "v", SELECT, "3h", SELECT, "k", SELECT, ESC],
    "swap": ["l", "v", "2l", SELECT, "o", SELECT, "j", SELECT, ESC],
    "lines": ["2l", "V", SELECT, "j", SELECT, "k", SELECT, ESC],
    "lines-back": ["j3l", "V", "k", SELECT, ESC],
    "block": ["l", BLOCK, "2l", SELECT, "j", SELECT, ESC],
    "block-back": ["j4l", BLOCK, "k", SELECT, "h", SELECT, ESC],
    "block-tab": ["G", BLOCK, "k", SELECT, "k", SELECT, ESC],
    "line-end": ["v", "$", SELECT, "j", SELECT, ESC],
    "all": ["ggVG", SELECT, ESC, "gv", SELECT, ESC],
    "object": ["j", "viw", SELECT, ESC],
    "second": [":e other.txt\r", "l", "v", "4l", SELECT, ESC, ":b#\r", SHOW],
    "split": [":vs other.txt\r", "v", "4l", SELECT, ESC, "\x17w", "V", SELECT, ESC],
    "visual-command": ["v", "l", SHOW, ESC],
    "helix": [SHOW, "l", "v", "j", SHOW, ESC, SHOW],
    "helix-cancel": ["l", "v", "2l", ":Ca", ESC, "j", SHOW],
    "helix-backspace": ["l", "v", "2l", ":", "\x7f", "j", SHOW],
    "helix-submit": ["l", "v", "2l", ":set number\r", "j", SHOW],
    "helix-empty": ["v", ":", "\r", "j", SHOW],
    "helix-unknown": ["v", "j", ":FooBarNotDefined\r", "l", SHOW],
}
KEYS = "".join(
    f'[keys.{mode}]\nX={{PluginCommand="Capture"}}\nZ={{PluginCommand="CaptureLater"}}\n'
    for mode in ("normal", "visual", "visual_block", "visual_line")
)
PLUGIN = r'''
local red = require("red")
local n = 0
local function report(ctx, value)
    n = n + 1
    local data = {kind=type(value), value=value}
    ctx.storage.set("read"..n, data)
    ctx.ui.message("Read #"..n)
    return data
end
red.command {name="Capture", run=function(ctx)
    return report(ctx, ctx.editor.selection())
end}
red.command {name="CaptureLater", run=function(ctx)
    ctx.editor.selection(function(value,id)
        report(ctx,value)
    end)
end}
red.command {name="ReadRows", run=function(ctx)
    local text = ctx.buffers.text
    local rows = red.array()
    local function read(...)
        local data = text(...)
        table.insert(rows,data.text)
    end
    read()
    read(0,0)
    read(0,1)
    read(1,2)
    read(1,3)
    read(1)
    read(2,1)
    read(0,80)
    read(99,100)
    read(-1,1)
    read(1,-1)
    read("1","2")
    read(1.7,2.8)
    read(nil,1)
    read("+1","2")
    read(" 1","2 ")
    read("1.5","2.1")
    read("0x1","0b10")
    read("++1","2")
    read("1_0","3")
    read(-1.5,2)
    read(1,-0.5)
    read("18446744073709551615")
    read("18446744073709551616")
    return report(ctx,rows)
end}
red.command {name="ReadLater", run=function(ctx)
    ctx.buffers.text(1,3,function(value,id)
        report(ctx,value)
    end)
end}
'''


def prepare(work, config):
    (work / "other.txt").write_text("different\nfile\n")


def run(exe, reference, root, case):
    text = STEPS.get(case, TEXT)
    options = ["editing_model=helix"] if case.startswith("helix") else []
    frames, records = [], []
    with with_plugin(exe, reference, root, PLUGIN, content=text, options=options, setup=prepare,
                     settings=KEYS if not options else "") as (ed, stored):
        for step in CASES[case]:
            ed.send(step, frame=False)
            if case == "visual-command" and step == SHOW:
                ed.sees('command "Capture" does not support a line range')
            elif step in (READ, CALLBACK, SELECT, LATER, SHOW):
                key = len(records) + 1
                ed.sees("Read #" + str(key))
                records.append(stored("read" + str(key)))
            settle(ed, 0.14)
            frames.append(frame(ed))
    return frames, records


def offline(exe, root, name):
    (root / "query.lua").write_text(PLUGIN)
    (root / "input.json").write_text(json.dumps({"buffers": [{"name": "sample.txt", "text": STEPS[name]}]}))
    env = {"HOME": str(root), "XDG_CONFIG_HOME": str(root), "PATH": "/usr/bin:/bin"}
    proc = subprocess.run([exe, "plugin", "try", "query.lua", "ReadRows", "--fixture", "input.json", "--json"],
                          cwd=root, env=env, text=True, capture_output=True, timeout=10, check=True)
    return json.loads(proc.stdout)["data"]["result"]


# These eight screens are still open. Check the exact affected rows or
# glyphs separately so a correct plugin reply never implies display parity.
BREAK_ROWS = {
    "carriage": (["  1 ab", "  2 cd", "  3 ef"], ["  1 ab·cd·ef", "", ""]),
    "separators": (["  1 a·", "  2 b·", "  3 c", "  4 last"], ["  1 a·b·c", "  2 last", "", ""]),
}


def unresolved(name, index, a, b):
    if name in BREAK_ROWS:
        red, k1 = BREAK_ROWS[name]
        n = len(red)
        assert a[0][:n] == red and b[0][:n] == k1
        assert a[0][n:] == b[0][n:] and a[1:3] == b[1:3]
        assert [c for c in a[3] if c[0] > n] == [c for c in b[3] if c[0] > n]
        return True
    if (name == "block" and index in (4, 5)) or (name == "block-back" and 2 <= index <= 5):
        assert a[:3] == b[:3]
        points = [(1, 9, "d")]
        if name == "block-back":
            points.append((2, 7, "e") if index < 4 else (2, 6, "s"))
        changes = [(x, y) for x, y in zip(a[3], b[3], strict=True) if x != y]
        assert [x[:3] for x, y in changes] == [y[:3] for x, y in changes] == points
        for x, y in changes:
            assert x[3:] == (b"", b"217;217;223", b"95;95;103")
            assert y[3:] == (b"", b"216;216;222", b"16;16;20")
        return True
    return False


def compare(red, cases):
    frames = values = offline_checks = mismatches = pending = 0
    for name in cases:
        with tempfile.TemporaryDirectory(prefix="rk-lua-reads-", dir="/tmp") as tmp:
            root = Path(tmp).resolve() / "home"
            left, expected = run(red, True, root, name)
            root.rename(root.with_name("rust"))
            right, actual = run(BINARY, False, root, name)
            if name in STEPS:
                a = offline(red, root.parent, name)
                b = offline(BINARY, root.parent, name)
                if a != expected[0] or b != actual[0]:
                    print(name, "offline values", str(a)[:200], str(b)[:200])
                    mismatches += 1
                offline_checks += 1
            for i, (a, b) in enumerate(zip(expected, actual, strict=True)):
                values += 1
                if a != b:
                    print(name, i, str(a)[:280], str(b)[:280])
                    mismatches += 1
            for i, (a, b) in enumerate(zip(left, right, strict=True)):
                if unresolved(name, i, a, b):
                    pending += 1
                    continue
                frames += 1
                if diff := difference(a, b):
                    print(name, i, diff)
                    mismatches += 1
    print(f"{frames} grids, {values} live replies, {offline_checks} fixtures, "
          f"{pending} open display differences, {mismatches} unexpected differences.")
    if mismatches:
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    args = parser.parse_args()
    compare(args.red.resolve(), args.cases or CASES)
