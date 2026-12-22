"""Compare the live Lua editor state, layout, restore events and persisted edits."""

import argparse
from pathlib import Path
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lua_host import with_plugin, BINARY, frame, difference, settle

TEXT = "e\u0301🌊 abc\n" + "".join(f"line {i}\n" for i in range(2, 81))
FILES = {"sample.txt": TEXT, "other.txt": "one\nsecond\nend\n", "third.txt": "αβγ\n"}
PLUGIN = """
local red = require("red")
local saved
red.command {name="Capture", run=function(ctx)
    local state, err = ctx.editor.state()
    saved = state
    ctx.storage.set("capture", {snapshot=state, error=err})
    ctx.ui.message("capture complete")
end}
"""
CAPTURE, ESC, SWITCH = ":Capture\r", "\x1b", "\x17w"
CASES = {
    "first": [CAPTURE],
    "graphemes": ["2l", CAPTURE],
    "dirty": ["A!", ESC, CAPTURE],
    "hidden": ["2l", ":e other.txt\r", "j2l", CAPTURE],
    "hidden-page": ["41Gzz", ":e other.txt\r", CAPTURE],
    "alias": [":e alias.txt\r", CAPTURE],
    "gap": [":enew\r", "ifirst", ESC, ":e other.txt\r", CAPTURE],
    "unnamed": [":enew\r", "iuntitled", ESC, CAPTURE],
    "empty-path": [":e new.txt\r", "iunsaved", ESC, CAPTURE],
    "same-file": ["j", ":vs\r", "3G", CAPTURE],
    "first-pane": ["j", ":vs\r", "3G", SWITCH, CAPTURE],
    "nested": ["2l", ":vs other.txt\r", "j", ":sp third.txt\r", "l", CAPTURE],
    "page": ["3\x04", CAPTURE],
    "wrap": [":set nowrap\r", "17G", CAPTURE],
    "helix": ["jl", CAPTURE],
    "tree": ["\x05", "\x17l", CAPTURE],
}


def prepare(root, cfg):
    for name, content in FILES.items():
        (root / name).write_text(content)
    (root / "alias.txt").symlink_to("other.txt")


def check_time(state, home, started):
    assert state["cwd"] == str(home / "work"), state
    assert started <= state.pop("saved_at") <= int(time.time()), state
    for item in state["buffers"]:
        assert set(item) == {"index", "path", "dirty", "cursor", "viewport_top"}, item


def run(exe, reference, home, name):
    options = ["editing_model=helix"] if name.startswith("helix") else []
    started = int(time.time())
    views, replies = [], []
    with with_plugin(exe, reference, home, PLUGIN, content=TEXT, options=options, setup=prepare) as (ed, read):
        ed.resize(112, 24)
        settle(ed, 0.16)
        for step in CASES[name]:
            ed.send(step, frame=False)
            if step == CAPTURE:
                ed.sees("capture complete")
                data = read("capture")
                if "snapshot" in data:
                    check_time(data["snapshot"], home, started)
                replies.append(data)
            settle(ed, 0.2 if step.startswith(":") or step == "\x05" else 0.12)
            if step == CAPTURE:
                views.append(frame(ed))
        for path, content in FILES.items():
            assert (home / "work" / path).read_bytes() == content.encode()
    return views, replies


def compare(red, names, verbose):
    grids = replies = bad_grids = bad_replies = 0
    for name in names:
        with tempfile.TemporaryDirectory(dir="/tmp", prefix="rk-state-") as tmp:
            home = Path(tmp).resolve() / "owner"
            left, a = run(red, True, home, name)
            home.rename(home.with_name("rust"))
            right, b = run(BINARY, False, home, name)
            for i, (before, after) in enumerate(zip(left, right, strict=True)):
                grids += 1
                if reason := difference(before, after):
                    print(name, "frame", i, reason)
                    bad_grids += 1
            for i, (before, after) in enumerate(zip(a, b, strict=True)):
                replies += 1
                if before != after:
                    bad_replies += 1
                if verbose or before != after:
                    print(name, "reply", i, "Rust", before, "K1", after)
    print(f"{replies-bad_replies}/{replies} Lua state replies, {grids-bad_grids}/{grids} screens.")
    if bad_grids or bad_replies:
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    parser.add_argument("--show", action="store_true")
    args = parser.parse_args()
    compare(args.red.resolve(), args.cases or CASES, args.show)
