"""Compare the Git status requests made by a live Lua plugin in disposable checkouts."""

import argparse
import json
import os
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from git_dashboard import SOURCE, git, prepare, settle
from terminal_views import difference, grid, styled_cells
from welcome import BINARY, first_launch

PLUGIN = """
local red = require("red")
local directory = TARGET
local pending
local function record(key, result)
    red.storage.set(key, result)
    red.ui.message(key .. " ready")
end

red.command {name="ChangesRead", run=function()
    local data, err = red.workspace.git_status(directory)
    record("read", data or err)
end}

red.command {name="ChangesAfterEdit", run=function()
    record("edited", red.workspace.git_status(directory))
end}

red.command {name="ChangesSummary", run=function()
    local data = red.workspace.git_status(directory)
    local list = data.statuses
    local keys = 0
    for _, _ in pairs(data.status_index) do keys = keys + 1 end
    record("summary", {count=#list, first=list[1].path, last=list[#list].path, keys=keys,
                       sample=data.status_index[data.root.."/part-0500.txt"]})
end}

red.command {name="ChangesStart", run=function()
    pending = red.workspace.git_status(directory, function(data, id)
        assert(id == pending, "status callback ID changed")
        record("first", data)
    end)
    assert(type(pending) == "number")
    red.ui.message("request running")
end}

red.command {name="ChangesSecond", run=function()
    local second
    second = red.workspace.git_status(directory, function(data, id)
        assert(id == second and id ~= pending, "second request reused the first ID")
        record("second", data)
    end)
end}

red.command {name="ChangesCancel", run=function()
    red.workspace.cancel_git_status(pending)
    red.workspace.cancel_git_status(pending)
    red.ui.message("request cancelled")
end}

local attempt = 0
red.command {name="ChangesLatest", run=function()
    attempt = attempt + 1
    local key = attempt == 1 and "first" or "second"
    red.tasks.latest("status", function(ctx)
        local status = ctx.workspace.git_status(directory)
        record(key, status)
    end)
end}

red.command {name="ChangesRepeat", run=function()
    local first = red.workspace.git_status(directory)
    local second = red.workspace.git_status(directory)
    record("repeat", { first=first, second=second })
end}
"""

GATE = r"""#!/bin/sh
case " $* " in
  *" status --porcelain=v1 -z --ignored=matching --untracked-files=normal "*)
    d="$HOME/.git"
    test "$GIT_OPTIONAL_LOCKS" = 0 || exit 80
    echo $$ >> "$d/requests"
    if test -e "$d/fail"; then
        echo 'fixture cannot read index  ' >&2
        exit 2
    fi
    if test -e "$d/hold" && mkdir "$d/first" 2>/dev/null; then
        echo $$ > "$d/first/pid"
        for _ in $(seq 1 400); do
            if test -e "$d/release"; then
                printf ' M delayed.rs\0'
                exit 0
            fi
            sleep 0.025
        done
        exit 81
    fi
  ;;
esac
exec /usr/bin/git "$@"
"""

CASES = {
    "outside": ".",
    "empty": ".",
    "listing": "sample.rs",
    "nested": "repo/src/read.rs",
    "clean": "repo",
    "large": "repo",
    "retarget": "shortcut",
    "linked": "linked",
    "directory": "more",
    "deleted": "zapped.txt",
    "symlink": "shortcut",
    "error": ".",
    "cancel": ".",
    "overlap": ".",
    "latest": ".",
    "repeat": ".",
    "mutation": ".",
    "many": ".",
}


def setup(root, env, reference, name):
    prepare(root, env, name)
    cfg = root / ("config/red" if reference else "config/red-k1")
    cfg.mkdir(parents=True)
    for folder in ("state", "data", "cache"):
        (root / folder).mkdir(exist_ok=True)
        (root / folder / "fixture").touch()
    plugin = cfg / "changes.lua"
    plugin.write_text(PLUGIN.replace("TARGET", json.dumps(CASES[name])))
    (cfg / "config.toml").write_text(f"[plugins]\nchanges={json.dumps(str(plugin))}\n")
    if name == "outside":
        return
    control = root / ".git"
    with (control / "info/exclude").open("a") as out:
        out.write("*.log\n")
    (root / "cached.log").write_text("cached\n")
    (root / "kept").mkdir()
    (root / "kept/error.log").touch()
    if name == "listing":
        git(root, env, "mv", "notes.md", "new notes.md")
        (root / "kept/雪.rs").write_text("added\n")
        git(root, env, "add", "kept/雪.rs")
        (root / "kept/new.rs").touch()
        (root / "added").touch()
        git(root, env, "add", "added")
        (root / "added").unlink()
    if name in ("nested", "symlink", "retarget", "clean", "large"):
        repo = root / "repo"
        (repo / "src").mkdir(parents=True)
        git(repo, env, "init", "-q", "-b", "nested")
        if name == "clean":
            (repo / "clean.txt").write_text("tracked")
            git(repo, env, "add", "clean.txt")
            git(repo, env, "commit", "-qm", "Clean tree")
        elif name == "large":
            for i in range(1200):
                (repo / f"part-{i:04}.txt").touch()
        else:
            (repo / "src/read.rs").write_text("fn inspect() {}\n")
        if name in ("symlink", "retarget"):
            (root / "shortcut").symlink_to(repo, target_is_directory=True)
    if name == "linked":
        git(root, env, "worktree", "add", "-q", "--detach", "linked")
        (root / "linked/sample.rs").write_text("fn linked() {}\n")
    if name == "many":
        for i in range(520):
            (root / "more" / f"{i}.rs").touch()
    if name in ("cancel", "overlap", "latest"):
        (control / "hold").touch()
    if name == "error":
        (control / "fail").touch()
    wrapper = control / "git"
    wrapper.write_text(GATE)
    wrapper.chmod(0o700)
    env["PATH"] = f"{control}:{env['PATH']}"


def gone(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return True
    return False


def run(exe, reference, name, home):
    frames, answers = [], []
    with first_launch(
        exe, reference, name="sample.rs", content=SOURCE, expect_welcome=False, home=home,
        prepare=lambda root, env: setup(root, env, reference, name),
    ) as (ed, cfg):
        root = cfg.parents[1]
        control = root / ".git"
        ed.sees("fn main()")
        settle(ed, 0.15)
        initial = None if name == "outside" else git(root, ed.env, "ls-files", "--stage", "-z")

        def saved(key):
            if reference:
                path = cfg / "preferences.json"
                if path.is_file():
                    return json.loads(path.read_bytes()).get("plugin_storage", {}).get("changes:" + key)
            else:
                path = root / f"state/red-k1/plugin-changes.{key}.json"
                if path.is_file():
                    return json.loads(path.read_bytes())
            return None

        def command(action, expected):
            if action:
                ed.send(f":Changes{action}\r", frame=False)
            ed.sees(expected)
            settle(ed, 0.08)
            frames.append((*grid(ed), styled_cells(ed)))

        def answer(action, key):
            command(action, key + " ready")
            ed.wait(lambda: saved(key) is not None)
            data = saved(key)
            answers.append(data)
            return data

        if name in ("cancel", "overlap", "latest"):
            if name == "latest":
                ed.send(":ChangesLatest\r", frame=False)
            else:
                command("Start", "request running")
            first = control / "first/pid"
            ed.wait(first.is_file)
            pid = int(first.read_text())
            if name == "cancel":
                command("Cancel", "request cancelled")
                ed.wait(lambda: gone(pid))
            data = answer("Latest" if name == "latest" else "Second", "second")
            if name == "latest":
                ed.wait(lambda: gone(pid), timeout=1.0)
            assert data["root"] == str(root) and saved("first") is None, data
            (control / "release").touch()
            if name == "overlap":
                delayed = answer("", "first")
                assert delayed["statuses"][0]["path"] == "delayed.rs", delayed
            else:
                settle(ed, 0.15)
                assert saved("first") is None
        elif name == "large":
            summary = answer("Summary", "summary")
            assert summary == dict(count=1200, keys=1200, first="part-0000.txt", last="part-1199.txt", sample="untracked")
        elif name in ("repeat", "many"):
            pair = answer("Repeat", "repeat")
            assert pair["first"] == pair["second"], pair
        else:
            data = answer("Read", "read")
            assert set(data) == {"root", "error", "statuses", "status_index"}, data
            if name == "outside":
                assert data == dict(root=None, statuses=[], status_index={}, error=None), data
            elif name == "error":
                assert data["error"] == "fixture cannot read index" and not data["statuses"], data
            else:
                expected = "repo" if name in ("nested", "symlink", "retarget", "clean") else "linked" if name == "linked" else ""
                assert data["root"] == str(root / expected) and data["error"] is None, data
            if name == "clean":
                assert data["statuses"] == [] and data["status_index"] == {}
            if name == "retarget":
                other = root / "other"
                other.mkdir()
                git(other, ed.env, "init", "-q", "-b", "next")
                (other / "next.txt").touch()
                (root / "shortcut").unlink()
                (root / "shortcut").symlink_to(other, target_is_directory=True)
                second = answer("AfterEdit", "edited")
                assert second["root"] == str(other) and second["status_index"] == {str(other / "next.txt"): "untracked"}
            if name == "listing":
                index = data["status_index"]
                assert index[str(root / "kept")] == "untracked"
                assert index[str(root / "added")] == "conflict"
                assert index[str(root / "new notes.md")] == "renamed"
            if name == "mutation":
                (root / "ignored.log").touch()
                (root / "before.txt").touch()
                edit = answer("AfterEdit", "edited")
                assert edit["status_index"][str(root / "ignored.log")] == "ignored"
                assert edit["status_index"][str(root / "before.txt")] == "untracked"
        if initial is not None:
            assert git(root, ed.env, "ls-files", "--stage", "-z") == initial
            count = len((control / "requests").read_text().splitlines())
            if name in ("many", "cancel", "overlap", "latest", "mutation", "retarget"):
                assert count == 2, (name, count)
            elif name != "repeat":
                assert count == 1, (name, count)
            print(name, "Git processes", count)
    return frames, answers


def compare(red, cases):
    screens = replies = 0
    for case in cases:
        with tempfile.TemporaryDirectory(prefix="rk-git-", dir="/tmp") as tmp:
            home = Path(tmp) / "project"
            before, expected = run(red, True, case, home)
            home.rename(home.with_name("reference"))
            after, actual = run(BINARY, False, case, home)
            assert expected == actual, (case, expected, actual)
            replies += len(actual)
            for old, new in zip(before, after, strict=True):
                assert not (diff := difference(old, new)), (case, diff)
                screens += 1
    print(f"{screens} styled Git status screens, {replies} matching Lua responses.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    args = parser.parse_args()
    compare(args.red.resolve(), args.cases or CASES)
