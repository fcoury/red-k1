"""Check plugin author commands and every file they create in isolated homes."""

import argparse
import difflib
import json
import os
from pathlib import Path
import subprocess
import tempfile

BASE = Path(__file__).resolve().parents[2]
BINARY = Path(os.getenv("RED_K1_BINARY", BASE / "bin/red-k1")).resolve()
TEMPLATES = ("command", "picker", "edit", "debounce", "process", "model", "agent")
PACKAGE = "tools/quick-check"
PLUGIN = '''local red = require("red")
red.command {
    name="Observe", title="See the selected word", description="Show a test message.",
    aliases={"sample"}, category="Tools", args={word="string?"}, result="string",
    run=function(ctx,args)
        local text="Hello "..(args.word or "雪")
        ctx.ui.message(text)
        return text
    end,
}
red.on("cursor:moved",function() end)
'''
def repeated(name, count):
    return f'red.test("{name}",function(t) for i=1,{count} do t:run{{command="Example"}} end end)\n'


PHASES = {
    "testlimit": ("true", 'local red=require("red")\n' + repeated("at limit", 64)),
    "separate": ("true", 'local red=require("red")\n' + repeated("first", 63) + repeated("second", 63)),
    "afterstep": ("true", 'local red=require("red")\nred.test("after run",function(t)\n'
                  '  local result = t:run{command="Example"}\n  assert(result.result == false,"wrong example")\nend)'),
    "optional": ("ctx.color.blend('#ffffff','#121212')", ""),
    "tablecolor": ("ctx.color.blend({Rgb={r=12,g=20,b=50}}, '#ffffff', 0.5)", ""),
    "broken_test": ("true", "not valid lua -->"),
    "failing_load": ("true", 'error("test module loaded")'),
    "failing_test": ("true", 'local red=require("red")\nred.test("unused",function(t) error("wrong result") end)'),
}
CASES = {
    **{f"phase-{name}": [
        ["check", name + ".lua", "--json"],
        ["test", name + ".lua", "--json"],
        ["try", name + ".lua", "Example", "--json"],
    ] for name in PHASES},
    "check": [["check", "observe.lua"], ["check", "observe.lua", "--json"]],
    "check-builtin": [["check", "@theme_browser"], ["check", "@buffer_picker", "--json"]],
    "test": [["test", "observe.lua"], ["test", "observe.lua", "--json"]],
    "test-builtin": [["test", "@fidget"], ["test", "@theme_browser", "--json"]],
    "try": [["try", "observe.lua", "Observe"], ["try", "observe.lua", "Observe", "--json"]],
    "args": [["try", "observe.lua", "Observe", "word=one", "--json"],
             ["try", "observe.lua", "Observe", "--args", '{"word":"π🌊"}', "--json"]],
    "fixture": [["try", "observe.lua", "Observe", "--fixture", "sample.json", "--json"]],
    "result-error": [["try", "observe.lua", "Absent", "--json"]],
    "bad-args": [["try", "observe.lua", "Observe", "--args", '{"word":42}', "--json"]],
    "bad-file": [["check", "broken.lua"], ["check", "broken.lua", "--json"]],
    "absent": [["check", "absent.lua", "--json"], ["check", "@absent", "--json"]],
    "examples": [["example"], ["example", "@theme_browser"], ["example", "@fidget", "--test"]],
    "example-absent": [["example", "absent"], ["example", "@absent"]],
    "modules": [["example", "@git/commit"], ["example", "@git/commit.lua"], ["example", "@git/missing"]],
    "api": [["api", "list"], ["api", "list", "--json"]],
    "events": [["api", "events"], ["api", "events", "search", "--json"]],
    "search": [["api", "search", "buffer"], ["api", "search", "color", "--json"]],
    "describe": [["api", "describe", "editor.info"], ["api", "describe", "red.ui.pick", "--json"]],
    "api-example": [["api", "describe", "ui.open_picker", "--example", "--json"]],
    "alias": [["api", "--json", "describe", "GetBufferText"], ["api", "describe", "ctx.ui.message"]],
    "api-absent": [["api", "describe", "editor.no_such_name", "--json"]],
    "sdk": [["sdk", "print"], ["sdk", "export", "out"], ["sdk", "export", "out"]],
    "sdk-path": [["sdk", "path"], ["sdk", "path"]],
    "guide": [["skill", "show", item] for item in ("author", "port", "use")],
    "exists": [["new", "exists", "--json"]],
    "invalid-name": [["new", name, "--json"] for name in ("bad name", "Caps", "x" * 65, ".dot", "x.2")],
    "valid-name": [["new", name, "--json"] for name in ("two_words", "foo--bar", "x" * 64)],
    "command-errors": [
        ["try", "observe.lua", "Observe", "word=one", "word=two", "--json"],
        ["try", "observe.lua", "Observe", "word", "--json"],
        ["try", "observe.lua", "Observe", "times=2", "--json"],
        ["try", "observe.lua", "Observe", "--args", '{"word":null}', "--json"],
        ["try", "observe.lua", "Observe", "--args", "[]", "--json"],
    ],
    "typed": [
        ["try", "typed.lua", "Use", "n=4", "x=y", "--json"],
        ["try", "typed.lua", "Use", "--args", '{"n":5,"ok":true,"obj":{},"list":[1]}', "--json"],
        ["try", "typed.lua", "Use", "n=x", "--json"],
        ["try", "typed.lua", "Use", "n=1.5", "--json"],
        ["try", "typed.lua", "Use", "n=1", "ok=false", "--json"],
        ["try", "typed.lua", "Use", "--args", '{"n":1,"list":{}}', "--json"],
        ["try", "typed.lua", "Use", "--args", '{"n":1,"obj":[]}', "--json"],
        ["try", "typed.lua", "Use", "--json"],
    ],
    "bare": [["check", "bare.lua", "--json"], ["try", "bare.lua", "Bare", "extra", "--json"]],
    "syntax": [["check", "broken.lua", "--json"], ["check", "runtime.lua", "--json"]],
    "missing": [["check", "empty", "--json"], ["example", "@bad.name"], ["check", "@bad.name", "--json"]],
    "status": [["skill", "status", "--dir", "tools"], ["skill", "status", "--dir", "tools", "--json"]],
    "json-flag": [["example", "--json"], ["example", "command", "--json"], ["skill", "show", "use", "--json"],
                  ["sdk", "path", "--json"], ["sdk", "export", "--json"], ["sdk", "export", "out", "--json"],
                  ["check", "observe.lua", "--json", "--json"], ["test", "--json", "--json"],
                  ["api", "list", "--json", "--json"], ["new", "rejected", "--json", "--json"]],

    "bad-template": [["new", "tried", "--template", "missing", "--json"]],
}
# Compare every documented example, including its source location. The
# separate list and events checks establish the catalog against Rust Red.
SYMBOLS = json.loads((BASE / "runtime/api.json").read_text())
EVENTS = json.loads((BASE / "runtime/events.json").read_text())
CASES["api-symbols"] = [["api", "describe", row["symbol"], "--example", "--json"] for row in SYMBOLS]
CASES["api-events"] = [["api", "describe", event, "--json"] for event in EVENTS]
for key in TEMPLATES:
    CASES["example-" + key] = [["example", key], ["example", key, "--test"]]
    CASES["new-" + key] = [
        ["new", PACKAGE, "--template", key, "--json"],
        ["check", PACKAGE, "--json"],
        ["test", PACKAGE, "--json"],
    ]


def snapshot(root, config):
    result = {}
    for folder, prefix in [(root / "work", ""), (config, "config/")]:
        if folder.exists():
            for p in sorted(folder.rglob("*")):
                if p.is_file():
                    result[prefix + str(p.relative_to(folder))] = p.read_bytes()
    return result


def run(exe, root, reference, steps):
    work = root / "work"
    (work / "exists").mkdir(parents=True)
    (work / "exists" / "keep").write_bytes(b"keep me\n")
    (work / "empty").mkdir()
    (work / "observe.lua").write_text(PLUGIN)
    (work / "bare.lua").write_text('local red=require("red")\nred.command { name="Bare",run=function() end }\n')
    (work / "typed.lua").write_text(
        'local red=require("red")\nred.command {name="Use",result="object",'
        'args={n="integer",ok="boolean?",obj="object?",list="array?"},run=function(ctx,args) return args end}\n'
    )
    for name, (expression, test) in PHASES.items():
        (work / (name + ".lua")).write_text(
            'local red=require("red")\n'
            'red.command {name="Example",run=function(ctx)\n'
            f'    return {expression}\n'
            'end}\n'
        )
        if test:
            directory = work / name / "tests"
            directory.mkdir(parents=True)
            (directory / "case.lua").write_text(test + "\n")
    (work / "runtime.lua").write_text('local red=require("red")\nerror("local test")\n')
    (work / "broken.lua").write_text('local red = require("red")\nred.command { name = end }\n')
    (work / "sample.json").write_text(json.dumps({"buffers": [{"name": "sample.txt", "text": "untouched\n"}]}))
    config = root / "config" / ("red" if reference else "red-k1")
    env = dict(HOME=str(root), XDG_CONFIG_HOME=str(config.parent), XDG_DATA_HOME=str(root / "data"),
               XDG_STATE_HOME=str(root / "state"), XDG_CACHE_HOME=str(root / "cache"), PATH="/usr/bin:/bin")

    def normalize(data):
        return data.replace(str(config).encode(), b"<config>").replace(str(root).encode(), b"<home>")

    results = []
    for step in steps:
        proc = subprocess.run([exe, "plugin", *step], cwd=work, env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=20)
        files = snapshot(root, config)
        assert files["exists/keep"] == b"keep me\n"
        stdout = normalize(proc.stdout)
        # Suggested commands must invoke the editor installed by this build.
        if reference and step[0] in ("new", "skill"):
            stdout = stdout.replace(b"red plugin ", b"red-k1 plugin ")
        stderr = normalize(proc.stderr)
        if reference:
            stderr = stderr.replace(b"Usage: red plugin ", b"Usage: red-k1 plugin ")
        results.append((proc.returncode, stdout, stderr, files))
    return results


def compare(red, cases, show):
    passed = total = 0
    for name in cases:
        steps = CASES[name]
        with tempfile.TemporaryDirectory(dir="/tmp", prefix="rk-author-") as tmp:
            root = Path(tmp).resolve() / "home"
            expected = run(red, root, True, steps)
            root.rename(root.with_name("rust"))
            actual = run(BINARY, root, False, steps)
            for i, (a, b) in enumerate(zip(expected, actual, strict=True)):
                total += 1
                if a == b:
                    passed += 1
                    continue
                print(name, i, " ".join(steps[i]), "exit", a[0], b[0])
                for stream, x, y in zip(("stdout", "stderr"), a[1:3], b[1:3]):
                    if x == y:
                        continue
                    at = next((j for j, (left, right) in enumerate(zip(x, y)) if left != right), min(len(x), len(y)))
                    print(stream, "byte", at, "Red", x[at:at+82], "K1", y[at:at+82])
                    if show:
                        print("\n".join(difflib.unified_diff(x.decode().splitlines(), y.decode().splitlines(), n=1)))
                for path in sorted(a[3].keys() | b[3].keys()):
                    left, right = a[3].get(path), b[3].get(path)
                    if left != right:
                        print("file", path, len(left or b""), len(right or b""))
                        if show:
                            print("\n".join(difflib.unified_diff((left or b"").decode().splitlines(),
                                                                (right or b"").decode().splitlines(), n=1)))
    print(f"{passed}/{total} plugin author replies, exit codes and file snapshots matched.")
    if passed != total:
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    parser.add_argument("--show", action="store_true")
    args = parser.parse_args()
    compare(args.red.resolve(), args.cases or CASES, args.show)
