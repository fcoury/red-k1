"""Read the same Lua slots after a fresh process, including keys unsafe as filenames."""

import argparse
import hashlib
import json
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lua_host import BINARY, frame, with_plugin
from lua_timers import run as fixture
from welcome import Editor, OFFLINE

KEYS = [
    "Key", "key", "KEY", "", ":", "other:slot", "/absolute", "a/b", "../parent", "a.b",
    "é", "e\u0301", "🚀", "a\tb", "x" * 250, "a\x00b",
]
SCRIPT = r'''
local red = require("red")
local keys = red.json.decode(KEYS)
local function read(ctx, key)
    local rows = red.array()
    for _, name in ipairs(keys) do table.insert(rows, ctx.storage.get(name)) end
    ctx.storage.set(key, rows)
    ctx.ui.message("Checked-"..key)
end
red.command{name="WriteSlots", run=function(ctx)
    for i,name in ipairs(keys) do ctx.storage.set(name, i) end
    read(ctx, "initial")
end}
red.command{name="ReadSlots", run=function(ctx) read(ctx, "reopened") end}
red.on("editor:ready", function(ctx) ctx.ui.message("SlotsReady") end)
'''.replace("KEYS", json.dumps(json.dumps(KEYS, ensure_ascii=False), ensure_ascii=False))


def run(exe, reference, home):
    with with_plugin(exe, reference, home, SCRIPT) as (ed, read):
        ed.send(":WriteSlots\r", frame=False)
        ed.sees("Checked-initial")
        first = read("initial")

    work = home / "work"
    env = dict(HOME=str(home), XDG_CONFIG_HOME=str(home / "config"), XDG_STATE_HOME=str(home / "state"),
               XDG_DATA_HOME=str(home / "data"), XDG_CACHE_HOME=str(home / "cache"))
    args = [item for flag in OFFLINE for item in ("-c", flag)]
    ed = Editor(work, [*args, "sample.txt"], env, fresh=True, binary=exe)
    try:
        ed.sees("SlotsReady")
        ed.send(":ReadSlots\r", frame=False)
        ed.sees("Checked-reopened")
        ed.quit()
    finally:
        ed.close()
    if reference:
        prefs = json.loads((home / "config/red/preferences.json").read_bytes())
        second = prefs["plugin_storage"]["observe:reopened"]
    else:
        state = home / "state/red-k1"
        second = json.loads((state / "plugin-observe.reopened.json").read_bytes())
        entries = list(state.glob("plugin-observe.*.json"))
        assert len(entries) == len(KEYS) + 2 and all(path.is_file() for path in entries)
    assert (work / "sample.txt").read_bytes() == b"untouched\n"
    assert first == second == list(range(1, len(KEYS) + 1))
    return first, second


INVALID = ("ctx.storage.get()", "ctx.storage.get(false)", "ctx.storage.set(1, 2)", "ctx.storage.set(false, 2)")


def invalid(exe, reference, home, call):
    script = '''local red = require("red")
red.command{name="SeedValue", run=function(ctx)
    ctx.storage.set("", "unchanged")
    ctx.ui.message("Seeded")
end}
red.command{name="Begin", run=function(ctx)
    CALL
    ctx.storage.set("after", "unexpected")
end}'''.replace("CALL", call)
    with with_plugin(exe, reference, home, script) as (ed, _):
        ed.send(":SeedValue\r", frame=False)
        ed.sees("Seeded")
        ed.send(":Begin\r", frame=False)
        ed.sees("requires a stor")
        state = frame(ed)
    if reference:
        saved = json.loads((home / "config/red/preferences.json").read_bytes())["plugin_storage"]
        assert saved["observe:"] == "unchanged" and "observe:after" not in saved
    else:
        digest = hashlib.sha256(b"observe\0").hexdigest()
        folder = home / "state/red-k1"
        assert json.loads((folder / f"plugin-observe.@{digest}.json").read_bytes()) == "unchanged"
        assert not (folder / "plugin-observe.after.json").exists()
    offline = fixture(exe, home, (script, {}))
    assert offline["code"] == 1 and "requires a storage key" in offline["error"]
    return state, offline


def compare(red):
    with tempfile.TemporaryDirectory(prefix="rk-slots-", dir="/tmp") as folder:
        root = Path(folder).resolve()
        assert run(red, True, root / "rust") == run(BINARY, False, root / "port")
        for i, call in enumerate(INVALID):
            a = invalid(red, True, root / f"original{i}", call)
            b = invalid(BINARY, False, root / f"port{i}", call)
            assert a == b, call
    print(f"{len(KEYS)} Lua keys matched across restart, {len(INVALID)} live and offline rejections.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    compare(parser.parse_args().red.resolve())
