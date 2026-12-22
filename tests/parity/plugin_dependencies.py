"""Compare Lua activation, transitive reload and failure across three local plugins."""

import argparse
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lua_host import BINARY, difference, frame, settle, with_plugin

# Deliberately configure the consumer first. The callback transcript
# includes generation, editor:ready count, and visits in that generation.
NAMES = ["client", "core", "leaf"]
CODE = """
local red=require("red")
local ready, gen, visits = 0, 1, 0
red.on("editor:ready",function() ready=1 end)
red.lifecycle("state_export",function() return gen end)
red.lifecycle("state_import",function(ctx,n) gen=n+1 end)
red.command{name="RunNAME",run=function(ctx)
    visits=visits+1
    ctx.ui.message("NAME vOLD/"..gen.."/"..ready.."/"..visits)
end}
red.command{name="StopNAME",run=function(ctx) error("stop NAME") end}
"""


def meta(name, version="1.0.0", deps=None, **kw):
    if deps is None:
        deps = {"client": {"core": "^1.0.0"}, "core": {"leaf": "^1.0.0"}}.get(name, {})
    return json.dumps(dict(name=name, version=version, dependencies=deps, **kw))


CASES = {
    "invalid-version": [{"leaf": meta("leaf", "one")}, {"leaf": meta("leaf", "1.1.0")}],
    "invalid-req": [
        {"client": meta("client", deps={"core": "definitely-not-semver"})},
        {"client": meta("client")},
    ],
    "bare-caret": [
        {"leaf": meta("leaf", "2.0.0"), "core": meta("core", deps={"leaf": "1.0.0"})},
        {"core": meta("core", deps={"leaf": "2"})},
    ],
    "multi": [{"core": meta("core", deps={"xyz": "*", "aaa": "*", "zzz": "*"})}, {"core": meta("core")}],
    "self": [{"leaf": meta("leaf", deps={"leaf": "*"})}, {"leaf": meta("leaf")}],
    "hot-self": [{}, {"core": meta("core", deps={"core": "*"})}, {"core": meta("core")}],
    "toggle": [
        {},
        {"client": meta("client", deps={})},
        {"leaf.lua": "NEW"},
        {"client": meta("client")},
        {"leaf.lua": "MORE"},
    ],
    "client-fault": [{}, {"stop": "core"}, {"core.lua": "NEW"}],
    "unrelated": [{"client": meta("client", deps={})}, {"stop": "leaf"}, {"leaf.lua": "NEW"}],
    "prerelease": [
        {"leaf": meta("leaf", "1.0.0-beta.2"), "core": meta("core", deps={"leaf": ">=1.0.0-beta.1, <1.1.0"})},
        {"core": meta("core")},
        {"leaf": meta("leaf", "1.0.0")},
    ],
    "swapped": [
        {"leaf": meta("leaf", deps={"client": "^1"}), "client": meta("client", deps={})},
        {"client.lua": "NEW"},
    ],
    "broken-runtime": [{}, {"stop": "client"}, {"leaf.lua": "NEW"}],
    "live": [{}, {"leaf.lua": "NEW"}, {"core.lua": "NEW"}, {"client.lua": "NEW"}],
    "missing": [{"core": meta("core", deps={"absent": "^1"})}, {"core": meta("core")}],
    "version": [{"leaf": meta("leaf", "2.0.0")}, {"leaf": meta("leaf", "1.2.0")}],
    "future": [{}, {"leaf": meta("leaf", "2.0.0")}, {"leaf": meta("leaf", "1.2.0")}],
    "bad-source": [{}, {"leaf.lua": "bad"}, {"leaf.lua": "NEW"}],
    "cycle": [{"leaf": meta("leaf", deps={"core": "*"})}, {"leaf": meta("leaf")}],
    "hot-cycle": [{}, {"leaf": meta("leaf", deps={"core": "*"})}, {"leaf": meta("leaf")}],
    "version-rollback": [
        {},
        {"leaf": meta("leaf", "2.0.0"), "leaf.lua": "bad"},
        {"core.lua": "NEW"},
        {"leaf": meta("leaf"), "leaf.lua": "RESTORED"},
    ],
    "failed": [{}, {"stop": "leaf"}, {"leaf.lua": "NEW"}],
    "lazy": [{"leaf": meta("leaf", activation_events=["onCommand:Runleaf"])}, {"leaf": meta("leaf")}],
    "missed": [{"leaf.lua": "bad"}, {"leaf.lua": "NEW"}],
    "denied": [{"leaf": meta("leaf", red_api_version="^88.1")}, {"leaf": meta("leaf")}],
}


def run(exe, reference, home, name):
    expected = {}

    def change(ops):
        for key, text in ops.items():
            if key.endswith(".lua"):
                plugin = key[:-4]
                path = home / plugin / key
                script = CODE.replace("NAME", plugin).replace("OLD", text)
                text = "local value =" if text == "bad" else script
            else:
                path = home / key / "package.json"
            expected[path] = text
            path.write_text(text)

    def setup(work, config):
        settings = ["[plugins]"]
        for plugin in NAMES:
            directory = home / plugin
            directory.mkdir()
            filename = plugin + ".lua"
            settings.append(f"{plugin}={json.dumps(str(directory / filename))}")
            change({plugin: meta(plugin), filename: "OLD"})
        (config / "config.toml").write_text("\n".join(settings) + "\n")
        change(CASES[name][0])

    with with_plugin(exe, reference, home, "", setup=setup) as (ed, _):
        frames = []
        for i, step in enumerate(CASES[name]):
            if i and "stop" in step:
                ed.send(":Stop" + step["stop"] + "\r", frame=False)
                ed.sees("needs attention" if step["stop"] == "client" else "need attention")
                settle(ed, 0.18)
            elif i:
                change(step)
                # The old version can keep running through a rejection.
                # Wait beyond the poll interval before invoking any command.
                ed.pump_for(0.86)
            ed.send(":plugin-status\r", frame=False)
            ed.sees("Plugin status")
            settle(ed, 0.17)
            frames.append(frame(ed))
            ed.send("\x1b", frame=False)
            ed.wait(lambda: "Plugin status" not in ed.screen)
            for plugin in NAMES:
                ed.send(":Run" + plugin + "\r", frame=False)
                replies = (f"{plugin} v", f"! `Run{plugin}`", f'× unknown command "Run{plugin}"')
                ed.wait(lambda replies=replies: ed.lines[ed.rows].startswith(replies))
                settle(ed, 0.15)
                frames.append(frame(ed))
            for path, text in expected.items():
                assert path.read_text() == text, path.name
        return frames


def compare(red, cases):
    total = wrong = 0
    for name in cases:
        with tempfile.TemporaryDirectory(dir="/tmp", prefix="dp") as tmp:
            root = Path(tmp).resolve() / "dir"
            expected = run(red, True, root, name)
            root.rename(root.with_name("rust"))
            actual = run(BINARY, False, root, name)
            for index, (a, b) in enumerate(zip(expected, actual, strict=True)):
                total += 1
                if diff := difference(a, b):
                    print(name, index, diff)
                    wrong += 1
    print(f"{total - wrong}/{total} dependency screens, {len(cases)} histories.")
    if wrong:
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    args = parser.parse_args()
    compare(args.red.resolve(), args.cases or CASES)
