"""Exercise live panel state across Lua snapshots, visibility and delayed row updates."""

import argparse
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lua_host import with_plugin, BINARY, frame, difference, settle

PLUGIN = """
local red = require("red")
local saved, pending
local function command(name, handler)
    red.command {name="Panel"..name, run=handler}
end
local function rows(id, count)
    local items = red.array()
    for i=1,count do
        table.insert(items, {id="choice-"..i, kind="file", segments={{text="item "..i}}})
    end
    red.ui.update_panel(id, items)
end
local function show(id, side, width)
    red.ui.create_panel(id, {side=side, width=width, title=id})
    rows(id, 36)
end
command("Right", function() show("side", "right", 27) end)
command("Left", function() show("files", "left", 24) end)
command("Near", function() show("near", "right", 18) end)
command("Bottom", function() show("list", "bottom", 7) end)
command("Notes", function()
    red.ui.create_text_panel("notes", {side="left", width=32, title="Notes"})
end)
command("Plain", function()
    red.ui.create_text_panel("notes", {side="left", width=32})
end)
command("Write", function()
    red.ui.update_text_panel("notes", {{id="body",kind="text",text="first\\nπ and 🌊\\nthird"}})
end)
command("Markdown", function()
    red.ui.update_text_panel("notes", {{
        id="facts", kind="text", format="markdown",
        text="## Status\\n\\nA **bold** *word* and `code`.\\n\\n- item 🌊\\n- second"
    }})
end)
command("Scroll", function()
    local words = {}
    for i=1,48 do words[i] = "Line "..i end
    red.ui.update_text_panel("notes", {{id="body",kind="text",text=table.concat(words,"\\n")}})
end)
command("Focus", function() red.ui.focus_panel("notes") end)
command("Move", function() red.ui.focus_panel("side") end)
command("Select", function() red.ui.select_panel_row("side", "choice-3") end)
command("End", function() red.ui.select_panel_row("side", "choice-35") end)
command("Hide", function() red.ui.set_panel_visible("side", false) end)
command("Reopen", function() red.ui.set_panel_visible("side", true) end)
command("Close", function() red.ui.close_panel("side") end)
command("Sparse", function() rows("side", 2) end)
command("Fill", function() rows("side", 36) end)
command("Save", function(ctx)
    saved = ctx.editor.state()
    ctx.storage.set("original", saved.panels)
    ctx.ui.message("panels saved")
end)
red.on("editor:panes_restore", function(ctx, event)
    pending = event
end)
command("Load", function(ctx)
    local result, err = ctx.editor.restore(saved)
    ctx.storage.set("report", {result=result,error=err})
    ctx.ui.message("layout loaded")
end)
command("Check", function(ctx)
    local current = ctx.editor.state()
    ctx.storage.set("final", {panels=current.panels,pending=pending})
    ctx.ui.message("panels checked")
end)
"""
CASES = {
    "single": "Right Save",
    "select": "Right Select Save",
    "end": "Right End Save",
    "hidden": "Right Select Hide Save",
    "reopened": "Right Select Hide Reopen Save",
    "two": "Right Left Save",
    "three": "Left Bottom Right Select Save",
    "text": "Notes Save",
    "text-content": "Notes Write Save",
    "text-plain": "Plain Write Save",
    "markdown": "Notes Markdown Save",
    "markdown-light": "Notes Markdown Focus Down Out Save Load",
    "text-scroll": "Notes Scroll Save",
    "text-focus": "Notes Write Focus Down Out Save",
    "text-restore": "Notes Write Save Load",
    "text-emoji": "Notes Write Focus Down Forward Out Save Load",
    "text-return": "Notes Scroll Focus Down Out Save Focus Down Down Out Load Focus Out",
    "text-retain": "Notes Scroll Focus Down Down Out Save Load",
    "example": "Hello Quit",
    "bottom": "Bottom Save",
    "restore": "Right Select Save End Load",
    "show": "Right Select Save Hide Load",
    "hide": "Right Select Hide Save Reopen Load",
    "recreate": "Right Select Save Close Load Right",
    "missing": "Right Select Save Close Load",
    "delayed": "Right Select Save Sparse Load Fill",
    "never-arrives": "Right Select Save Sparse Load",
    "many": "Right Left Select Save End Hide Load",
    "resize": "Right Select Save Move Grow Back Load",
    "order": "Right Left Save Hide Reopen Load",
    "same-side": "Right Near Select Save Hide Reopen Load",
    "recreate-stacked": "Right Near Save Close Load Right",
    "hidden-stack": "Near Right Hide Save Reopen Load",
    "replace": "Right Select Save Hide Reopen End Load",
    "scrolled": "Right End Save Select Load",
    "tree": "Tree Out Save Toggle Load",
    "tree-live": "Tree Out Save Load",
}
KEYS = {"Tree": "\x05", "Out": "\x17l", "Toggle": "\x05", "Down": "j",
        "Grow": "\x17>", "Back": "\x17h", "Forward": "llllll", "Hello": ":HelloPanel\r", "Quit": "q"}


def run(exe, reference, home, name):
    views, records = [], {}
    plugin = PLUGIN
    if name == "example":
        plugin += (Path(__file__).resolve().parents[1] / "panel.lua").read_text()
    options = ["theme=red-light.json"] if name.endswith("-light") else []
    with with_plugin(exe, reference, home, plugin, options=options, content="untouched\nsecond\n") as (ed, read):
        ed.resize(132, 25)
        settle(ed, 0.2)
        for step in [*CASES[name].split(), "Check"]:
            ed.send(KEYS.get(step, ":Panel" + step + "\r"), frame=False)
            if step == "Save":
                ed.sees("panels saved")
                records["original"] = read("original")
            if step == "Load":
                ed.sees("layout loaded")
                records["report"] = read("report")
            if step == "Check":
                ed.sees("panels checked")
                records["final"] = read("final")
            settle(ed, 0.32 if step in ("Tree", "Load") else 0.16)
            views.append((step, frame(ed)))
    return views, records


def compare(red, names, show):
    checks = screens = wrong = mismatches = 0
    for name in names:
        with tempfile.TemporaryDirectory(dir="/tmp", prefix="rk-panels-") as tmp:
            home = Path(tmp).resolve() / "owner"
            left, a = run(red, True, home, name)
            home.rename(home.with_name("rust"))
            right, b = run(BINARY, False, home, name)
            for (step, before), (_, after) in zip(left, right, strict=True):
                screens += 1
                if reason := difference(before, after):
                    print(name, "frame", step, reason)
                    mismatches += 1
            for key in a:
                checks += 1
                if a[key] != b[key]:
                    wrong += 1
                if show or a[key] != b[key]:
                    print(name, "reply", key, "Rust", a[key], "K1", b[key])
    print(f"{checks-wrong}/{checks} panel records, {screens-mismatches}/{screens} styled screens.")
    if wrong or mismatches:
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    parser.add_argument("--show", action="store_true")
    args = parser.parse_args()
    compare(args.red.resolve(), args.cases or CASES, args.show)
