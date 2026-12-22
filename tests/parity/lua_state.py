"""Compare the live Lua editor state, layout, restore events and persisted edits."""

import argparse
from itertools import zip_longest
import os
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
local restores, events = 0, 0
red.command {name="Capture", run=function(ctx)
    local state, err = ctx.editor.state()
    saved = state
    ctx.storage.set("capture", {snapshot=state, error=err})
    ctx.ui.message("capture complete")
end}
red.on("editor:state_restored", function(ctx, event)
    events = events + 1
    ctx.storage.set("restored"..events, event)
end)
red.command {name="Reapply", run=function(ctx)
    local function add(index, name, dirty)
        table.insert(saved.buffers, {
            index=index, path=saved.cwd.."/"..name, dirty=dirty,
            cursor={x=1,y=1}, viewport_top=0
        })
    end
    -- The test may supply legacy metadata, missing paths or aliases.
    --adjust--
    local report, err = ctx.editor.restore(saved)
    local after = ctx.editor.state()
    restores = restores + 1
    ctx.storage.set("result"..restores, {report=report, error=err, after=after})
    ctx.ui.message("restore complete")
end}
"""
RESTORE, SAVE = ":Reapply\r", ":w\r"
CAPTURE, ESC, SWITCH = ":Capture\r", "\x1b", "\x17w"
ADJUST = {
    "version": "saved.version=99",
    "legacy": "saved.version=1 saved.panels=nil",
    "camel": """
        saved.savedAt, saved.saved_at = saved.saved_at, nil
        saved.currentBufferIndex, saved.current_buffer_index = saved.current_buffer_index, nil
        saved.windowLayout, saved.window_layout = saved.window_layout, nil
        local t = saved.windowLayout
        t.activeWindowId, t.active_window_id = t.active_window_id, nil
        t.root.bufferIndex, t.root.buffer_index = t.root.buffer_index, nil
        local b = saved.buffers[1]
        b.viewportTop, b.viewport_top = b.viewport_top, nil
    """,
    "partial": 'add(1,"absent.txt",false) add(2,"other.txt",true) add(3,"third.txt",false)',
    "lost": 'saved.buffers[1].path=saved.cwd.."/absent.txt"',
    "dirty-missing": 'saved.buffers[1].path=saved.cwd.."/other.txt" saved.buffers[1].dirty=true',
    "duplicate": 'add(1,"sample.txt",true)',
    "links": 'add(1,"alias.txt",false) add(2,"other.txt",false) add(3,"hard.txt",false)',
    "relative": 'saved.buffers[1].path="other.txt"',
    "replace": 'saved.buffers[1].path=saved.cwd.."/other.txt" add(1,"third.txt",false)',
    "preserve": 'saved.buffers[1].path=saved.cwd.."/other.txt"',
    "unmapped": 'saved.window_layout.root.buffer_index=42',
    "bad-focus": 'saved.window_layout.active_window_id=32',
    "pane-only": 'saved.buffers=red.array()',
    "no-file": 'saved.buffers=red.array()',
    "inside-draft": 'saved.buffers=red.array()',
}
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
    "return": ["j2l", CAPTURE, "3j", RESTORE],
    "repeat": ["2l", CAPTURE, "j", RESTORE, "3j", RESTORE],
    "legacy": ["4G", CAPTURE, "gg", RESTORE],
    "camel": ["11G", CAPTURE, "G", RESTORE],
    "version": [CAPTURE, "j", RESTORE],
    "partial": [CAPTURE, RESTORE, ":bn\r"],
    "lost": [CAPTURE, "j", RESTORE],
    "dirty-missing": [CAPTURE, "j", RESTORE],
    "duplicate": [CAPTURE, RESTORE],
    "links": [CAPTURE, RESTORE, ":bn\r"],
    "relative": [CAPTURE, RESTORE],
    "replace": ["j", CAPTURE, RESTORE, ":bn\r"],
    "preserve": [CAPTURE, "A!", ESC, RESTORE, ":b sample.txt\r", SAVE, "u", SAVE],
    "dirty-after": [CAPTURE, "A!", ESC, RESTORE, SAVE, "u", SAVE],
    "dirty-before": ["A!", ESC, CAPTURE, "j", RESTORE, SAVE, "u", SAVE],
    "undo-after": ["A!", ESC, CAPTURE, "u", RESTORE, "\x12", SAVE, "u", SAVE],
    "new-view": ["2l", CAPTURE, ":vs other.txt\r", "j", RESTORE, ":bn\r"],
    "restore-split": ["2l", ":vs other.txt\r", "j", CAPTURE, "\x17o", RESTORE, SWITCH],
    "restore-same": ["j", ":vs\r", "3G", CAPTURE, "\x17o", RESTORE, SWITCH],
    "restore-nested": [":vs other.txt\r", ":sp third.txt\r", CAPTURE, "\x17o", RESTORE, SWITCH],
    "restore-gap": [":enew\r", "ifirst", ESC, ":e other.txt\r", CAPTURE, ":bp\r", RESTORE, ":bp\r"],
    "closed-file": [":e other.txt\r", "j", CAPTURE, ":bd\r", RESTORE],
    "closed-dirty": [":e other.txt\r", "A!", ESC, CAPTURE, ":bd!\r", RESTORE],
    "unmapped": ["j2l", CAPTURE, "j", RESTORE],
    "bad-focus": [":vs other.txt\r", SWITCH, CAPTURE, "\x17o", RESTORE],
    "no-file": [CAPTURE, "j", RESTORE],
    "inside-draft": [":enew\r", "idraft", ESC, CAPTURE, ":bp\r", RESTORE, "u"],
    "pane-only": ["\x05", "\x17l", CAPTURE, "j", RESTORE],
    "restore-page": ["41Gzz", "3\x04", CAPTURE, "gg", RESTORE, "\x04"],
    "helix-restore": ["jl", CAPTURE, "j", RESTORE],
}


def prepare(root, cfg):
    for name, content in FILES.items():
        (root / name).write_text(content)
    (root / "alias.txt").symlink_to("other.txt")
    os.link(root / "other.txt", root / "hard.txt")


def check_time(state, home, started):
    assert state["cwd"] == str(home / "work"), state
    assert started <= state.pop("saved_at") <= int(time.time()), state
    for item in state["buffers"]:
        assert set(item) == {"index", "path", "dirty", "cursor", "viewport_top"}, item


def run(exe, reference, home, name):
    options = ["editing_model=helix"] if name.startswith("helix") else []
    started = int(time.time())
    views, replies, saves = [], [], []
    restores = events = 0
    plugin = PLUGIN.replace("--adjust--", ADJUST.get(name, ""))
    with with_plugin(exe, reference, home, plugin, content=TEXT, options=options, setup=prepare) as (ed, read):
        ed.resize(112, 24)
        settle(ed, 0.16)
        for i, step in enumerate(CASES[name]):
            ed.send(step, frame=False)
            if step == CAPTURE:
                ed.sees("capture complete")
                data = read("capture")
                if "snapshot" in data:
                    check_time(data["snapshot"], home, started)
                replies.append(data)
            elif step == RESTORE:
                ed.sees("restore complete")
                restores += 1
                result = read(f"result{restores}")
                if "after" in result:
                    check_time(result["after"], home, started)
                replies.append(result)
                if result.get("report", {}).get("restored"):
                    events += 1
                    replies.append(read(f"restored{events}"))
            elif step == SAVE:
                path = home / "work/sample.txt"
                ed.saved(path)
                saves.append(path.read_bytes())
            settle(ed, 0.2 if step.startswith(":") or step == "\x05" else 0.12)
            if step == CAPTURE or RESTORE in CASES[name][:i+1]:
                views.append(frame(ed))
        for path, content in FILES.items():
            assert (home / "work" / path).read_bytes() == content.encode()
    if SAVE in CASES[name]:
        assert saves == [TEXT.replace(" abc", " abc!").encode(), TEXT.encode()], saves
    return views, replies, saves


def compare(red, names, verbose):
    grids = replies = saves = bad_grids = bad_replies = 0
    for name in names:
        with tempfile.TemporaryDirectory(dir="/tmp", prefix="rk-state-") as tmp:
            home = Path(tmp).resolve() / "owner"
            left, a, files = run(red, True, home, name)
            home.rename(home.with_name("rust"))
            right, b, written = run(BINARY, False, home, name)
            assert files == written, name
            saves += len(files)
            for i, (before, after) in enumerate(zip(left, right, strict=True)):
                grids += 1
                if reason := difference(before, after):
                    print(name, "frame", i, reason)
                    bad_grids += 1
            for i, (before, after) in enumerate(zip_longest(a, b)):
                replies += 1
                if before != after:
                    bad_replies += 1
                if verbose or before != after:
                    print(name, "reply", i, "Rust", before, "K1", after)
    print(f"{replies-bad_replies}/{replies} Lua state replies, {grids-bad_grids}/{grids} screens, {saves} saves.")
    if bad_grids or bad_replies:
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    parser.add_argument("--show", action="store_true")
    args = parser.parse_args()
    compare(args.red.resolve(), args.cases or CASES, args.show)
