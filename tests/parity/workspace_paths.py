"""Compare search ranks, ancestor rows and scalar match ranges through the Lua API."""

import argparse
import json
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from git_dashboard import git, settle
from terminal_views import difference, grid, styled_cells
from welcome import BINARY, first_launch

CASES = {
    "prefix": ("read", False),
    "exact": ("readme.md", False),
    "case": ("ReadMe", False),
    "unicode": ("世界", False),
    "range": ("AB", False),
    "spaced": ("src\tlib", False),
    "ancestor": ("nested package", False),
    "folder": ("doc", True),
    "partial": ("ma.rs", False),
    "only-path": ("deep/inner", False),
    "hidden": (".hidden", False),
    "ignored": ("omit", False),
    "metadata": (".git/", False),
    "empty": (" \u2003", False),
    "missing": ("some", False),
    "literal": ("[1]", False),
    "broken": ("broken", False),
    "alias": ("alias", False),
    "limit": ("batch", False),
    "long": ("suffix", False),
    "refresh": ("read", False),
    "cross": ("read", False),
    "resave": ("read", False),
    "create": ("read", False),
    "ignore-save": ("read", False),
    "unwatch": ("read", False),
    "retry": ("read", False),
    "folder-root": ("read", False),
    "link-root": ("read", False),
    "joined": ("🌟A B", False),
    "boundary": ("waves", False),
    "split": ("src\u2003lib", False),
    "parent-ignore": ("secret", False),
    "nested-ignore": ("secret", False),
    "deep": ("match", False),
}

PLUGIN = """
local red = require("red")
local path, query, directories = PATH, QUERY, DIRECTORIES
local function search(label, root)
    local result, err = red.workspace.search_paths(root, query, directories)
    assert(result and not err)
    red.storage.set(label, result)
    local stored = red.storage.get(label)
    assert(stored and stored.total == result.total and #stored.expanded == #result.expanded)
    red.ui.message(label .. " ready")
end
red.command {name="FirstSearch", run=function() search("first", path) end}
red.command {name="CachedSearch", run=function() search("cached", path) end}
red.command {name="OtherSearch", run=function() search("other", "other") end}
red.command {name="UnwatchSearch", run=function()
    red.workspace.watch(path, 79, false, 2000)
    red.workspace.unwatch(79)
    search("unwatch", path)
end}
red.command {name="NewSearch", run=function()
    red.workspace.invalidate_paths(path)
    search("new", path)
end}
"""


def setup(root, env, case, reference):
    repo = root / "repo"
    repo.mkdir()
    git(repo, env, "init", "-q", "-b", "main")
    (repo / ".gitignore").write_text("omit/\n*.tmp\n")
    (repo / ".ignore").write_text("*.exclude\n")
    names = [
        "README.md", "read.py", "Reader.rs", "deep/.hidden-a", "deep/inner/child.txt",
        "deep/inner/README.md", "deep/Versions/[1].txt", "src/lib.rs", "src/main.rs",
        "src/more/library.rs", "docs/ReadMe.md", "docs/reading/first", "documentation.md",
        "nested/pkg/package", "nested/package/src/lib.rs", "nested/package/README.md",
        "emoji/🌊世界.txt", "🙂/世界/🌊.md", "🌟A❄B.txt", "src/éA👩‍💻B.md", ".bare/secret.txt",
        "omit/nothing", "omit.tmp", "omit.exclude", "long/" + "x" * 71 + "suffix.txt",
    ]
    for name in names:
        file = repo / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text("keep\n")
    if case == "boundary":
        (repo / ("x" * 62 + "waves")).touch()
    if case == "deep":
        directory = repo.joinpath(*("child" for _ in range(80)))
        directory.mkdir(parents=True)
        (directory / "match").touch()
    if case in ("parent-ignore", "nested-ignore"):
        (repo / "docs/secret.md").touch()
        (repo / "docs/secret.rs").touch()
        (repo / ".ignore").write_text("docs/secret.rs\n")
        (repo / "docs/.gitignore").write_text("secret.md\n!secret.rs\n")
        (repo / "docs/.ignore").write_text("!secret.md\n")
    if case == "limit":
        for i in range(75):
            (repo / f"batch-{i:02}.md").touch()
    if case == "cross":
        (root / "other").mkdir()
        (root / "other/read.rc").touch()
    (repo / "alias").symlink_to("docs", target_is_directory=True)
    (repo / "alias.txt").symlink_to("README.md")
    (repo / "broken").symlink_to("absent")
    (repo / "deep/back").symlink_to("..", target_is_directory=True)
    query, only = CASES[case]
    path = {
        "missing": "absent", "retry": "absent", "folder-root": "./repo/", "link-root": "repo/alias",
        "parent-ignore": "repo/docs",
    }.get(case, "repo")
    folder = root / ("config/red" if reference else "config/red-k1")
    folder.mkdir(parents=True)
    script = folder / "paths.lua"
    script.write_text(PLUGIN.replace("PATH", json.dumps(path))
                      .replace("QUERY", json.dumps(query, ensure_ascii=False)).replace("DIRECTORIES", json.dumps(only)))
    (folder / "config.toml").write_text(f"[plugins]\npaths={json.dumps(str(script))}\n")


def run(binary, reference, case, home):
    results, screens = [], []
    with first_launch(
        binary, reference, home=home, expect_welcome=False,
        prepare=lambda root, env: setup(root, env, case, reference)
    ) as (ed, cfg):
        ed.sees("untouched")
        settle(ed, 0.25)

        def search(command):
            ed.send(f":{command.title()}Search\r", frame=False)
            ed.sees(f"{command} ready")
            settle(ed, 0.12)
            if reference:
                storage = json.loads((cfg / "preferences.json").read_bytes())["plugin_storage"]
                result = storage[f"paths:{command}"]
            else:
                result = json.loads((home / f"state/red-k1/plugin-paths.{command}.json").read_bytes())
            results.append(result)
            screens.append((*grid(ed), styled_cells(ed)))
            return result

        first = search("first")
        assert first["query"] == CASES[case][0] and first["directories_only"] == CASES[case][1]
        if case == "limit":
            assert first["total"] == 75 and first["truncated"] and len(first["matches"]) == 48
        if case in ("resave", "create", "ignore-save", "unwatch"):
            (home / "repo/new-reader.txt").touch()
            if case == "unwatch":
                assert search("unwatch")["total"] == first["total"] + 1
            else:
                target = {"resave": "read.py", "create": "fresh.txt", "ignore-save": ".ignore"}[case]
                ed.send(f":e repo/{target}\r", frame=False)
                ed.sees(target)
                ed.send(":w\r", frame=False)
                ed.sees("written")
                assert (home / "repo" / target).exists()
                assert search("cached")["total"] == first["total"] + (case != "resave")
        if case == "retry":
            assert first["error"]
            (home / "absent").mkdir()
            (home / "absent/read.txt").touch()
            assert search("cached")["total"] == 1
        if case in ("refresh", "cross"):
            (home / "repo/new-reader.txt").touch()
            if case == "cross":
                assert search("other")["total"] == 1
                assert search("cached")["total"] == first["total"] + 1
            else:
                assert search("cached") == first
                assert search("new")["total"] == first["total"] + 1
    return screens, results


def compare(red, cases):
    count = 0
    for case in cases:
        with tempfile.TemporaryDirectory(prefix="rk-path-", dir="/tmp") as tmp:
            home = Path(tmp) / "project"
            before, expected = run(red, True, case, home)
            home.rename(home.with_name("reference"))
            after, actual = run(BINARY, False, case, home)
            assert expected == actual, (case, expected, actual)
            for a, b in zip(before, after, strict=True):
                assert not (diff := difference(a, b)), (case, diff)
                count += 1
    print(f"{count} workspace search responses and styled screens matched.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    args = parser.parse_args()
    compare(args.red.resolve(), args.cases or CASES)
