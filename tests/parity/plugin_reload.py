"""Exercise live Lua reloads through regular files in private workspaces."""

import argparse
import json
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lua_host import BINARY, difference, frame, settle, with_plugin

PROGRAM = r'''
local red = require("red")
local tag = TAG
local ready, visits = 0, 0
local imported = "none"
local module = MODULE
red.on("editor:ready", function() ready=ready+1 end)
red.command {name="Use"..tag, run=function(ctx) ctx.ui.message("Running "..tag) end}
red.command {name="Version", args={check="integer"}, run=function(ctx,args)
    visits = visits + 1
    local value = {tag=tag, ready=ready, module=module, visits=visits, imported=imported,
                   marker=ctx.storage.get("marker"), closed=ctx.storage.get("closed")}
    ctx.storage.set("reply"..args.check, value)
    ctx.ui.message("Snapshot "..args.check.." "..tag.." "..module)
end}
'''
HOOKS = r'''
red.lifecycle("activate", function(ctx)
    local first = {One=true, Sticky=true, Noisy=true, Nil=true, Bool=true, Array=true, Order=true}
    if tag == "Pending" or tag == "Process" then return end
    if not first[tag] then ctx.storage.set("marker", tag) end
    if tag == "Loud" then ctx.ui.message("Candidate activated") end
    if tag == "Move" then ctx.editor.set_cursor_position(3, 0, false) end
    if tag == "Allowed" or tag == "Abort" then
        ctx.workspace.file_operation({kind="create",path="from-activation.txt"}, function(info)
            ctx.storage.set("marker", info.ok and "success" or "failure")
        end)
        ctx.storage.set("marker", "overwritten")
        if tag == "Abort" then error("drop this") end
    end
    if tag == "Show" or tag == "Hide" then
        ctx.ui.picker {title="Activation picker",items={{id="a",label="apple"}},
                       selected=function(item) ctx.ui.message("Picked "..item.id) end}
        if tag == "Hide" then error("drop this") end
    end
    if tag == "BadTimer" or tag == "Timer" then
        ctx.time.debounce("refresh", 10, function() ctx.storage.set("marker", "fired") end)
        if tag == "BadTimer" then error("drop timer") end
    end
    if tag == "Broken" then
        ctx.editor.set_cursor_position(4, 0, false)
        ctx.storage.set("marker", "rejected")
        error("activation refused")
    end
end)
red.lifecycle("state_export", function(ctx)
    if tag == "Nil" then return nil end
    if tag == "Bool" then return false end
    if tag == "Array" then return red.array {false,"✨",9007199254740993,red.json.null} end
    if tag == "Pending" then
        ctx.time.debounce("unused", 25, function() ctx.storage.set("marker", "abandoned") end)
        error("cancel timer")
    end
    if tag == "Process" then
        ctx.process.spawn {command="never-launch-in-reload"}
    end
    if tag == "Sticky" then
        ctx.storage.set("marker", "abandoned")
        error("export refused")
    end
    return {generation=tag, count=visits}
end)
red.lifecycle("state_import", function(ctx,data)
    if tag == "Reject" then error("import refused") end
    if tag == "Raw" then imported=red.json.encode(data) return end
    imported = data.generation
    visits = data.count
end)
red.lifecycle("deactivate", function(ctx)
    ctx.storage.set("closed", tag)
    if tag == "Order" then ctx.storage.set("marker", "old") end
    if tag == "Noisy" then error("teardown failed") end
end)
'''


def plugin(tag, *, hooks=True, module=None):
    if tag == "Syntax":
        return "local name =\n"
    value = f'require("{module}")' if module else '"base"'
    return PROGRAM.replace("TAG", json.dumps(tag)).replace("MODULE", value) + (HOOKS if hooks else "")


def imported(value):
    return "return " + json.dumps(value) + "\n"


CASES = {
    "raw-nil": [plugin("Nil"), plugin("Raw")],
    "raw-bool": [plugin("Bool"), plugin("Raw")],
    "raw-array": [plugin("Array"), plugin("Raw")],
    "order": [plugin("Order"), plugin("Two")],
    "callback": [plugin("One"), plugin("Allowed")],
    "abort": [plugin("One"), plugin("Abort")],
    "dialog": [plugin("One"), plugin("Show")],
    "hide": [plugin("One"), plugin("Hide")],
    "recover": [plugin("Syntax"), plugin("One")],
    "repair": [plugin("Broken"), plugin("Two")],
    "status": [plugin("One"), plugin("Syntax"), plugin("Three")],
    "rejected-timer": [plugin("One"), plugin("BadTimer")],
    "active-timer": [plugin("One"), plugin("Timer")],
    "versions": [plugin("One"), plugin("Two"), plugin("Three")],
    "plain": [plugin("One", hooks=False), plugin("Two", hooks=False)],
    "announce": [plugin("One"), plugin("Loud")],
    "position": [plugin("One"), plugin("Move"), plugin("Broken")],
    "flurry": [plugin("One"), plugin("Two"), plugin("Broken"), plugin("Syntax"), plugin("Reject"), plugin("Three")],
    "syntax": [plugin("One"), plugin("Syntax"), plugin("Three")],
    "activate": [plugin("One"), plugin("Broken"), plugin("Three")],
    "import": [plugin("One"), plugin("Reject"), plugin("Three")],
    "export": [plugin("Sticky"), plugin("Two")],
    "export-timer": [plugin("Pending"), plugin("Two")],
    "export-process": [plugin("Process"), plugin("Two")],
    "teardown": [plugin("Noisy"), plugin("Two")],
    "without-import": [plugin("One"), plugin("Two", hooks=False), plugin("Three")],
    "without-export": [plugin("One", hooks=False), plugin("Two"), plugin("Three")],
    "atomic": [plugin("One"), plugin("Two"), plugin("Three")],
    "same-size": [plugin("One"), plugin("Two")],
    "unused": [plugin("One"), ("extra.lua", imported("ignored"))],
    "module": [plugin("One", module="part"), ("part.lua", imported("two")), ("part.lua", imported("three"))],
    "nested": [plugin("One", module="part"), ("sub/child.lua", imported("changed"))],
    "module-failure": [plugin("One", module="part"), ("part.lua", "local err =\n"), ("part.lua", imported("fixed"))],
    "changed-imports": [plugin("One", module="part"), plugin("Two", module="extra"),
                        ("part.lua", imported("stale")), ("extra.lua", imported("fresh"))],
    "missing": [plugin("One"), plugin("Two", module="absent"), ("absent.lua", imported("appeared"))],
}


def run(exe, reference, root, name):
    steps = CASES[name]
    module_dir = root / "observe"
    entry = root / "observe.lua"

    def setup(work, config):
        (config / "observe.lua").rename(entry)
        (config / "config.toml").write_text(f"[plugins]\nobserve={json.dumps(str(entry))}\n")
        (module_dir / "sub").mkdir(parents=True)
        nested = 'return require("sub.child")\n'
        (module_dir / "part.lua").write_text(nested if name == "nested" else imported("one"))
        (module_dir / "sub/child.lua").write_text(imported("child"))
        (module_dir / "extra.lua").write_text(imported("spare"))

    grids, replies = [], []
    with with_plugin(exe, reference, root, steps[0], setup=setup) as (ed, stored):
        for i, change in enumerate(steps, 1):
            if i > 1:
                path, source = (module_dir / change[0], change[1]) if isinstance(change, tuple) else (entry, change)
                if name == "atomic":
                    tmp = path.with_suffix(".new")
                    tmp.write_text(source)
                    tmp.replace(path)
                else:
                    path.write_text(source)
                # A failed reload deliberately produces no editor message.
                # Give both watchers three poll intervals before the next key.
                ed.pump_for(0.75)
                grids.append(frame(ed))
                if name in ("callback", "abort"):
                    created = root / "work/from-activation.txt"
                    assert created.exists() == (name == "callback"), name
                    if created.exists():
                        assert created.read_bytes() == b""
                if name in ("dialog", "hide"):
                    assert ("Activation picker" in ed.screen) == (name == "dialog"), ed.screen
                    ed.send("\r", frame=False)
                    if name == "dialog":
                        ed.sees("Picked a")
                    settle(ed, 0.18)
                    grids.append(frame(ed))
                if name == "status":
                    ed.send(":plugin-status\r", frame=False)
                    settle(ed, 0.18)
                    grids.append(frame(ed))
                    ed.send("\x1b", frame=False)
                    settle(ed, 0.18)
            if name in ("recover", "repair") and i == 1:
                ed.sees("stopped for this session")
                settle(ed, 0.10)
                grids.append(frame(ed))
                continue
            ed.send(f":Version check={i}\r", frame=False)
            ed.sees(f"Snapshot {i} ")
            settle(ed, 0.10)
            snapshot = stored(f"reply{i}")
            if i == 2 and name in ("callback", "active-timer", "order"):
                expected = {"callback": "success", "active-timer": "fired", "order": "Two"}
                assert snapshot["marker"] == expected[name], snapshot
            if i == 2 and name in ("export-timer", "export-process", "export"):
                assert snapshot["ready"] == 1 and snapshot["visits"] == 2, snapshot
                assert snapshot["marker"] is None and snapshot["closed"] is None, snapshot
            if i == 2 and name in ("abort", "hide", "activate", "import", "rejected-timer"):
                assert snapshot["tag"] == "One" and snapshot["marker"] is None, snapshot
            replies.append(snapshot)
            grids.append(frame(ed))
            if name in ("syntax", "activate", "import") and i == 2:
                ed.send(":UseOne\r", frame=False)
                ed.sees("Running One")
                settle(ed, 0.09)
                grids.append(frame(ed))
        assert (root / "work/sample.txt").read_bytes() == b"untouched\n"
    return grids, replies


def compare(red, names, show):
    checked = total = errors = 0
    for name in names:
        with tempfile.TemporaryDirectory(dir="/tmp", prefix="rl") as tmp:
            root = Path(tmp).resolve() / "dir"
            left, expected = run(red, True, root, name)
            root.rename(root.with_name("red"))
            right, observed = run(BINARY, False, root, name)
            for i, (a, b) in enumerate(zip(expected, observed, strict=True)):
                checked += 1
                if a != b or show:
                    print(name, i, a, b)
                errors += a != b
            for i, (a, b) in enumerate(zip(left, right, strict=True)):
                total += 1
                if reason := difference(a, b):
                    print(name, i, reason)
                    errors += 1
    print(f"{total} reload grids, {checked} stored snapshots, {errors} differences.")
    if errors:
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    parser.add_argument("--show", action="store_true")
    args = parser.parse_args()
    compare(args.red.resolve(), args.cases or CASES, args.show)
