"""Exercise plugin command names, fallbacks, messages and explicit overrides in both editors."""

import argparse
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lua_host import BINARY, difference, frame, settle, with_plugin

ESC = "\x1b"
EXTRAS = ("PluginLoad", "RpcLoad", "PluginUnload", "Plugins", "help", "h")
ACTIONS = '''
local red = require("red")
red.command {name="Signal", run=function(ctx)
    ctx.ui.message("Plain message")
end}
red.command {name="Caution", run=function(ctx)
    ctx.ui.warn("Things changed")
end}
red.command {name="Again", run=function(ctx)
    ctx.ui.message("One")
    ctx.ui.warn("Two")
    ctx.ui.message("Three")
end}
red.command {name="Repaint", run=function(ctx)
    ctx.editor.refresh()
end}
'''
OVERRIDE = '''
red.command {name="NAME", run=function(ctx)
    ctx.storage.set("fired", "NAME")
    ctx.ui.message("Plugin ran NAME")
end}
'''
CASES = {
    "load": [":PluginLoad missing.lua\r", ESC],
    "rpc": [":RpcLoad missing-directory\r", ESC],
    "unload": [":PluginUnload missing\r", ESC],
    "summary": [":Plugins\r", ESC],
    "help": [":help\r", ESC, ":h\r", ESC, ":help no-such\r", ":h text\r", ":help!\r", ESC],
    "shortcuts": [":keys\r", ESC, ":keyboard-shortcuts\r", ESC, ":shortcuts\r", ESC],
    "case": [":plugins extra\r", ESC, ":PluginStatus\r", ESC, ":ListPlugins\r", ESC],
    "names": [":ViewLogs\r", ESC, ":PluginReload missing\r", ESC, ":PluginList\r", ESC],
    "message": [":Signal\r", ESC, "l", ":Caution\r", ESC, "h", ":Again\r", ESC],
    "unbound": [":Signal\r", "\r", "\\", '"', "=", "\x0b", ESC, "l"],
    "warning": [":Caution\r", "\r", "|", ESC, "h"],
    "prefix": [":Signal\r", " ", ESC, "g", ESC, "d", ESC, "l"],
    "counts": [":Caution\r", "2", ESC, "l", "0"],
    "mapped-enter": [":Signal\r", "\r", ESC],
    "refresh": [":Signal\r", ":Repaint\r", ESC],
    **{"override-" + key: [":" + key + "\r", ESC] for key in EXTRAS},
}


def run(exe, reference, root, name):
    source = ACTIONS
    override = name.removeprefix("override-") if name.startswith("override-") else None
    if override:
        source += OVERRIDE.replace("NAME", override)
    grids, calls = [], []
    env = {"RED_PLUGIN_CATALOG_URL": "file:///invalid-catalog"}
    settings = '[keys.normal]\nEnter="MoveRight"\n' if name == "mapped-enter" else ""
    with with_plugin(exe, reference, root, source, settings=settings, extra_env=env) as (ed, stored):
        for key in CASES[name]:
            ed.send(key, frame=False)
            settle(ed, 0.19)
            grids.append(frame(ed))
            if override and key.startswith(":") and f"Plugin ran {override}" in ed.screen:
                calls.append(stored("fired"))
        assert (root / "work/sample.txt").read_bytes() == b"untouched\n"
        if reference and override:
            assert calls == [override], (name, ed.screen)
    return grids, calls


def compare(red, names):
    count = replies = errors = 0
    for name in names:
        with tempfile.TemporaryDirectory(dir="/tmp", prefix="rk-commands-") as folder:
            root = Path(folder).resolve() / "home"
            wanted, expected = run(red, True, root, name)
            root.rename(root.with_name("red"))
            actual, calls = run(BINARY, False, root, name)
            if calls != expected:
                print(name, "commands", expected, calls)
                errors += 1
            replies += len(expected)
            for i, (a, b) in enumerate(zip(wanted, actual, strict=True)):
                count += 1
                if diff := difference(a, b):
                    print(name, i, diff)
                    errors += 1
    print(f"{count} plugin command screens, {replies} stored replies, {errors} differences.")
    if errors:
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    args = parser.parse_args()
    compare(args.red.resolve(), args.cases or CASES)
