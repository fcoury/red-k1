"""Compare the native tree panel SDK using opaque IDs from a local Lua plugin."""

import argparse
import json
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from git_dashboard import settle
from terminal_views import difference, grid, styled_cells
from welcome import BINARY, first_launch

PLUGIN = """
local red = require("red")
local panel = "objects"
local mode = MODE
local events = red.array()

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
    if mode == "status" then red.ui.set_panel_status(panel, "Ready to browse") end
    if mode == "preselect" then red.ui.select_panel_row(panel, "leaf:3") end
end}

red.on("panel:event:"..panel, function(_, event)
    events[#events+1] = event
    red.storage.set("events", events)
    if event.action == "activate" then publish(true, false) end
    if event.action == "collapse" then publish(false, true) end
    if event.action == "expand" then publish(false, false) end
    if event.action == "close" then red.ui.close_panel(panel) end
end)
"""

CASES = {
    "simple": ["j", "j", "k", "\r", "q"],
    "title": ["G", "g", "j", "\x1b"],
    "loading": ["G", "k", "h", "l", "q"],
    "preselect": ["k", "\r", "h", "l", "q"],
    "styled": ["j", "j", "j", "\r", "q"],
    "status": ["G", "g", "q"],
    "click": ["\x1b[<0;9;2M\x1b[<0;9;2m" * 2, "q"],
}


def run(binary, reference, case):
    def setup(root, _):
        folder = root / ("config/red" if reference else "config/red-k1")
        folder.mkdir(parents=True)
        script = folder / "objects.lua"
        script.write_text(PLUGIN.replace("MODE", json.dumps(case)))
        (folder / "config.toml").write_text(f"[plugins]\nobjects={json.dumps(str(script))}\n")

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
        if reference:
            events = json.loads((cfg / "preferences.json").read_bytes())["plugin_storage"]["objects:events"]
        else:
            events = json.loads((cfg.parents[1] / "state/red-k1/plugin-objects.events.json").read_bytes())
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
