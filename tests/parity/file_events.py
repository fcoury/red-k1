"""Compare Lua file events, styled screens and disk contents at each operation."""

import argparse
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lua_host import BINARY, difference, frame, settle, with_plugin

PLUGIN = r"""
local red = require("red")
local list = red.array()
for _,name in ipairs({
    "window:layout_changed", "viewport:changed", "editor:resize", "file:opened", "file:saved", "file:reloaded", "file:external_change",
    "buffer:changed", "window:focused", "window:focus_changed", "window:closed", "window:buffer_changed"
}) do
    red.on(name, function(_,payload) table.insert(list,{name,payload}) end)
end
red.command {name="ClearEvents",run=function(ctx)
    list = red.array()
    ctx.ui.message("Cleared")
end}
red.command {name="Events",args={key="string"},run=function(ctx,args)
    ctx.storage.set(args.key,list)
    ctx.ui.message("Events "..args.key.." "..#list)
    list = red.array()
end}
"""
ESC = "\x1b"
REDO = "\x12"
WRITE = ":w!\r"
RELOAD = ":e!\r"
ORIGINAL = "first\nsecond\n"
UPDATED = "updated\nnext\nmore\n"
DISTANT = "updated\nnex\nmore\n"
SHORT = "hi\n"
WIN = "\x17"
WINDOWS = {
    "ctrl-cycle": [WIN + "v", WIN + "s", WIN + WIN, WIN + WIN, WIN + WIN, WIN + "o"],
    "bar": [WIN + "|", WIN + "h", WIN + "|", WIN + "w", WIN + "o"],
    "duplicate": [WIN + "d", WIN + "l", WIN + "d", WIN + "h", WIN + "o"],
    "new-blank": [WIN + "n", WIN + "w", WIN + "n", WIN + "o"],
    "increase": [WIN + "s", WIN + "+", WIN + "-", WIN + "=", WIN + "w", WIN + "+", WIN + "-"],
    "shift": [WIN + "v", WIN + "s", WIN + ">", WIN + "+", WIN + "<", WIN + "-", WIN + "="],
    "resize-horizontal": [WIN + "s", WIN + "rjj" + ESC, WIN + "rk\r", WIN + "w", WIN + "rjj\r"],
    "resize-vertical": [WIN + "v", WIN + "rll" + ESC, WIN + "rh\r", WIN + "w", WIN + "rlll\r"],
    "resize-corner": [WIN + "s", WIN + "v", WIN + "rllj\r", WIN + "rkjh" + ESC, WIN + "="],
    "resize-one": [WIN + "+", WIN + "-", WIN + ">", WIN + "<", WIN + "=", WIN + "r" + ESC],
    "focus": [":vs two.txt\r", WIN + "h", WIN + "w", WIN + "p", WIN + "l", WIN + "c"],
    "close": [":split\r", WIN + "s", WIN + "k", ":only\r"],
    "bnav": [":e two.txt\r", ":bn\r", ":bp\r", "  ", ":b 2\r", ":b#\r"],
    "key-win": [WIN + "v", WIN + "w", WIN + "s", WIN + "W", WIN + "q", WIN + "o"],
    "blank": [":enew\r", ":new\r", ":vnew\r", ":close\r", ":only\r"],
    "small": [":vs\r", (122, 38), WIN + "w", ":e two.txt\r"],
    "dir": [":e .\r", ":e sample.txt\r", ":e two.txt\r"],
    "next": ["j", "gg", ":e two.txt\r", "j", ":buffer-next\r", ":buffer-prev\r", ":b#\r"],
    "split": [":vs two.txt\r", WIN + "w", ":sp extra.txt\r", WIN + "w", WIN + "c"],
    "delete": [":e two.txt\r", ":e extra.txt\r", ":bd\r", ":bd\r"],
    "delete-split": [":vs two.txt\r", ":bd\r", WIN + "w", ":only\r"],
    "shortcuts": [":e two.txt\r", " n", " p", "  ", WIN + "n", WIN + "o"],
    "resize-keys": [WIN + "v", WIN + ">", WIN + "<", WIN + "=", WIN + "z", WIN + "z", WIN + "o"],
    "switch-dir": [":e .\r", ":e other\r", ":e .\r", ":e sample.txt\r"],
    "transpose": [":vs two.txt\r", WIN + "H", WIN + "J", WIN + "K", WIN + "L"],
    "helix-switch": [":e two.txt\r", ":bn\r", ":bp\r", ":b#\r"],
    "helix-split": [":vsplit two.txt\r", WIN + "w", ":split extra.txt\r", WIN + "w", WIN + "c"],
    "helix-hsplit": [":hsplit two.txt\r", WIN + "w", WIN + "v", WIN + "w", WIN + "o"],
    "helix-new": [":new\r", ":vnew\r", WIN + "w", WIN + "c"],
    "helix-bare": [WIN + "v", WIN + "w", WIN + "s", WIN + "l", WIN + "c", WIN + "o"],
    "helix-focus-new": [":hs two.txt extra.txt\r", WIN + "w", WIN + "q", WIN + "w", WIN + "o"],
    "helix-hs-now": [":hs\r", WIN + "w", WIN + "q"],
    "helix-jump": [":hs two.txt\r", "\x0f", WIN + "w"],
}
CASES = {
    **WINDOWS,
    "split-start": [":vs\r", "j3l", "rewrite", WIN + "w", "x", WRITE, "u", WRITE],
    "split-word": ["j3l", ":vs\r", "rewrite", WIN + "w", "x", WRITE, "u", WRITE],
    "split-explicit": [
        "jll",
        ":vs\r",
        "ihead" + ESC,
        "rewrite",
        RELOAD,
        WIN + "w",
        "x",
        WRITE,
        "u",
        WRITE,
    ],
    "hidden": [":e two.txt\r", "update", ":b#\r", "u"],
    "background": ["j3l", ":e two.txt\r", "update", ":b#\r"],
    "helix-hidden": [":e two.txt\r", "update", ":b#\r", "u"],
    "aliases": [":e two.txt\r", ":e extra.txt\r", ":e two.txt\r", ":b#\r", ":e sample.txt\r"],
    "same-file": [RELOAD, ":e two.txt\r", ":e two.txt\r", ":e sample.txt\r"],
    "resize": [(113, 34), (89, 20), (93, 26)],
    "active": ["update", "u", REDO, WRITE],
    "auto": ["l", "update", "x", "u"],
    "same": ["same", RELOAD],
    "reopen": ["update", "again", RELOAD],
    "removed": ["remove", "update", RELOAD],
    "edits": ["l", "A!" + ESC, WRITE, "u", "x"],
    "unicode": ["l", "a!" + ESC, "x", "u", "update", RELOAD],
    "partial": ["l", "i!" + ESC, RELOAD, "u"],
    "dirty": ["iHEAD" + ESC, "update", RELOAD, "u"],
    "guard": ["i!" + ESC, ":e\r", RELOAD],
    "same-edit": ["l", "rX", RELOAD, "u", REDO],
    "vim-column": ["j3l", "update", "u", REDO, RELOAD],
    "vim-clamp": ["j$", "update", RELOAD],
    "vim-short": ["j$", "short", RELOAD],
    "vim-edit": ["j3l", "l", "update", "x", WRITE, "u", WRITE],
    "helix-active": ["update", "u", REDO, RELOAD],
    "short-burst": ["i" + "a" * 60 + ESC, "u"],
    "burst": ["i" + "a" * 300 + ESC, "u"],
}
REWRITTEN = "updated 2\nnext\nmore\n"
EXTERNAL = {"rewrite": REWRITTEN, "update": UPDATED, "again": "second update\nmore\n", "short": SHORT}
INITIAL = {"unicode": "🌊ábc\n", "partial": "no newline"}


def run(exe, reference, root, case):
    start = INITIAL.get(case, ORIGINAL)
    path = root / "work/sample.txt"
    steps = CASES[case]
    # The launch helper checks the final bytes independently at teardown.
    final = start
    for key in steps:
        final = EXTERNAL.get(key, final)
    if case == "edits":
        final = "first!\nsecond\n"

    def setup(work, config):
        path.write_bytes(start.encode())
        (work / "two.txt").write_bytes(b"two\n")
        (work / "extra.txt").write_bytes(b"extra\n")
        (work / "other").mkdir()

    frames, events, files = [], [], []
    options = ["editing_model=helix"] if case.startswith("helix") else []
    with with_plugin(exe, reference, root, PLUGIN, setup=setup, content=final, options=options) as (
        ed,
        stored,
    ):
        ed.send(":ClearEvents\r", frame=False)
        ed.sees("Cleared")
        for i, key in enumerate(steps):
            if isinstance(key, tuple):
                ed.resize(*key)
            elif key in EXTERNAL or key in ("remove", "same"):
                if key == "remove":
                    path.unlink()
                elif key == "same":
                    path.write_bytes(path.read_bytes())
                else:
                    path.write_bytes(EXTERNAL[key].encode())
                # A background change may not repaint the focused buffer.
                ed.pump_for(0.86)
            else:
                ed.send(key, frame=False)
            settle(ed, 0.2)
            frames.append(frame(ed))
            ed.send(f":Events key=v{i}\r", frame=False)
            ed.sees(f"Events v{i} ")
            settle(ed, 0.09)
            history = stored(f"v{i}")
            if case.endswith("burst") and i == 0:
                assert [e[1]["revision"] for e in history] == list(range(1, len(key) - 1))
            if key == WRITE:
                data = path.read_bytes()
                if case == "vim-edit":
                    assert data == (DISTANT if not files else UPDATED).encode(), data
                if case in ("split-start", "split-word", "split-explicit"):
                    edited = (
                        REWRITTEN.replace("updated", "updaed")
                        if case == "split-start"
                        else REWRITTEN.replace("more", "mre")
                    )
                    assert data == (REWRITTEN if files else edited).encode(), data
                files.append(data)
            frames.append(frame(ed))
            events.append(history)
        assert path.read_bytes() == final.encode()
        assert (path.parent / "two.txt").read_bytes() == b"two\n"
        assert (path.parent / "extra.txt").read_bytes() == b"extra\n"
    return frames, events, files


def compare(red, cases):
    total = messages = saves = failures = 0
    for case in cases:
        with tempfile.TemporaryDirectory(prefix="ev", dir="/tmp") as tmp:
            root = Path(tmp).resolve() / "dir"
            expected, before, writes = run(red, True, root, case)
            root.rename(root.with_name("rust"))
            actual, after, files = run(BINARY, False, root, case)
            assert writes == files, (case, writes, files)
            saves += len(files)
            for i, (left, right) in enumerate(zip(before, after, strict=True)):
                messages += len(left)
                if left != right:
                    failures += 1
                    print(case, i, "events", str(left)[:400], str(right)[:400])
            for i, (a, b) in enumerate(zip(expected, actual, strict=True)):
                total += 1
                if diff := difference(a, b):
                    failures += 1
                    print(case, i, diff)
    print(f"{total} file grids, {messages} callbacks, {saves} saves, {failures} differences.")
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    args = parser.parse_args()
    compare(args.red.resolve(), args.cases or CASES)
