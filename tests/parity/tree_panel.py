"""Compare the native tree panel SDK using opaque IDs from a local Lua plugin."""

import argparse
import json
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from git_dashboard import settle
from terminal_views import difference, grid, styled_cells
from terminal_test import Editor
from welcome import BINARY, OFFLINE, first_launch

PLUGIN = """
local red = require("red")
local panel = "objects"
local mode = MODE
local events = red.array()
if mode == "search-undo" then
    red.on("editor:ready", function() red.ui.message("Objects ready") end)
end

local function item(id, kind, label)
    return {
        id = id, kind = kind,
        segments = {{ text = label, semantic = { foreground = {"editor.foreground"}, bold = id == "project:1" } }},
        right_segments = {{ text = kind == "file" and "F" or "+" }},
    }
end
local function publish(reverse, collapsed)
    local first = item("leaf:4", "file", "雪 and waves 🌊")
    local second = item("folder:2", "directory", "Second branch")
    local rows = reverse and {second, first} or {first, second}
    local children = {{parent = "project:1", rows = rows}}
    if mode ~= "loading" then
        table.insert(children, {parent = "folder:2", rows = {item("leaf:3", "file", "another child with a long name")}})
    end
    red.ui.update_tree_panel(panel, {
        root = item("project:1", "directory", "Objects"),
        expanded = collapsed and {"project:1"} or {"project:1", "folder:2"},
        children = children,
    })
end

red.command {name = "OpenObjects", run = function()
    local config = {side = "left", width = 30}
    if mode == "title" then config.title = "User panel" end
    if mode == "styled" then
        config.surface = {background={"sideBar.background"}, foreground={"sideBar.foreground"}}
        config.border = {foreground={"sideBar.border"}}
    end
    red.ui.create_panel(panel, config)
    publish(false, false)
    red.ui.focus_panel(panel)
    if mode == "search-undo" then red.ui.message("Focused") end
    if mode == "status" or mode == "search-footers" then red.ui.set_panel_status(panel, "Ready to browse") end
    if mode == "preselect" then red.ui.select_panel_row(panel, "leaf:3") end
end}

red.on("panel:event:"..panel, function(_, event)
    events[#events+1] = event
    red.storage.set("events", events)
    if event.action == "/" then
        red.ui.open_panel_search(panel, mode == "seed" and "🌊αβ" or "", "/")
        red.ui.update_panel_search(panel, "Find")
    end
    if event.action == "search_query" then red.ui.update_panel_search(panel, "Typing") end
    if event.action == "search_keep" then red.ui.keep_panel_search(panel) end
    if event.action == "search_cancel" or event.action == "search_submit" or event.action == "search_reveal" then
        red.ui.close_panel_search(panel)
    end
    if event.action == "activate" then publish(true, false) end
    if event.action == "collapse" then publish(false, true) end
    if event.action == "expand" then publish(false, false) end
    if event.action == "close" then red.ui.close_panel(panel) end
end)
"""

CASES = {
    "search": ["/", "a", "b", "\x1b[B", "\x1b[A", "\x0e", "\x10", "\r", "q"],
    "search-footers": ["j", "/", "雪", "\x1b[13;2u", "j", "q"],
    "seed": ["/", "\x1b[D", "\x7f", "界", "\x05", "\x1b[13;5u", "q"],
    "search-paste": ["/", "\x1b[200~q/x🌊\x1b[201~", "\x01", "\x05", "\x15", "\x1b", "q"],
    "search-burst": ["/qjkd", "\x03", "q"],
    "search-multiline": ["/", "\x1b[200~ab\ncd\x1b[201~", "\x01", "\x05", "\x1b", "q"],
    "search-tab": ["/", "x", "\t", "\x1b[Z", "\x1b", "q"],
    "search-alt": ["/", "x", "\x1bq"],
    "search-edit": ["/", "ab cd", "\x17", "a", "\x1b[H", "\x1b[3~", "\x1b[F", "\x1b", "q"],
    "search-undo": ["/", "x", "y", "\x1a", "\x12", "\x03", "q"],
    "simple": ["j", "j", "k", "\r", "q"],
    "title": ["G", "g", "j", "\x1b"],
    "loading": ["G", "k", "h", "l", "q"],
    "preselect": ["k", "\r", "h", "l", "q"],
    "styled": ["j", "j", "j", "\r", "q"],
    "status": ["G", "g", "q"],
    "click": ["\x1b[<0;9;2M\x1b[<0;9;2m" * 2, "q"],
}


def saved_events(cfg, reference):
    if reference:
        return json.loads((cfg / "preferences.json").read_bytes())["plugin_storage"]["objects:events"]
    return json.loads((cfg.parents[1] / "state/red-k1/plugin-objects.events.json").read_bytes())


def undo_events(binary, reference, setup):
    # The attached client reserves Ctrl-Z for detaching. Send it to
    # the standalone editor to check the actual prompt undo sequence.
    with tempfile.TemporaryDirectory(prefix="rk-undo-", dir="/tmp") as tmp:
        home = Path(tmp).resolve()
        cfg = setup(home, None)
        source = home / "demo.txt"
        source.write_text("untouched\n")
        args = [arg for flag in OFFLINE for arg in ("-c", flag)]
        env = {"XDG_DATA_HOME": str(home / "data"), "XDG_CACHE_HOME": str(home / "cache")}
        ed = Editor(home, [*args, "demo.txt"], env, fresh=True, binary=binary)
        try:
            ed.wait(lambda: "Objects" in ed.lines.get(ed.rows, ""), timeout=8)
            ed.send(":OpenObjects\r", frame=False)
            ed.wait(lambda: ed.lines.get(1, "").startswith("Objects") and "Focused" in ed.lines.get(ed.rows, ""))
            for step in CASES["search-undo"]:
                ed.send(step, frame=False)
                settle(ed, 0.25)
            events = saved_events(cfg, reference)
            assert [event.get("text") for event in events] == [None, "x", "xy", "x", "xy", "xy", None]
            ed.quit()
            assert source.read_bytes() == b"untouched\n"
            return events
        finally:
            ed.close()


def run(binary, reference, case):
    def setup(root, _):
        folder = root / ("config/red" if reference else "config/red-k1")
        folder.mkdir(parents=True)
        script = folder / "objects.lua"
        script.write_text(PLUGIN.replace("MODE", json.dumps(case)))
        (folder / "config.toml").write_text(f"[plugins]\nobjects={json.dumps(str(script))}\n")
        return folder

    if case == "search-undo":
        return [], undo_events(binary, reference, setup)
    frames = []
    with first_launch(binary, reference, prepare=setup, expect_welcome=False) as (ed, cfg):
        ed.sees("untouched")
        settle(ed, 0.2)
        for step in [":OpenObjects\r", *CASES[case]]:
            ed.send(step, frame=False)
            if step.startswith(":"):
                ed.sees("Second branch")
            settle(ed, 0.25)
            frames.append((*grid(ed), styled_cells(ed)))
        events = saved_events(cfg, reference)
    return frames, events


def compare(red, cases):
    total = events = failed = 0
    for case in cases:
        old, expected = run(red, True, case)
        new, actual = run(BINARY, False, case)
        if expected != actual:
            print("Events", case, expected, actual)
            failed += 1
        events += len(expected)
        for i, (a, b) in enumerate(zip(old, new, strict=True)):
            total += 1
            if diff := difference(a, b):
                print(case, i, diff)
                failed += 1
    print(f"Checked {total} styled tree frames and {events} events, {failed} differences.")
    return failed == 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    args = parser.parse_args()
    if not compare(args.red.resolve(), args.cases or CASES):
        raise SystemExit(1)
