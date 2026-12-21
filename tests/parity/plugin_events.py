"""Match the movement, position and snapshot seen by each Lua callback."""

import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from helix_language import settle
from helix_views import ESC, click
from symbols import SERVER, SOURCE
from terminal_views import difference, grid, styled_cells
from welcome import BINARY, first_launch

# Compare the SDK's three synchronous reads while the handler is still
# running. A single write to the PTY can queue multiple different positions.
PLUGIN = """
local red = require("red")
local events = {}

red.on("cursor:moved", function(_, event)
    local info = red.snapshot.info()
    local view = red.snapshot.viewport()
    local windows = red.snapshot.windows()
    local label = event.cause .. event.from.y .. "-" .. event.y
        .. "/" .. event.x .. ":" .. event.lsp_character
    local function check(name, x, y)
        if event.x ~= x or event.y ~= y then
            label = label .. "!" .. name .. tostring(x) .. "," .. tostring(y)
        end
    end
    check("view", view.cursor.x, view.cursor.y)
    check("info", info.cx, info.cy + info.vtop)
    for _, buffer in ipairs(info.buffers) do
        if buffer.active then
            label = label .. ":" .. buffer.column
            if buffer.line ~= event.y then label = label .. "!line" end
        end
    end
    local found = false
    for _, window in ipairs(windows.windows) do
        if window.window_id == event.window_id then
            found = true
            check("win", window.cursor.x, window.cursor.y)
        end
    end
    if not found then label = label .. "!missing" end
    events[#events+1] = label
end)

red.command {
    name = "Coordinates",
    run = function(ctx)
        local cursor = red.editor.cursor()
        local view = red.editor.viewport().cursor
        for _, window in ipairs(red.editor.windows().windows) do
            if window.active then
                ctx.ui.message("Read " .. cursor.x .. "," .. cursor.y .. " "
                    .. view.x .. "," .. view.y .. " " .. window.cursor.x .. "," .. window.cursor.y)
            end
        end
    end,
}

red.command {
    name = "Observed",
    run = function(ctx) ctx.ui.message("Seen " .. table.concat(events, " ")) end,
}
"""

CASES = {
    "burst": ["jjj"],
    "right": ["lll"],
    "unicode": ["lll"],
    "back": ["jj", "k"],
    "scroll": ["6j", "12j", "9j"],
    "vimdoc": ["j", "\x14", "\x0e", "\r"],
    "vimclick": ["j", click(18, 1)],
    "helix-doc": ["j", " s", "\x0e", "\r"],
    "helix-work": ["j", " S", "\x0e", "\r"],
    "helix-click": ["j", click(18, 1)],
    "helix-cancel": ["j", " s", ESC],
    "helix-motion": ["j", "j", ESC],
}


def exercise(exe, reference, name):
    def install(root, env):
        script = root / "observe.lua"
        script.write_text(PLUGIN)
        cfg = root / ("config/red" if reference else "config/red-k1")
        cfg.mkdir(parents=True, exist_ok=True)
        (cfg / "config.toml").write_text(f"[plugins]\nobserve = {json.dumps(str(script))}\n")

    opts = [
        "key_hints.enabled=false", "completion.auto_trigger=false", "lsp.enabled=true",
        f"lsp.servers.rust.command={json.dumps(sys.executable)}",
        f"lsp.servers.rust.args={json.dumps(['-B', str(SERVER), name])}",
    ]
    if name.startswith("helix-"):
        opts.append("editing_model=helix")
    text = SOURCE if name != "unicode" else "é🌊wave\n"
    if name == "scroll":
        text *= 8
    with first_launch(
        exe, reference, name="sample.rs", content=text, options=opts, prepare=install, expect_welcome=False,
        enable_plugins=("barbecue", "indent_guides"),
    ) as (ed, _):
        ed.wait(lambda: "measure" in ed.lines.get(1, ""))
        settle(ed, 0.35)
        for step in CASES[name]:
            ed.send(step, frame=False)
            settle(ed, 0.25)
        ed.send(":Observed\r", frame=False)
        ed.wait(lambda: ed.lines.get(ed.rows, "").startswith("Seen "))
        settle(ed)
        first = (*grid(ed), styled_cells(ed))
        ed.send(":Coordinates\r", frame=False)
        ed.wait(lambda: ed.lines.get(ed.rows, "").startswith("Read "))
        settle(ed)
        message = ed.lines[ed.rows].split()
        assert len(message) == 4 and len(set(message[1:])) == 1, message
        return first, (*grid(ed), styled_cells(ed))


def compare(red, cases):
    failed = total = 0
    for name in cases:
        expected = exercise(red, True, name)
        actual = exercise(BINARY, False, name)
        events = expected[0][0][-1]
        assert "!" not in events and "…" not in events, (name, events)
        if name == "unicode":
            assert [record.split("/")[1] for record in events.split()[1:]] == ["1:2:3", "2:4:7", "3:5:8"]
        print(name, events)
        for before, after in zip(expected, actual, strict=True):
            if diff := difference(before, after):
                failed += 1
                print(f"{name} {diff}")
                break
        total += 1
    print(f"{total-failed}/{total} plugin event histories and final screens matched.")
    return not failed


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    args = parser.parse_args()
    if not compare(args.red.resolve(), args.cases or CASES):
        raise SystemExit(1)
