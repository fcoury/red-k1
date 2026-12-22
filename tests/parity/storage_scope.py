"""Read plugin state after switching the project root or the Agent provider."""

import argparse
import hashlib
import json
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from git_dashboard import git
from welcome import BINARY, Editor, OFFLINE

SCRIPT = r'''
local red = require("red")
local keys = red.json.decode(KEYS)
red.on("editor:ready", function(ctx) ctx.ui.message("OwnerReady") end)
red.command{name="ProbeSlots",run=function(ctx)
    local values = {}
    for _, key in ipairs(keys) do values[key] = ctx.storage.get(key) end
    ctx.storage.set("result", values)
    ctx.ui.message("SlotsRead")
end}
red.command{name="SeedSlots", args={tag="string"}, run=function(ctx,args)
    for _, key in ipairs(keys) do
        if args.tag == "scalar" then
            ctx.storage.set(key, 42)
        elseif not key:match("^claude%.") then
            ctx.storage.set(key, {tag=args.tag, slot=key})
        end
    end
    ctx.ui.message("SlotsWritten")
end}
'''
CASES = {
    "observe": ["transcript", "latest", "filters", "prompt_history", "general"],
    "agent": ["transcript", "prompt_history", "claude.transcript", "claude.prompt_history", "general"],
    "project_search": ["filters", "history_by_cwd", "general"],
    "session_restore": ["latest", "general"],
    "checkout": ["filters", "general"],
    "scalar": ["filters", "general"],
    "malformed": ["filters", "general"],
    "symlink": ["filters", "general"],
}


def steps(root, case):
    if case == "checkout":
        env = {"PATH": "/usr/bin:/bin", "HOME": str(root), "GIT_CONFIG_NOSYSTEM": "1"}
        git(root, env, "init", "-q", "-b", "main", "one")
        git(root / "one", env, "commit", "-qm", "empty", "--allow-empty")
        git(root / "one", env, "worktree", "add", "-q", "--detach", str(root / "two"))
        return [
            ("one/nested", "codex", "first"), ("one", "codex", None),
            ("two", "codex", "second"), ("one/nested", "codex", None), ("two/nested", "codex", None),
        ]
    if case in ("malformed", "symlink"):
        return [("one", "codex", "first"), ("one", "codex", None)]
    if case == "scalar":
        return [("one", "codex", "scalar"), ("one", "codex", None)]
    result = [("one", "codex", "first"), ("two", "codex", "second"), ("one", "codex", None)]
    if case == "agent":
        result += [("one", "claude", "third"), ("one", "codex", None), ("one", "claude", None)]
    return result


def arguments(name):
    # Load a local script under the configured identity. The agent plugin
    # needs disable_ai=false to register. Neither provider can be started.
    flags = []
    for option in OFFLINE:
        key, value = option.split("=", 1)
        if key == "disabled_plugins":
            value = json.dumps([item for item in json.loads(value) if item != name])
        elif key == "disable_ai" and name == "agent":
            value = "false"
        flags.append(f"{key}={value}")
    flags.extend(["agent.command=/usr/bin/false", "agent.claude_command=/usr/bin/false"])
    return [arg for flag in flags for arg in ("-c", flag)]


def run(exe, reference, root, case):
    name = "project_search" if case in ("checkout", "scalar", "malformed", "symlink") else case
    config = root / ("config/red" if reference else "config/red-k1")
    config.mkdir(parents=True)
    path = config / "custom.lua"
    keys = CASES[case]
    path.write_text(SCRIPT.replace("KEYS", json.dumps(json.dumps(keys))))
    (config / "config.toml").write_text(f'[plugins]\n{name}={json.dumps(str(path))}\n')
    env = dict(HOME=str(root), XDG_CONFIG_HOME=str(root / "config"), XDG_STATE_HOME=str(root / "state"),
               XDG_DATA_HOME=str(root / "data"), XDG_CACHE_HOME=str(root / "cache"))
    args = arguments(name)
    records = []
    if case in ("malformed", "symlink"):
        folder = config / "picker-filters"
        folder.mkdir()
        slot = folder / (hashlib.sha256(bytes(root / "one")).hexdigest() + "-content.json")
        if case == "symlink":
            keep = root / "original"
            keep.write_text('{"private":true}')
            slot.symlink_to(keep)
        else:
            slot.write_text('{"incomplete":')
    for folder, backend, seed in steps(root, case):
        work = root / folder
        work.mkdir(exist_ok=True)
        source = work / "ordinary.txt"
        source.write_text("untouched\n")
        ed = Editor(work, [*args, "-c", "agent.backend=" + backend, source], env, fresh=True, binary=exe)
        try:
            ed.sees("OwnerReady")
            ed.send(":ProbeSlots\r", frame=False)
            ed.sees("SlotsRead")
            if seed:
                ed.send(":SeedSlots tag=" + seed + "\r", frame=False)
                ed.sees("SlotsWritten")
            ed.quit()
        finally:
            ed.close()
        assert source.read_text() == "untouched\n"
        if reference:
            stored = json.loads((config / "preferences.json").read_bytes())["plugin_storage"]
            result = stored[name + ":result"]
        else:
            result = json.loads((root / f"state/red-k1/plugin-{name}.result.json").read_bytes())
        records.append(result)
    if case == "checkout":
        filters = {f.name: json.loads(f.read_bytes()) for f in (config / "picker-filters").glob("*-content.json")}
        assert filters == {
            hashlib.sha256(bytes(root / directory)).hexdigest() + "-content.json": {"tag": tag, "slot": "filters"}
            for directory, tag in [("one", "first"), ("two", "second")]
        }, filters
    if case == "symlink":
        assert keep.read_text() == '{"private":true}' and slot.is_symlink()
        assert records[0]["filters"] is None and records[1]["filters"] is None
        assert records[1]["general"]["tag"] == "first"
    if case == "malformed":
        assert records[0]["filters"] is None and records[1]["filters"]["tag"] == "first"
    if case == "agent":
        assert records[1]["transcript"] is None and records[3]["prompt_history"] is None
        assert records[4]["transcript"]["tag"] == "first"
        assert records[5]["transcript"]["tag"] == "third"
        assert records[4]["claude.prompt_history"] == records[5]["prompt_history"]
    return records


def compare(red, names, show):
    total = failed = 0
    for name in names:
        with tempfile.TemporaryDirectory(prefix="rk-scope-", dir="/tmp") as folder:
            root = Path(folder).resolve()
            before = run(red, True, root / "rust", name)
            after = run(BINARY, False, root / "port", name)
            for index, (a, b) in enumerate(zip(before, after, strict=True)):
                total += 1
                if a != b:
                    failed += 1
                if a != b or show:
                    print(name, index, "Rust", a, "K1", b)
    print(f"{total-failed}/{total} plugin storage records matched across launches.")
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    parser.add_argument("--show", action="store_true")
    args = parser.parse_args()
    compare(args.red.resolve(), args.cases or CASES, args.show)
