"""Compare Lua window-bar selection, clipping and click events through real terminals."""

import argparse
import json
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from editor_views import ESC, SOURCE
from helix_views import click
from terminal_views import difference, grid, styled_cells
from welcome import BINARY, first_launch

PLUGIN = """
local red = require("red")

local function add(id, weight, title, overflow, marker)
    local opts = {
        priority = weight,
        style = { semantic = { foreground = { "editor.foreground" }, background = { "statusBar.background" } } },
        overflow = overflow,
        truncate_marker = marker,
    }
    red.ui.create_window_bar(id, opts)
    for _, win in ipairs(red.snapshot.windows().windows) do
        red.ui.update_window_bar(id, win.window_id, red.array {
            { id = "first", text = title .. " ", action = "begin", style = { semantic = "editorError.foreground" } },
            { id = "leaf", text = "雪🌊.rs", action = "visit",
              style = { semantic = { foreground = { "unknown", "editor.foreground" }, bold = true } } },
            { text = " >> " },
            { id = "tail", text = "class::method", action = "end" },
        })
    end
end

red.on("editor:ready", function() add("demo", 8, "folder") end)
red.command { name = "BarDefault", run = function() add("demo", 8, "folder") end }
red.command { name = "BarRight", run = function() add("demo", 8, "folder", "truncate_right") end }
red.command { name = "BarDots", run = function() add("demo", 8, "folder", "truncate_left", "..") end }
red.command { name = "BarTie", run = function() add("second", 8, "other") end }
red.command { name = "BarLow", run = function() add("second", 7, "other") end }
red.command { name = "BarHigh", run = function() add("second", 9, "other") end }
red.command { name = "BarClose", run = function() red.ui.close_window_bar("demo") end }
red.command {
    name = "BarHide",
    run = function()
        for _, win in ipairs(red.snapshot.windows().windows) do
            if win.active then red.ui.close_window_bar("demo", win.window_id) end
        end
    end,
}
red.command {
    name = "BarOrphan",
    run = function()
        red.ui.update_window_bar("unknown", 0, red.array { { text = "unregistered bar" } })
    end,
}

local function clicked(_, e)
    red.ui.message("click " .. e.window_id .. " " .. e.segment_id .. " " .. e.action)
end
red.on("window_bar:action:demo", clicked)
red.on("window_bar:action:second", clicked)
"""
HITS = [click(x, 1) for x in (1, 7, 8, 9, 11, 14, 15, 19, 31, 32)]
CASES = {
    "basic": HITS,
    "light": HITS,
    "clip": [(21, 13), click(1, 1), click(2, 1), click(9, 1), click(21, 1), (10, 11),
             click(1, 1), click(2, 1), click(10, 1)],
    "right": [":BarRight\r", (21, 15), click(1, 1), click(20, 1), click(21, 1), (10, 9), click(9, 1), click(10, 1)],
    "wide-left": [":BarDots\r", (25, 12), click(2, 1), click(3, 1), click(4, 1), (23, 14), click(6, 1)],
    "wide-right": [":BarRight\r", (11, 12), click(9, 1), click(10, 1), click(11, 1)],
    "split": [":vsplit\r", ":BarDefault\r", click(5, 1), click(59, 1), ":BarHide\r", click(1, 1), ":BarClose\r"],
    "tie": [":BarLow\r", ":BarTie\r", ":BarDefault\r", ":BarHigh\r", ":BarDefault\r", ":BarLow\r",
            ":BarHide\r", ":BarDefault\r", ":BarClose\r"],
    "mode": ["j", "v", "l", click(8, 1), "A", click(4, 1), ESC, ":BarClose\r"],
    "orphan": [":BarClose\r", ":BarOrphan\r", ":BarDefault\r", click(11, 1)],
}


def run(exe, reference, case):
    def install(root, env):
        plugin = root / "bar.lua"
        plugin.write_text(PLUGIN)
        cfg = root / ("config/red" if reference else "config/red-k1")
        cfg.mkdir(parents=True, exist_ok=True)
        (cfg / "config.toml").write_text(f"[plugins]\nbar = {json.dumps(str(plugin))}\n")

    options = ["key_hints.enabled=false"]
    if case == "light":
        options.append("theme=red-light.json")
    with first_launch(
        exe, reference, options=options, name="sample.rs", content=SOURCE, prepare=install, expect_welcome=False,
    ) as (ed, _):
        ed.sees("folder 雪🌊.rs")
        frames = []
        for step in ["", *CASES[case]]:
            if isinstance(step, tuple):
                ed.resize(*step)
            elif step:
                ed.send(step, frame=False)
            deadline = time.monotonic() + 0.22
            while time.monotonic() < deadline:
                ed.pump()
            assert ed.proc.poll() is None
            assert "unregistered bar" not in ed.screen
            frames.append((*grid(ed), styled_cells(ed)))
        if case in ("basic", "light"):
            assert [frame[0][-1] for frame in frames] == (
                [""] + ["click 0 first begin"] * 2 + ["click 0 leaf visit"] * 4 + [""] + ["click 0 tail end"] * 2 + [""]
            )
        if case == "split":
            assert frames[3][0][-1] == "click 0 first begin"
            assert frames[4][0][-1] == "click 1 leaf visit"
            assert frames[5][0][0].count("folder") == 1
        return frames


def compare(red, cases):
    total = failed = 0
    for name in cases:
        before = run(red, True, name)
        after = run(BINARY, False, name)
        for i, (a, b) in enumerate(zip(before, after, strict=True)):
            total += 1
            if diff := difference(a, b):
                failed += 1
                print(f"{name} {i} {diff}")
    print(f"{total - failed}/{total} styled window-bar screens matched.")
    return not failed


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    args = parser.parse_args()
    if not compare(args.red.resolve(), args.cases or CASES):
        raise SystemExit(1)
