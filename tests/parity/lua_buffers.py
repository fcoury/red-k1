"""Compare Lua scratch commands and read-only previews in actual editor windows."""

import argparse
from itertools import zip_longest
import json
from pathlib import Path
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lua_host import with_plugin, BINARY, frame, difference, settle
from lua_state import check_time

TEXT = "first line\nsecond line\nthird line\n"
DRAFT = "draft: π🌊\n\nsecond row\n"
LONG = "".join(f"entry {line}\n" for line in range(1, 84))
PREVIEWS = {
    "Preview": dict(key="diff", name="[Side].txt", text="one\ntwo\nthree\n", line=1, side="left"),
    "Refresh": dict(key="diff", name="[New].txt", text="changed\nhere\n", line=0, side="right"),
    "Another": dict(key="second", name="Another", text="new page\n"),
    "Default": dict(key="third", text="unnamed\n"),
    "Source": dict(key="diff", name="source", text="fn main() {\n    test();\n}\n", syntax="rust", side="head"),
    "Guess": dict(key="diff", name="test", syntax="src/test.rs", text="fn test() {}\n"),
    "Empty": dict(key="diff", text=""),
    "Last": dict(key="diff", name="Last", text="α\nβ\nend\n", line=9999),
    "Far": dict(key="diff", name="Notes", text=LONG, line=45),
}
DRAFTS = {
    "Draft": ("[Notes].txt", DRAFT, ""),
    "Blank": ("[Blank]", "", ""),
    "Commit": ("[Git Commit].gitcommit", "subject\n\n# details\n", "gitcommit"),
    "Rust": ("source", "fn test() {}\n", "rust"),
    "Patch": ("[Git Diff].diff", "+ result\n- prior\n", None),
}
PLUGIN = """
local red = require("red")
local serial, current = 0, 0
local function record(ctx, result)
    serial = serial + 1
    local state = ctx.editor.state()
    local text = ctx.buffers.text()
    local windows = ctx.editor.windows()
    local buffers = ctx.buffers.list()
    ctx.storage.set("seen"..serial, {result=result, state=state, text=text, windows=windows, buffers=buffers})
end
red.command {name="ProbeState", run=function(ctx) record(ctx, {kind="state"}) end}
red.command {name="ProbeSubmit", run=function(ctx)
    local text = ctx.buffers.text()
    ctx.buffers.close_scratch(current)
    ctx.ui.message("submitted scratch")
    record(ctx, {kind="submitted",text=text.text})
end}
red.command {name="ProbeCancel", run=function(ctx)
    ctx.buffers.close_scratch(current)
    ctx.ui.message("cancelled scratch")
    record(ctx, {kind="cancelled"})
end}
red.command {name="ProbeClose", run=function(ctx)
    ctx.buffers.close_scratch(current)
    record(ctx, {kind="closed"})
end}
"""
for name, options in PREVIEWS.items():
    fields = ",".join(key + "=" + json.dumps(value, ensure_ascii=False) for key, value in options.items())
    PLUGIN += f"""
red.command {{name="Probe{name}", run=function(ctx)
    local value, err = ctx.buffers.readonly_split({{{fields}}})
    record(ctx, value or err)
end}}
"""
for name, (title, content, syntax) in DRAFTS.items():
    args = json.dumps(title) + "," + json.dumps(content, ensure_ascii=False)
    if syntax is not None:
        args += ',{submit="ProbeSubmit",cancel="ProbeCancel",syntax=' + json.dumps(syntax) + "}"
    PLUGIN += f"""
red.command {{name="Probe{name}", run=function(ctx)
    local value, err = ctx.buffers.scratch({args})
    if value then current = value.buffer_index end
    record(ctx, value or err)
end}}
"""

ESC, NEXT, ONE = "\x1b", "\x17w", "\x17o"
SAVE, QUIT, INSPECT = ":w\r", ":q\r", "State"
SUBMIT = [SAVE, ":w!\r", ":write\r", ":write!\r", ":wq\r", ":wq!\r"]
CANCEL = [QUIT, ":q!\r", ":quit\r", ":quit!\r"]
CASES = {
    "open": ["j2l", "Draft", INSPECT, "Close", "x", SAVE, "u", SAVE, INSPECT],
    "blank": ["Blank", "iabc", ESC, SAVE],
    "edit": ["Draft", "A!", ESC, "u", "\x12", INSPECT, SAVE],
    "tabs": ["Draft", ":bn\r", INSPECT, ":bp\r", INSPECT, QUIT],
    "commit": ["Commit", "A!", ESC, SAVE],
    "custom": ["Rust", "j", QUIT],
    "patch": ["Patch", "j", "Close"],
    "split": ["2l", ":vs\r", "j", "Draft", "A!", ESC, QUIT, NEXT],
    "write-as": ["Draft", ":w should-not-exist.txt\r", INSPECT, QUIT],
    "helix-scratch": ["Draft", "ix", ESC, SAVE],
    **{f"send-{i}": ["Draft", "A!", ESC, key] for i, key in enumerate(SUBMIT)},
    **{f"cancel-{i}": ["Draft", "A!", ESC, key] for i, key in enumerate(CANCEL)},
    "source": ["jl", "Preview", NEXT, INSPECT, QUIT, INSPECT],
    "target": ["jl", "Preview", INSPECT, QUIT, INSPECT],
    "reuse": ["Preview", "Refresh", NEXT, INSPECT, QUIT],
    "target-reuse": ["Preview", "Refresh", INSPECT, QUIT],
    "switch": ["Preview", NEXT, "Refresh", INSPECT, QUIT],
    "source-write": ["Preview", "A!", ESC, SAVE, "u", SAVE, NEXT, QUIT],
    "default": ["Default", NEXT, QUIT],
    "large": ["Far", NEXT, "j", "k", QUIT],
    "target-last": ["Last", INSPECT, QUIT],
    "empty": ["Empty", NEXT, INSPECT, QUIT],
    "syntax": ["Source", NEXT, INSPECT, QUIT],
    "syntax-path": ["Guess", NEXT, INSPECT, QUIT],
    "two": ["Preview", "Another", INSPECT, NEXT, QUIT, INSPECT],
    "only": ["Preview", ONE, INSPECT],
    "target-delete": ["Preview", ":bd\r", INSPECT],
    "target-change": ["Preview", ":e other.txt\r", INSPECT],
    "target-type": ["Preview", "i", ESC, INSPECT, QUIT],
    "target-save": ["Preview", SAVE, ":w! should-not-exist.txt\r", INSPECT, QUIT],
    "target-syntax": ["Preview", ":syntax rust\r", INSPECT, QUIT],
    "target-edit": ["Preview", "x", "dd", "p", "u", INSPECT, QUIT],
    "helix-preview": ["Preview", NEXT, "d", INSPECT, QUIT],
    "helix-target": ["Preview", "j", "x", "d", INSPECT, QUIT],
    "helix-preview-insert": ["Preview", NEXT, "i", ESC, INSPECT, QUIT],
    "helix-target-type": ["Preview", "i", "Z", ESC, INSPECT, QUIT],
    "helix-target-open": ["Preview", "o", "a", ESC, INSPECT, QUIT],
    "helix-target-append": ["Preview", "a", "u", ESC, INSPECT, QUIT],
    "helix-target-paste": ["Preview", "\x1b[200~draft\x1b[201~", INSPECT, QUIT],
    "helix-preview-change": ["Preview", NEXT, "l", "c", ESC, INSPECT, QUIT],
    "helix-preview-replace": ["Preview", NEXT, "rZ", INSPECT, QUIT],
    "target-yank": ["yy", "Preview", "p", INSPECT, QUIT],
    "target-delete-word": ["Preview", "dw", "D", "$", "x", INSPECT, QUIT],
    "target-only": ["Preview", ONE, INSPECT, QUIT, INSPECT],
    "target-two": ["Preview", "Another", INSPECT, QUIT, INSPECT, QUIT, INSPECT],
    "target-twice": ["Preview", ":vs\r", INSPECT, QUIT, INSPECT, QUIT, INSPECT],
    "target-plain": ["Preview", ":set nowrap\r", "Far", INSPECT, QUIT],
    "target-paste": ["Preview", "\x1b[200~draft\x1b[201~", INSPECT, QUIT],
}


def run(exe, reference, home, name):
    options = []
    if name.startswith("target") or name.startswith("helix-target"):
        options.append("markdown_link_split_focus=target")
    if name.startswith("helix"):
        options.append("editing_model=helix")
    views, replies, saves = [], [], []
    root = home / "work"
    start = int(time.time())
    with with_plugin(exe, reference, home, PLUGIN, options=options, content=TEXT) as (ed, read):
        (root / "other.txt").write_text("other file\n")
        ed.resize(123, 24)
        settle(ed, 0.18)
        draft = False
        for step in CASES[name]:
            host = step in PREVIEWS or step in DRAFTS or step in (INSPECT, "Close")
            if step in DRAFTS:
                draft = True
            done = draft and step in SUBMIT + CANCEL
            ed.send(":Probe" + step + "\r" if host else step, frame=False)
            if host or done:
                data = read(f"seen{len(replies)+1}")
                if "state" in data:
                    check_time(data["state"], home, start)
                replies.append(data)
                if "code" in data.get("result", {}):
                    raise AssertionError((name, step, data["result"]))
            if step == "Close" or done:
                draft = False
            if name in ("source-write", "open") and step == SAVE:
                ed.saved(root / "sample.txt")
                saves.append((root / "sample.txt").read_bytes())
            settle(ed, 0.22 if host or step.startswith(":") else 0.14)
            views.append(frame(ed))
        assert sorted(p.name for p in root.iterdir()) == ["other.txt", "sample.txt"], (name, list(root.iterdir()))
        assert (root / "other.txt").read_bytes() == b"other file\n"
        if name == "open":
            assert saves == [TEXT.replace("second", "seond").encode(), TEXT.encode()]
        if name == "source-write":
            assert saves == [TEXT.replace("first line", "first line!").encode(), TEXT.encode()]
        if name.startswith("send-"):
            assert replies[-1]["result"] == {"kind": "submitted", "text": DRAFT.replace("π🌊", "π🌊!")}
        if name.startswith("cancel-"):
            assert replies[-1]["result"] == {"kind": "cancelled"}
    return views, replies, saves


def check_return_cursor(old, new):
    # Another stale Vim goal column, as in codersauce/red#535. The shared
    # status and the saved x/undo sequence both identify column three.
    assert old[0] == new[0] and old[1:3] == ((5, 2), None) and new[1:3] == ((7, 2), None)
    assert old[0][1][4:7] == "sec" and "2:3" in old[0][-2]
    cursor = (b"", b"16;16;20", b"229;72;77")
    changes = {}
    for a, b in zip(old[3], new[3], strict=True):
        assert a[:3] == b[:3]
        if a != b:
            changes[a[:2]] = a[3:], b[3:]
    assert set(changes) == {(2, 4), (2, 6)}, changes
    assert changes[2, 4][0] == changes[2, 6][1] == cursor
    assert changes[2, 4][1] == changes[2, 6][0]


def compare(red, names, verbose):
    grids = records = saves = failed = wrong = corrected = 0
    for name in names:
        with tempfile.TemporaryDirectory(dir="/tmp", prefix="rk-plugin-buffer-") as tmp:
            home = Path(tmp).resolve() / "owner"
            left, a, before = run(red, True, home, name)
            home.rename(home.with_name("rust"))
            right, b, after = run(BINARY, False, home, name)
            for i, (prior, now) in enumerate(zip(left, right, strict=True)):
                if name == "open" and CASES[name][i] == "Close":
                    check_return_cursor(prior, now)
                    corrected += 1
                    continue
                grids += 1
                if reason := difference(prior, now):
                    failed += 1
                    print(name, "frame", i, repr(CASES[name][i]), reason)
            for i, (prior, now) in enumerate(zip_longest(a, b)):
                records += 1
                if prior != now:
                    wrong += 1
                if verbose or prior != now:
                    print(name, "reply", i, "Rust", prior, "K1", now)
            saves += len(before)
            assert before == after
    print(f"{records-wrong}/{records} Lua buffer replies, {grids-failed}/{grids} frames, {corrected} verified cursor corrections, {saves} file writes.")
    if failed or wrong:
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    parser.add_argument("--show", action="store_true")
    args = parser.parse_args()
    compare(args.red.resolve(), args.cases or CASES, args.show)
