"""Check the fixture clock, keyed timeouts and deferred request order in both Lua hosts."""

import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lua_host import BINARY

PRELUDE = r'''
local red = require("red")
local seen = red.array()
local function note(value) table.insert(seen, value) end
red.on("timeout:callback", function(ctx, event)
    note({timer=event.timer_id, time=ctx.time.now()})
end)
red.command {name="Read", run=function(ctx)
    return {events=seen, time=ctx.time.now()}
end}
'''
BEGIN = 'red.command {name="Begin", run=function(ctx)\n'
END = '\nend}\n'
READ = {"command": "Read"}


def tick(ms):
    return {"advance_ms": ms}


def motion(key, label, ms=10):
    return {"event": "cursor:moved", "payload": {"group": key, "tag": label, "delay": ms}}


def reply(text, index=1):
    return {"reply": "GetBufferText", "index": index, "value": {"text": text}}


def command(body, steps=()):
    return PRELUDE + BEGIN + body + END, {"steps": list(steps)}


def listener(body, steps, deferred=True):
    plugin = PRELUDE + 'red.on("cursor:moved", function(ctx, e)\n' + body + "\nend)\n"
    return plugin + BEGIN + "return true" + END, {
        "defer": ["GetBufferText"] if deferred else [],
        "steps": [*steps, READ],
    }


DEBOUNCE = r'''
    ctx.time.debounce(e.group, e.delay, function(red)
        note({tag=e.tag, time=red.time.now()})
    end)
'''
AWAIT = r'''
    ctx.tasks.latest(e.group, function(red)
        local data = red.buffers.text()
        note({tag=e.tag, text=data.text})
    end)
'''
CALLBACK = r'''
    ctx.tasks.latest(e.group, function(red)
        red.buffers.text(function(data,id)
            note({tag=e.tag, text=data.text, id=id})
        end)
    end)
'''
A = motion("same", "old")
B = motion("same", "new")
C = motion("other", "other")
CASES = {
    "schedule": command("return {ctx.time.now(),ctx.time.set_timeout(0),ctx.time.set_timeout(10)}"),
    "zero": command("ctx.time.set_timeout(0)", [tick(0), READ]),
    "unexpired": command("ctx.time.set_timeout(50)", [tick(49), READ]),
    "elapsed": command("ctx.time.set_timeout(50)", [tick(49), tick(1), READ]),
    "late": command("ctx.time.set_timeout(5)", [tick(50), READ]),
    "order": command("for _,d in ipairs({50,10,3,10,1,9,3,3,3,3,50}) do ctx.time.set_timeout(d) end",
                     [tick(10), tick(40), READ]),
    "cancel": command("local t=ctx.time.set_timeout(0); ctx.time.cancel_timeout(t)", [tick(0), READ]),
    "double-cancel": command("local t=ctx.time.set_timeout(20); ctx.time.cancel_timeout(t); ctx.time.cancel_timeout(t)",
                             [tick(50), READ]),
    "rearm": command("local t=ctx.time.set_timeout(5); ctx.time.cancel_timeout(t); ctx.time.set_timeout(10)",
                     [tick(5), tick(6), READ]),
    "reload": command("ctx.time.set_timeout(9)", [{"reload": True}, tick(10), READ]),
    "late-second-tick": command("ctx.time.set_timeout(1)", [tick(5), tick(5), READ]),
    "clock-saturates": command("ctx.time.set_timeout(200)", [tick(2**64-5), tick(100), READ]),
    "timer-saturates": command("ctx.time.set_timeout(1000)", [tick(2**64-50), {"command": "Begin"},
                                                              tick(48), tick(2), READ]),
    "delay-fraction": command("ctx.time.set_timeout(2.9)", [tick(1), tick(1), READ]),
    "delay-long-string": command('ctx.time.set_timeout("18446744073709551615")', [tick(10), READ]),
    "cancel-siblings": command("""
        local ids = {}
        for i=1,40 do ids[i] = ctx.time.set_timeout(i%4) end
        for i=1,#ids,2 do ctx.time.cancel_timeout(ids[i]) end
    """, [tick(1), tick(2), READ]),
    "debounce-late": listener(DEBOUNCE, [A, tick(11), B, tick(20)], False),
    "debounce-same-time": listener(DEBOUNCE, [A, B, C, tick(10)], False),
    "debounce": listener(DEBOUNCE, [A, tick(3), B, tick(7), tick(3)], False),
    "keys": listener(DEBOUNCE, [A, C, tick(4), B, tick(6), tick(8)], False),
    "latest": listener(AWAIT, [A, B, reply("slow"), reply("fast")]),
    "reversed": listener(AWAIT, [A, B, reply("fast", 2), reply("slow")]),
    "separate": listener(AWAIT, [A, C, reply("two", 2), reply("one")]),
    "superseded": listener(AWAIT, [A, B, reply("slow")]),
    "third-wins": listener(AWAIT, [A, A, B, reply("late", 2), reply("current", 2), reply("older")]),
    "completed": listener(AWAIT, [A, reply("one"), B, reply("two")]),
    "callback": listener(CALLBACK, [A, B, reply("slow"), reply("fast")]),
    "callback-backwards": listener(CALLBACK, [A, B, reply("fast", 2), reply("slow")]),
    "reload-pending": listener(AWAIT, [A, {"reload": True}, B]),
    "reload-current": listener(AWAIT, [A, {"reload": True}, B, reply("fresh", 2), reply("stale")]),
    "reload-clock": command("ctx.time.set_timeout(7)", [tick(3), {"reload": True}, {"command":"Begin"}, tick(7), READ]),
    "reload-request": listener(AWAIT, [A, {"reload": True}, reply("slow")]),
}
for arg in ("1.8", '"2"', "-1", "2147483648", "5000000000", "true", "nil"):
    CASES["delay-" + arg] = command(f"ctx.time.set_timeout({arg})", [tick(2), READ])
for ms in (0, 2147483648, 5000000000):
    CASES[f"tick-{ms}"] = command("ctx.time.set_timeout(1)", [tick(ms), READ])


def run(exe, root, case):
    source, fixture = case
    (root / "time.lua").write_text(source)
    (root / "case.json").write_text(json.dumps(fixture))
    env = {"HOME": str(root), "XDG_CONFIG_HOME": str(root), "PATH": "/usr/bin:/bin"}
    result = subprocess.run([exe, "plugin", "try", "time.lua", "Begin", "--fixture", "case.json", "--json"],
                            cwd=root, text=True, capture_output=True, env=env, timeout=15)
    if result.returncode:
        return {"code": result.returncode, "error": result.stderr.strip(), "output": result.stdout.strip()}
    return json.loads(result.stdout)["data"]


def compare(red, names):
    wrong = 0
    for name in names:
        with tempfile.TemporaryDirectory(prefix="rk-time-", dir="/tmp") as directory:
            root = Path(directory).resolve()
            a = run(red, root, CASES[name])
            b = run(BINARY, root, CASES[name])
            if name in ("delay--1", "delay-true", "delay-nil"):
                assert a["code"] == 1 and "invalid timeout" in a["error"]
            else:
                assert "code" not in a, (name, a)
            if name in ("latest", "reversed"):
                assert a["result"]["events"] == [{"tag": "new", "text": "fast"}]
            if a != b:
                wrong += 1
                for field in sorted(a.keys() | b.keys()):
                    if a.get(field) != b.get(field):
                        print(name, field, repr(a.get(field))[:250], repr(b.get(field))[:250])
    print(f"{len(names)-wrong}/{len(names)} fixture clock and request transcripts matched.")
    if wrong:
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    args = parser.parse_args()
    compare(args.red.resolve(), args.cases or CASES)
