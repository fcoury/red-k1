"""Compare exactly which settings reach Lua during startup and later commands."""

import argparse
import json
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lua_host import BINARY, difference, frame, settle, with_plugin
from lua_timers import run as fixture
from terminal_test import Editor
from welcome import OFFLINE

PUBLIC = {
    "theme", "plugins", "plugin_config", "log_file", "mouse_scroll_lines", "scrolloff",
    "relative_line_numbers", "diagnostics", "show_diagnostics", "startup_file_count",
    "startup_session_resumed", "cwd", "executable", "keys",
}
PRIVATE = ["", "plugin_permissions", "lsp", "formatting", "editing_model", "agent",
           "copilot", "disabled_plugins", "k1_file_tree", "unknown"]
CASES = {
    "defaults": "",
    "synthetic": '[plugin_permissions.fake]\nprocess=["must-never-run"]\ninherit_env=["EXAMPLE"]',
    "plugin": '[plugin_config.git]\ncommit_context="test"\n[plugin_config.observe]\nlabel="砂"',
    "custom": 'scrolloff=14\nmouse_scroll_lines=9\nshow_diagnostics=false',
    "explicit": 'log_file="trace.log"\n[diagnostics]\ngutter_signs=false',
    "no-files": "splash=false",
    "multiple": "",
    "split": "",
    "helix": "",
    "keymap": '[keys.normal]\nX={PluginCommand="ProbeConfig"}',
    "relative": "relative_line_numbers=false",
    "absolute": "relative_line_numbers=true",
    "theme": "",
    "preview": "",
}
SCRIPT = r'''
local red = require("red")
local start = red.array()
local function note(ctx, event, id)
    table.insert(start, {id=id, value=event.value})
end
red.configure("cwd", note)
red.configure("plugin_permissions", note)
red.configure(note)
red.command{name="SaveLight", run=function(ctx) ctx.ui.set_theme("red-light.json") end}
red.command{name="Preview", run=function(ctx) ctx.ui.preview_theme("red-light.json") end}
red.command{name="ProbeConfig", run=function(ctx)
    local read = ctx.config.get
    local keyed = {}
    for _, key in ipairs({FIELDS}) do keyed[key] = read(key) end
    local report = {start=start, bulk=ctx.config.read(), keyed=keyed}
    ctx.storage.set("data",report)
    ctx.ui.message("Settings read")
end}
'''.replace("FIELDS", ",".join(map(json.dumps, sorted(PUBLIC) + PRIVATE + ["file_workspace"])))


def check(values, exe, cwd, log, count, resumed=False):
    assert set(values) == PUBLIC, set(values) ^ PUBLIC
    assert values["startup_file_count"] == count, values["startup_file_count"]
    assert values["startup_session_resumed"] is resumed
    assert values["cwd"] == str(cwd), values["cwd"]
    assert values["executable"] == str(exe.resolve()), values["executable"]
    assert values["log_file"] == str(log), values["log_file"]
    # Installation-specific paths must point to the actual editor and log.
    values["executable"] = "<editor>"
    values["log_file"] = "<log>"


def live(exe, reference, home, name):
    def prepare(work, cfg):
        (work / "second.txt").write_text("second\n")
        # Use a common path so the two plugin maps can be compared directly.
        script = cfg / "observe.lua"
        script.rename(home / "observe.lua")
        path = cfg / "config.toml"
        path.write_text(path.read_text().replace(str(script), str(home / "observe.lua")))

    files = {"no-files": [], "multiple": ["sample.txt", "second.txt"]}.get(name)
    options = []
    if name == "helix":
        options.append("editing_model=helix")
    log = home / ("config/red" if reference else "config/red-k1") / ("trace.log" if name == "explicit" else "red.log")
    steps = {"split": [":vs second.txt\r"], "multiple": [":bn\r"],
             "relative": [":set rnu\r"], "absolute": [":set nornu\r"],
             "theme": [":SaveLight\r"], "preview": [":Preview\r"]}.get(name, [":e second.txt\r"])
    with with_plugin(exe, reference, home, SCRIPT, files=files, options=options, setup=prepare,
                     settings=CASES[name]) as (ed, recorded):
        for keys in steps:
            ed.send(keys, frame=False)
            settle(ed, 0.17)
        ed.send("X" if name == "keymap" else ":ProbeConfig\r", frame=False)
        ed.sees("Settings read")
        settle(ed, 0.12)
        data = recorded("data")
        values = data["bulk"]["value"]
        keyed = data["keyed"]
        assert all(keyed[k] is None for k in PRIVATE)
        assert {k: keyed[k] for k in PUBLIC} == values
        startup = data["start"]
        # The bundled symbol picker registers the first config listener.
        assert [item["id"] for item in startup] == [2, 3, 4], startup[:2]
        assert startup[0]["value"] == str(home / "work")
        assert startup[1]["value"] is None
        if name in ("relative", "absolute"):
            assert values["relative_line_numbers"] == (name == "relative")
        if name in ("theme", "preview"):
            assert values["theme"] == ("red-light.json" if name == "theme" else "red.json")
        for record in [startup[2]["value"], values]:
            check(record, exe, home / "work", log, len(files) if files is not None else 1)
        for path in ("log_file", "executable"):
            keyed[path] = values[path]
        assert log.is_file()
        return frame(ed), data


def offline(exe, root, buffers):
    source = '''local red=require("red")
red.command{name="Begin", run=function(ctx) return ctx.config.get() end}'''
    result = fixture(exe, root, (source, {"buffers": buffers}))
    values = result["result"]
    workspace = Path(values["cwd"])
    assert workspace.is_absolute() and workspace != root
    check(values, exe, workspace, "red.log", 0)
    values["cwd"] = "<fixture workspace>"
    return result


def restart(exe, reference, home, explicit):
    work = home / "work"
    work.mkdir(parents=True)
    cfg = home / ("config/red" if reference else "config/red-k1")
    cfg.mkdir(parents=True)
    script = home / "observe.lua"
    script.write_text('''local red=require("red")
red.configure(function(ctx, event)
    ctx.storage.set("launch", event.value)
    ctx.ui.message("Configured")
end)
''')
    (cfg / "config.toml").write_text(f'splash=false\n[plugins]\nobserve={json.dumps(str(script))}\n')
    source = work / "sample.txt"
    source.write_text("restored sample\n")
    env = dict(HOME=str(home), XDG_CONFIG_HOME=str(home / "config"), XDG_STATE_HOME=str(home / "state"),
               XDG_DATA_HOME=str(home / "data"), XDG_CACHE_HOME=str(home / "cache"))
    args = [arg for option in OFFLINE for arg in ("-c", option)]
    records = []
    for resumed in (False, True):
        ed = Editor(work, [*args, *(["--resume"] if resumed and explicit else [])], env, fresh=True, binary=exe)
        try:
            ed.sees("Configured")
            if not resumed:
                ed.send(":e sample.txt\r", frame=False)
                settle(ed, 0.14)
            ed.quit()
        finally:
            ed.close()
        if reference:
            record = json.loads((cfg / "preferences.json").read_bytes())["plugin_storage"]["observe:launch"]
        else:
            record = json.loads((home / "state/red-k1/plugin-observe.launch.json").read_bytes())
        check(record, exe, work, cfg / "red.log", 0, resumed)
        records.append(record)
    assert source.read_bytes() == b"restored sample\n"
    return records


def compare(red, names):
    for name in names:
        with tempfile.TemporaryDirectory(prefix="rk-config-", dir="/tmp") as tmp:
            root = Path(tmp).resolve()
            home = root / "home"
            expected = live(red, True, home, name)
            home.rename(root / "previous")
            actual = live(BINARY, False, home, name)
            assert expected[1] == actual[1], (name, [k for k in expected[1] if actual[1].get(k) != expected[1][k]])
            assert expected[0] == actual[0], (name, difference(expected[0], actual[0]))
    with tempfile.TemporaryDirectory(prefix="rk-config-", dir="/tmp") as tmp:
        root = Path(tmp).resolve()
        for buffers in ([], [{"name": "file.txt", "text": "one"}]):
            assert offline(red, root, buffers) == offline(BINARY, root, buffers)
    for explicit in (False, True):
        with tempfile.TemporaryDirectory(prefix="rk-config-", dir="/tmp") as tmp:
            home = Path(tmp).resolve() / "home"
            expected = restart(red, True, home, explicit)
            home.rename(home.with_name("previous"))
            assert restart(BINARY, False, home, explicit) == expected
    print(f"{len(names)} settings histories with matching replies and screens, 2 offline and 2 restore trials.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    args = parser.parse_args()
    compare(args.red.resolve(), args.cases or CASES)
