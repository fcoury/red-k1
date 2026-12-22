"""Compare local, explicitly granted process streams and their final events."""

import argparse
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lua_host import BINARY, difference, frame, settle, with_plugin
from lua_timers import command
from lua_timers import run as offline

SOURCE = r"""
local red = require("red")
local task
local outputs = red.array()
local function finish(_, event)
    assert(task and task.id == event.process_id)
    assert(event.plugin_name == "observe")
    local id = event.process_id
    assert(#id == 36 and id:sub(15,15) == "4" and id:find("^[a-f0-9]+%-[a-f0-9]+%-[a-f0-9]+%-[89ab][a-f0-9]+%-[a-f0-9]+$"))
    event.process_id = "checked"
    table.insert(outputs,event)
    if event.type == "stdout" and event.line == "waiting" then
        red.ui.message("Process ready")
    elseif event.type == "exit" then
        red.storage.set("result",outputs)
        red.ui.message("Finished "..#outputs)
    end
end
red.command {name="Begin",run=function(ctx)
    task=ctx.process.stream({
        command="python3", args={"helper.py","literal $HOME","two words"},
        cwd="task", stdin="line 1\nline 2\n", raw_output=RAW
    },finish)
end}
red.command {name="Stop",run=function(ctx)
    task:stop()
    task:stop()
end}
red.command {name="Report",run=function(ctx)
    ctx.storage.set("report",outputs)
    ctx.ui.message("Recorded "..#outputs)
end}
"""
HELPER = r"""
import sys, time

assert sys.argv[1:] == ["literal $HOME", "two words"]
assert sys.stdin.buffer.read() == b"line 1\nline 2\n"
"""
CASES = {
    "text": r'sys.stdout.buffer.write(b"one\r\n\ntwo\nlast")',
    "error": r'sys.stderr.buffer.write(b"err\xffor\ntrailing"); sys.exit(7)',
    "unicode": 'print("naïve 海 🌊")',
    "raw": r'sys.stdout.buffer.write("雪\0file\r\n".encode())',
    "empty": "pass",
    "stop": 'print("waiting",flush=True);time.sleep(8);print("late")',
    "burst": 'print("\\n".join(str(i) for i in range(300)))',
    "offline": "",
}


def run(exe, reference, root, name):
    if name == "offline":
        root.mkdir()
        script, fixture = command(
            'local s=ctx.process.stream({command="helper"},function()end); s:stop(); return s.id'
        )
        fixture["processes"] = ["helper"]
        result = offline(exe, root, (script, fixture))
        assert result["result"] == "mock-1"
        return [], result

    content = HELPER + CASES[name] + "\n"

    def setup(work, config):
        directory = work / "task"
        directory.mkdir()
        (directory / "helper.py").write_text(content)

    source = SOURCE.replace("RAW", "true" if name == "raw" else "false")
    settings = '[plugin_permissions.observe]\nprocess=["python3"]'
    frames = []
    with with_plugin(exe, reference, root, source, setup=setup, settings=settings) as (ed, stored):
        ed.send(":Begin\r", frame=False)
        if name == "stop":
            ed.sees("Process ready")
            settle(ed, 0.10)
            frames.append(frame(ed))
            ed.send(":Stop\r", frame=False)
        ed.sees("Finished ")
        settle(ed, 0.10)
        frames.append(frame(ed))
        result = stored("result")
        assert result[-1]["type"] == "exit", result[-1]
        if name == "stop":
            assert len(result) == 2 and result[-1]["code"] is None, result
        if name == "burst":
            assert [event["line"] for event in result[:-1]] == [str(i) for i in range(300)]
        ed.send(":Stop\r", frame=False)
        settle(ed, 0.14)
        frames.append(frame(ed))
        ed.send(":Report\r", frame=False)
        ed.sees("Recorded ")
        settle(ed, 0.10)
        frames.append(frame(ed))
        assert stored("report") == result
        assert (root / "work/task/helper.py").read_text() == content
    return frames, result


def compare(red, names):
    grids = events = failures = fixtures = 0
    for name in names:
        with tempfile.TemporaryDirectory(dir="/tmp", prefix="ps") as tmp:
            root = Path(tmp).resolve() / "dir"
            expected, left = run(red, True, root, name)
            root.rename(root.with_name("rust"))
            actual, right = run(BINARY, False, root, name)
            if name == "offline":
                fixtures += 1
            else:
                events += len(left)
            if left != right:
                print(name, str(left)[:450], str(right)[:450])
                failures += 1
            for i, (a, b) in enumerate(zip(expected, actual, strict=True)):
                grids += 1
                if diff := difference(a, b):
                    print(name, i, diff)
                    failures += 1
    print(
        f"{grids} process screens, {events} live events, {fixtures} offline fixtures, {failures} differences."
    )
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    args = parser.parse_args()
    compare(args.red.resolve(), args.cases or CASES)
