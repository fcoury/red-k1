"""Compare the storage an isolated Lua plugin leaves behind after Red exits."""

import argparse
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lua_host import BINARY, settle, with_plugin
from terminal_test import Editor
from welcome import OFFLINE

PROGRAM = r"""
local red = require("red")
local calls = 0
red.command {name="ProbeEnd",run=function(ctx)
    calls = calls + 1
    ctx.storage.set("phase","working")
    ctx.ui.message("Active "..calls)
end}
red.lifecycle("before_exit", function(ctx,state)
    ctx.storage.set("phase","closing")
    ctx.storage.set("count",calls)
    ctx.storage.set("snap",state)
    BODY
    ctx.storage.set("complete",true)
end)
red.lifecycle("deactivate", function(ctx)
    ctx.storage.set("phase","deactivated")
    ctx.storage.set("late",true)
end)
"""
ANOTHER = """
local red=require("red")
red.lifecycle("before_exit", function(ctx)
    ctx.storage.set("closing",true)
    BODY
end)
"""
SHARED = """
local red = require("red")
local active = false
red.command {name="SaveNAME", run=function(ctx)
    active = true
    ctx.storage.set("active","NAME")
    ctx.ui.message("NAME")
end}
red.lifecycle("before_exit",function(ctx)
    if active then ctx.storage.set("closing","NAME") end
end)
"""
CASES = {
    "two-names": [],
    "standard": [],
    "empty": [],
    "sessions": [],
    "sleeping": [],
    "moved": ["3l"],
    "clock": [],
    "watch": [],
    "timer": [],
    "dialog": [],
    "alias": [],
    "empty-init": [],
    "empty-reject": [],
    "pending": ["iDraft\x1b"],
    "split": [":vs other.txt\r", "jl"],
    "multi": [":e other.txt\r", "j", ":e sample.txt\r", "2l"],
    "unsaved": [":e other.txt\r", "iDraft\x1b", ":b#\r"],
    "changed": ["iDone \x1b", ":w!\r"],
    "attached-wq": ["iEdited \x1b"],
    "stop-dirty": ["iDraft\x1b"],
    "stop-split": [":vs other.txt\r", "jl"],
    "crash": [],
    "suspend": [],
    "write": [],
    "loop": [],
    "before": [],
    "after": [],
}
BODY = {
    "crash": 'error("reject before exit")',
    "suspend": "ctx.editor.info()",
    "write": 'ctx.workspace.file_operation({kind="create",path="must-not-run"},function()end)',
    "loop": "while true do end",
    "clock": 'ctx.storage.set("shape",type(ctx.time.now()))',
    "timer": 'ctx.storage.set("shape",type(ctx.time.set_timeout(100)))',
    "watch": 'local w=ctx.workspace.watch_directory({path="."},function()end);ctx.storage.set("shape",w.id)',
    "dialog": 'local id=ctx.ui.open_input("Exit","", {submitted=function()end});ctx.storage.set("shape",id)',
}


def configure(config, case):
    names = []
    for name in ("zulu", "alpha"):
        if case not in ("before", "after", "crash", "suspend", "loop", "two-names"):
            break
        path = config / (name + ".lua")
        fail = case == "before" and name == "alpha" or case == "after" and name == "zulu"
        if case == "two-names":
            path = config / name / "shared.lua"
            path.parent.mkdir()
            path.write_text(SHARED.replace("NAME", name))
        else:
            path.write_text(ANOTHER.replace("BODY", 'error("refused")' if fail else ""))
        names.append(f"{name}={json.dumps(str(path))}")
    with (config / "config.toml").open("a") as out:
        out.write("\n".join(names) + "\n")


def results(home, reference, lower, upper):
    config = home / ("config/red" if reference else "config/red-k1")
    if reference:
        prefs = config / "preferences.json"
        entries = json.loads(prefs.read_text()).get("plugin_storage", {}) if prefs.exists() else {}
    else:
        entries = {}
        for path in (home / "state/red-k1").glob("plugin-*.json"):
            name, key = path.stem.removeprefix("plugin-").split(".", 1)
            entries[name + ":" + key] = json.loads(path.read_text())
    kept = {k: v for k, v in entries.items() if k.startswith(("alpha:", "observe:", "zulu:"))}
    if "observe:snap" in kept:
        snapshot = kept["observe:snap"]
        assert lower <= snapshot.pop("saved_at") <= upper
        assert "Draft" not in json.dumps(snapshot)
    return kept


def act(ed, case):
    ed.sees("NORMAL")
    if not case.startswith("empty") and case != "sleeping":
        settle(ed, 0.15)
        ed.send(":ProbeEnd\r", frame=False)
        ed.sees("Active")
    if case == "two-names":
        for plugin in ("alpha", "zulu"):
            ed.send(":Save" + plugin + "\r", frame=False)
            ed.sees(plugin)
    for step in CASES[case]:
        ed.send(step, frame=False)
        settle(ed, 0.15)


def attached_write(exe, reference, home, work, env, args):
    # Use each editor's own client. A compatible client talking to a Rust
    # owner would not exercise the shutdown race in codersauce/red#551.
    directory = home / ("config/red/run" if reference else "state/red-k1/run")
    env = dict(env, PATH="/usr/bin:/bin", TERM="xterm-256color")
    owner = subprocess.Popen([exe, "--core-session", "tour", *args, work / "sample.txt"],
                             cwd=work, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL)
    try:
        deadline = time.monotonic() + 10
        while not (directory / "tour.pid").is_file():
            if owner.poll() is not None or time.monotonic() > deadline:
                raise AssertionError("The session owner did not start")
            time.sleep(0.02)
        ed = Editor(work, ["--attach", "tour"], env, fresh=True, binary=exe)
        try:
            act(ed, "attached-wq")
            ed.sees("Edited untouched")
            ed.send(":wq\r", frame=False)
            ed.wait(lambda: ed.proc.poll() is not None)
            ed.pump_for(0.1)
            assert owner.wait(timeout=6) == 0
            ed.check_modes()
            if reference and ed.proc.returncode == 1:
                assert b"17B written" in ed.raw and b"Broken pipe" in ed.raw
                print("Rust #551 returned 1 after writing 17 bytes and closing the owner.")
            else:
                assert ed.proc.returncode == 0 and b"Broken pipe" not in ed.raw, ed.proc.returncode
        finally:
            ed.close()
    finally:
        if owner.poll() is None:
            owner.terminate()
            owner.wait(timeout=5)


def run(exe, reference, home, case):
    source = PROGRAM.replace("BODY", BODY.get(case, ""))
    if case in ("empty-init", "empty-reject"):
        error = 'error("startup rejected")' if case == "empty-reject" else ""
        source += f"""
red.lifecycle("activate",function(ctx)
    calls=2
    ctx.storage.set("startup", true)
    {error}
end)
red.on("editor:ready",function(ctx) calls=calls+1 end)
"""
    start = int(time.time())
    work = home / "work"
    if case in ("sessions", "stop-dirty", "stop-split"):

        def setup(folder, config):
            (folder / "other.txt").write_text("other\nsecond\n")

        with with_plugin(exe, reference, home, source, setup=setup) as (ed, _):
            act(ed, case)
    else:
        work.mkdir(parents=True)
        config = home / ("config/red" if reference else "config/red-k1")
        config.mkdir(parents=True)
        script = config / ("alias.lua" if case == "alias" else "observe.lua")
        script.write_text(source)
        (config / "config.toml").write_text(f"[plugins]\nobserve={json.dumps(str(script))}\n")
        configure(config, case)
        if case == "sleeping":
            (config / "package.json").write_text(
                '{"name":"observe","activation_events":["onCommand:ProbeEnd"]}'
            )
        (work / "sample.txt").write_bytes(b"untouched\n")
        (work / "other.txt").write_bytes(b"other\nsecond\n")
        env = {
            "HOME": str(home),
            "XDG_CONFIG_HOME": str(home / "config"),
            "XDG_STATE_HOME": str(home / "state"),
            "XDG_DATA_HOME": str(home / "data"),
            "XDG_CACHE_HOME": str(home / "cache"),
        }
        args = [arg for flag in [*OFFLINE, "key_hints.enabled=false"] for arg in ("-c", flag)]
        if case == "attached-wq":
            attached_write(exe, reference, home, work, env, args)
        else:
            ed = Editor(work, [*args, "sample.txt"], env, fresh=True, binary=exe)
            try:
                act(ed, case)
                ed.quit()
            finally:
                ed.close()
    after = results(home, reference, start, int(time.time()))
    assert not (work / "must-not-run").exists()
    expected = b"Done untouched\n" if case == "changed" else b"untouched\n"
    if case == "attached-wq":
        expected = b"Edited untouched\n"
        assert after["observe:complete"] is True and after["observe:count"] == 1
        assert after["observe:snap"]["buffers"][0]["dirty"] is False
    assert (work / "sample.txt").read_bytes() == expected
    assert (work / "other.txt").read_bytes() == b"other\nsecond\n"
    assert "observe:late" not in after
    if case in ("sleeping", "empty-reject"):
        assert not after, after
    if case == "two-names":
        for plugin in ("alpha", "zulu"):
            assert after[plugin + ":active"] == after[plugin + ":closing"] == plugin
        assert not list((home / "state/red-k1").glob("plugin-shared.*"))
    if case == "write":
        assert after["observe:complete"] is True
    if case in ("crash", "suspend", "loop"):
        assert after["observe:phase"] == "closing" and "observe:complete" not in after
        assert "zulu:closing" not in after
    return after


def compare(red, cases, show):
    total = failures = 0
    for case in cases:
        with tempfile.TemporaryDirectory(prefix="ex", dir="/tmp") as tmp:
            home = Path(tmp).resolve() / "dir"
            expected = run(red, True, home, case)
            home.rename(home.with_name("rust"))
            actual = run(BINARY, False, home, case)
            total += 1
            if show or expected != actual:
                print(case, "Rust", expected)
                print(case, "K1", actual)
            failures += expected != actual
    print(f"{total - failures}/{total} shutdown records matched.")
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    parser.add_argument("--show", action="store_true")
    args = parser.parse_args()
    compare(args.red.resolve(), args.cases or CASES, args.show)
