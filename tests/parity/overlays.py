"""Compare styled Lua overlays through the real SDK and terminal clients."""

import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from helix_language import settle
from terminal_views import difference, grid, styled_cells
from welcome import BINARY, first_launch

PLUGIN = """
local red = require("red")
local function create(align, width, overflow, marker, pad)
    red.ui.create_overlay("card", {
        align = align, x_padding = 2, y_padding = pad, relative = "editor",
        max_width = width, overflow = overflow, truncate_marker = marker,
    })
end

local function lines()
    red.ui.update_overlay("card", red.array {
        { "doc/雪🌊.rs", { fg = { Rgb = { r = 72, g = 190, b = 112 } },
            bg = { Rgb = { r = 28, g = 41, b = 63 } }, bold = true, italic = false } },
        { "Área one", { fg = red.json.null, bg = red.json.null, bold = false, italic = true } },
        { "last", { fg = red.json.null, bg = red.json.null, bold = false, italic = false, underline = true } },
    })
end

red.on("editor:ready", function()
    create("bottom", 0, "truncate_left", "…", 0)
    lines()
end)
red.command { name = "OverTop", run = function() create("top", 0, "truncate_left", "..", 1) lines() end }
red.command { name = "OverLeft", run = function() create("bottom", 7, "truncate_left", "…", 0) lines() end }
red.command { name = "OverRight", run = function() create("top", 8, "truncate_right", "..", 0) lines() end }
red.command { name = "OverAvoid", run = function() create("avoid_cursor", 0, "truncate_left", "…", 1) lines() end }
red.command { name = "OverBusy", run = function() red.ui.update_overlay_busy("card", true) end }
red.command { name = "OverStop", run = function() red.ui.update_overlay_busy("card", false) end }
red.command { name = "OverEmpty", run = function() create("bottom", 0, "truncate_left", "…", 0) end }
red.command { name = "OverClose", run = function() red.ui.remove_overlay("card") end }
red.command { name = "OverUpdate", run = lines }
"""
TEXT = "".join(f"line {i:02}\n" for i in range(1, 43))
SIZES = [(16, 10), (11, 8), (10, 8), (9, 5), (26, 16), (96, 26)]
CASES = {
    "basic": ["j", ":OverTop\r", "k", ":OverClose\r", "2j"],
    "light": [":OverTop\r", (19, 10), (96, 26), ":OverLeft\r", ":OverClose\r"],
    "clip": [*SIZES, ":OverLeft\r", (8, 6), (96, 26), ":OverClose\r"],
    "right": [":OverRight\r", *SIZES, ":OverClose\r"],
    "avoid": [(48, 15), ":OverAvoid\r", "7j", "10j", "gg", "G", "gg", ":OverClose\r"],
    "busy": [":OverBusy\r", "next", ":OverStop\r", ":OverLeft\r", ":OverBusy\r", "next", ":OverStop\r"],
    "replace": [":OverEmpty\r", "j", ":OverUpdate\r", ":OverClose\r", ":OverUpdate\r", "k", ":OverTop\r"],
    "tiny": [":OverTop\r", (10, 5), (8, 4), (9, 3), (22, 8), ":OverClose\r"],
}


def run(exe, reference, name):
    def install(root, _):
        script = root / "overlays.lua"
        script.write_text(PLUGIN)
        cfg = root / ("config/red" if reference else "config/red-k1")
        cfg.mkdir(parents=True, exist_ok=True)
        (cfg / "config.toml").write_text(f"[plugins]\noverlays={json.dumps(str(script))}\n")

    options = ["key_hints.enabled=false"]
    if name == "light":
        options.append("theme=red-light.json")
    with first_launch(
        exe, reference, name="rows.txt", content=TEXT, prepare=install, options=options, expect_welcome=False
    ) as (ed, _):
        ed.sees("doc/雪🌊.rs")
        frames = []
        for step in ["", *CASES[name]]:
            if isinstance(step, tuple):
                ed.resize(*step)
            elif step and step != "next":
                ed.send(step, frame=False)
            if step == "next":
                ed.sees("⠼ ")
            elif step == ":OverBusy\r":
                ed.sees("⠹ ")
            else:
                settle(ed)
            frames.append((*grid(ed), styled_cells(ed)))
        return frames


def compare(red, cases):
    total = failures = 0
    for name in cases:
        old = run(red, True, name)
        new = run(BINARY, False, name)
        for step, a, b in zip(["", *CASES[name]], old, new, strict=True):
            total += 1
            if diff := difference(a, b):
                print(f"{name} {step!r} {diff}")
                failures += 1
    print(f"{total - failures}/{total} styled overlay screens matched.")
    return not failures


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    args = parser.parse_args()
    if not compare(args.red.resolve(), args.cases or CASES):
        raise SystemExit(1)
