"""Compare live callbacks in isolated editor sessions without comparing wall clocks."""

import argparse
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lua_host import BINARY, difference, frame, settle, with_plugin

SETUP = r'''
local red = require("red")
local labels, seen = {}, red.array()
local origin, goal
local valid, unique, monotonic = true, true, true
local function arm(ctx, delay, label)
    local id = ctx.time.set_timeout(delay)
    valid = valid and type(id) == "string" and #id == 36 and
        id:sub(15,15) == "4" and id:find("^[a-f0-9]+%-[a-f0-9]+%-[a-f0-9]+%-[89ab][a-f0-9]+%-[a-f0-9]+$") ~= nil
    unique = unique and labels[id] == nil
    labels[id] = label
    return id
end
red.on("timeout:callback", function(ctx, event)
    local id = event.timer_id
    local now = ctx.time.now()
    monotonic = monotonic and math.type(now) == "integer" and now >= origin
    table.insert(seen, labels[id] or "dynamic")
    if #seen == goal then ctx.ui.message("Burst complete") end
end)
red.command{name="Read",run=function(ctx)
    ctx.storage.set("transcript", {valid=valid, unique=unique, monotonic=monotonic, events=seen})
    ctx.ui.message("Timer results recorded")
end}
red.command{name="Begin",run=function(ctx)
    origin = ctx.time.now()
'''
END = '''
    ctx.ui.message("Timers armed")
end}
'''
CASES = {
    "single": 'arm(ctx,10,"one")',
    "zero": 'arm(ctx,0,"zero")',
    "cancel": 'local t=arm(ctx,60,"cancelled"); ctx.time.cancel_timeout(t); arm(ctx,100,"other")',
    "cancel-first": '''
        local first=arm(ctx,100,"a")
        arm(ctx,100,"b")
        arm(ctx,100,"c")
        arm(ctx,100,"d")
        ctx.time.cancel_timeout(first)
    ''',
    "cancel-middle": '''
        arm(ctx,90,"a")
        local second=arm(ctx,90,"b")
        arm(ctx,90,"c")
        arm(ctx,90,"d")
        ctx.time.cancel_timeout(second)
    ''',
    "zero-cancel": 'local t=arm(ctx,0,"cancelled"); ctx.time.cancel_timeout(t); arm(ctx,20,"second")',
    "chronological": 'arm(ctx,180,"last");arm(ctx,100,"middle");arm(ctx,5,"first")',
    "debounce": '''
        ctx.time.debounce("name",60,function() table.insert(seen,"old") end)
        ctx.time.debounce("name",60,function() table.insert(seen,"fresh") end)
    ''',
    "separate": '''
        ctx.time.debounce("a",30,function() table.insert(seen,"first") end)
        ctx.time.debounce("b",140,function() table.insert(seen,"second") end)
    ''',
    "cancel-missing": 'ctx.time.cancel_timeout("no-such-timer");arm(ctx,20,"live")',
    "many": 'for i=1,24 do arm(ctx,100,i) end',
    "burst": 'goal=160; for i=1,goal do arm(ctx,250,i) end',
    "churn": '''
        for i=1,80 do
            local t=arm(ctx,3000,i)
            ctx.time.cancel_timeout(t)
        end
        arm(ctx,25,"still active")
    ''',
    "decimal": 'arm(ctx,10.9,"float")',
    "digits": 'arm(ctx,"8","string")',
    "negative": 'arm(ctx,-1,"negative")',
    "above-int32": 'local id=arm(ctx,5000000000,"far");ctx.time.cancel_timeout(id);arm(ctx,10,"now")',
}


def run(exe, reference, root, name):
    with with_plugin(exe, reference, root, SETUP + CASES[name] + END) as (ed, stored):
        ed.send(":Begin\r", frame=False)
        ed.sees("Timers armed")
        if name == "burst":
            ed.wait(lambda: "Burst complete" in ed.screen, timeout=10)
        else:
            ed.pump_for(0.42)
        ed.send(":Read\r", frame=False)
        ed.sees("Timer results recorded")
        settle(ed, 0.11)
        return stored("transcript"), frame(ed)


def compare(red, names):
    matched = grids = 0
    for name in names:
        with tempfile.TemporaryDirectory(prefix="rk-clock-", dir="/tmp") as directory:
            root = Path(directory).resolve() / "home"
            before, a = run(red, True, root, name)
            root.rename(root.with_name("red"))
            after, b = run(BINARY, False, root, name)
            if name in ("many", "burst"):
                count = 160 if name == "burst" else 24
                assert before["events"] == list(range(1, count + 1))
            assert before["valid"] and before["unique"] and before["monotonic"]
            if before != after:
                print(name, before, after)
            else:
                matched += 1
            if diff := difference(a, b):
                print(name, diff)
            else:
                grids += 1
    print(f"{matched}/{len(names)} live timer histories and {grids}/{len(names)} styled screens matched.")
    if grids != len(names) or matched != len(names):
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    args = parser.parse_args()
    compare(args.red.resolve(), args.cases or CASES)
