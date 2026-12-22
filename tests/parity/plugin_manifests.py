"""Change metadata around one Lua plugin in disposable editor sessions."""

import argparse
import json
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lua_host import BINARY, difference, frame, settle, with_plugin

SOURCE = '''
local red = require("red")
local who = "One"
local generation, ready, visits = 1, 0, 0
red.lifecycle("state_export", function() return generation end)
red.lifecycle("state_import", function(ctx, old) generation = old + 1 end)
red.on("editor:ready", function() ready = ready + 1 end)
red.command {name="ShowBuild", run=function(ctx)
    visits = visits + 1
    ctx.ui.message("Build "..who.." hooks "..generation.." ready "..ready.." visits "..visits)
end}
'''
VALID = '''schema_version = 1
[plugin]
id = "observe"
name = "Observe"
version = "1.0.0"
red_api = "^0.23.0"
entry = "observe.lua"
[activation]
commands = ["ShowBuild"]
'''
OTHER = VALID.replace("observe.lua", "other.lua")
PARENT = VALID.replace("observe.lua", "code/observe.lua")
SIMPLE = '{"name":"observe","version":"1.0.0"}'
FUTURE = '{"name":"observe","red_api_version":"^99.0.0"}'
MANIFEST = "red-plugin.toml"
ADJACENT = "package.json"
ENTRY = "observe.lua"
UPDATE = SOURCE.replace('"One"', '"Two"')
PARENT_MANIFEST = "../" + MANIFEST
FIRST_USE = {
    "manifest-command": {MANIFEST: VALID},
    "absent-command": {MANIFEST: VALID.replace("ShowBuild", "Missing")},
    **{event: {ADJACENT: json.dumps({"name": "observe", "activation_events": [event]})}
       for event in ("onCommand:ShowBuild", "cursor:moved", "onEvent:cursor:moved", "editor:ready")},
}
LISTENER = '''
local seen = 0
red.on("cursor:moved", function(ctx)
    seen = seen + 1
    ctx.ui.message("Moved "..seen)
end)
'''
CASES = {
    **{name: [metadata] for name, metadata in FIRST_USE.items()},
    "created": [{}, {MANIFEST: VALID}, {MANIFEST: VALID.replace("1.0.0", "2.0.0")}, {MANIFEST: None}],
    "sibling": [{MANIFEST: OTHER}, {MANIFEST: OTHER.replace("1.0.0", "2.0.0")}, {MANIFEST: None}],
    "malformed": [{}, {MANIFEST: "[invalid"}, {MANIFEST: None}],
    "combined": [{}, {MANIFEST: "[invalid", ENTRY: UPDATE}, {MANIFEST: None}],
    "ancestor": [{}, {PARENT_MANIFEST: PARENT}, {PARENT_MANIFEST: None}],
    "competing": [{MANIFEST: VALID}, {PARENT_MANIFEST: PARENT}, {PARENT_MANIFEST: None}],
    "json": [{}, {ADJACENT: SIMPLE}, {ADJACENT: SIMPLE.replace("1.0.0", "2.0.0")}, {ADJACENT: None}],
    "malformed-json": [{}, {ADJACENT: "{"}, {ADJACENT: SIMPLE}],
    "json-first": [{ADJACENT: "{"}, {ADJACENT: SIMPLE}],
    "invalid": [{MANIFEST: "[invalid"}, {MANIFEST: VALID}],
    "unsupported": [{MANIFEST: VALID.replace("0.23.0", "9.0.0")}, {MANIFEST: VALID}],
    "future": [{}, {ADJACENT: FUTURE}, {ADJACENT: SIMPLE}],
    "override": [{MANIFEST: VALID}, {ADJACENT: FUTURE}, {MANIFEST: None}, {ADJACENT: None}],
    "unavailable": [{}, {MANIFEST: VALID.replace("ShowBuild", "Missing")}, {MANIFEST: VALID}],
    "notices": [{MANIFEST: "[invalid"}, {MANIFEST: VALID}],
}


def first_use(ed, name):
    # Pending commands can be typed, but only a registered command
    # participates in palette search and command-line completion.
    command = "Missing" if name == "absent-command" else "ShowBuild"
    keys = [":plugin-status\r", "\x1b", " ?", "ShowBuild", "\x1b", ":ShowB\t", "\x1b",
            "l", "l", f":{command}\r", "l", " ?", "ShowBuild", "\x1b"]
    screens = []
    for key in keys:
        ed.send(key, frame=False)
        settle(ed, 0.18)
        screens.append(frame(ed))
    if name.endswith("cursor:moved"):
        for index, count in [(7, 1), (8, 2), (10, 3)]:
            assert screens[index][0][-1] == f"Moved {count}"
    return screens


def run(exe, reference, root, name):
    steps = CASES[name]
    folder = root / "code"
    entry = folder / ENTRY
    source = SOURCE + (LISTENER if name in FIRST_USE else "")
    expected = {ENTRY: source}

    def change(files):
        expected.update(files)
        for filename, data in files.items():
            target = folder / filename
            if data is None:
                target.unlink()
            else:
                target.write_text(data)

    def setup(work, config):
        folder.mkdir()
        (config / ENTRY).rename(entry)
        (config / "config.toml").write_text(f"[plugins]\nobserve={json.dumps(str(entry))}\n")
        change(steps[0])

    screens = []
    with with_plugin(exe, reference, root, source, setup=setup) as (ed, _):
        if name in FIRST_USE:
            screens = first_use(ed, name)
            assert entry.read_text() == source
            return screens
        for i, step in enumerate(steps):
            if i:
                change(step)
                # A rejected replacement is silent until the status picker opens.
                ed.pump_for(0.8)
            ed.send(":plugin-status\r", frame=False)
            ed.sees("Plugin status")
            settle(ed, 0.18)
            screens.append(frame(ed))
            ed.send("\x1b", frame=False)
            ed.wait(lambda: "Plugin status" not in ed.screen)
            ed.send(":ShowBuild\r", frame=False)
            ed.wait(lambda: "Build " in ed.lines[ed.rows] or "unknown command" in ed.lines[ed.rows])
            settle(ed, 0.12)
            screens.append(frame(ed))
            if name == "notices" and i == 0:
                for key in ("\x1b", "l", "u", ":set number\r", ":w!\r", "\x1b", "l"):
                    ed.send(key, frame=False)
                    settle(ed, 0.18)
                    assert "1 needs attention" in ed.lines[ed.rows]
                    screens.append(frame(ed))
            for filename, text in expected.items():
                path = folder / filename
                assert (path.read_text() if path.exists() else None) == text, filename
    return screens


def compare(red, cases):
    total = wrong = 0
    for name in cases:
        with tempfile.TemporaryDirectory(dir="/tmp", prefix="rm") as tmp:
            root = Path(tmp).resolve() / "dir"
            expected = run(red, True, root, name)
            root.rename(root.with_name("rust"))
            actual = run(BINARY, False, root, name)
            for index, (a, b) in enumerate(zip(expected, actual, strict=True)):
                total += 1
                if reason := difference(a, b):
                    print(name, index, reason)
                    wrong += 1
    print(f"{total-wrong}/{total} styled manifest screens matched across {len(cases)} histories.")
    if wrong:
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    args = parser.parse_args()
    compare(args.red.resolve(), args.cases or CASES)
