"""Check the paths, file kinds, ordering and ignores a live Lua plugin receives."""

import argparse
import json
import os
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from git_dashboard import git, settle
from terminal_views import difference, grid, styled_cells
from welcome import BINARY, first_launch

CASES = {
    "names": "tree",
    "hidden": "tree",
    "absolute": "tree",
    "spelling": "./tree/",
    "dotdot": "tree/sub/../",
    "alias": "tree/alias",
    "back": "tree/alias/back",
    "broken": "tree/broken",
    "missing": "tree/missing",
    "regular": "tree/Alpha.txt",
    "special": "tree",
    "many": "tree",
    "git": "tree",
    "sub": "tree/sub",
    "outside": "tree",
    "parent": "tree/sub",
    "local": "tree/sub",
    "global": "tree",
    "global-config": "tree",
    "nested": "tree/sub",
    "simultaneous": "tree",
    "watch": "tree",
    "hide": "tree",
    "watch-link": "tree/alias",
    "burst": "tree",
}

# The Mac test volume rejects invalid UTF-8 at file creation.
if sys.platform.startswith("linux"):
    CASES["nonutf"] = "tree"

PLUGIN = """
local red = require("red")
local path = TARGET
red.command {
    name = "WatchTree",
    run = function()
        red.workspace.watch(path, 42, false, 100)
        red.ui.message("watching")
    end,
}
red.on("filesystem:changed:42", function(_, listing)
    red.workspace.unwatch(42)
    red.storage.set("listing", listing)
    red.ui.message("directory changed")
end)
red.command {
    name = "BrowseTree",
    run = function()
        local data, err = red.workspace.list_directory(path)
        assert(data and not err)
        if #data.entries > 1000 then
            local names = {}
            for i, item in ipairs(data.entries) do names[i] = item.name end
            data = {names=names, path=data.path, error=data.error, truncated=data.truncated}
        end
        red.storage.set("listing", data)
        red.ui.message("directory ready")
    end,
}
red.command {
    name = "BrowseBatch",
    run = function()
        local replies, ids, left = red.array(), {}, 12
        local function request(i)
            local target = path .. "/d" .. i
            ids[i] = red.workspace.list_directory(target, function(result, id)
                assert(ids[i] == id and result.path == target)
                replies[i] = result.entries[1].name
                left = left - 1
                if left == 0 then
                    red.storage.set("listing", replies)
                    red.ui.message("batch ready")
                end
            end)
        end
        for i = 1, 12 do request(i) end
    end,
}
red.command {
    name = "BrowseBoth",
    run = function()
        local ids, pending = {}, 2
        local function request(name, target)
            ids[name] = red.workspace.list_directory(target, function(result, id)
                assert(ids[name] == id and ids.first ~= ids.second)
                red.storage.set(name, result)
                pending = pending - 1
                if pending == 0 then red.ui.message("directories ready") end
            end)
        end
        request("first", path)
        request("second", path .. "/sub")
    end,
}
"""


def setup(root, env, reference, name):
    tree = root / "tree"
    sub = tree / "sub"
    sub.mkdir(parents=True)
    cfg = root / ("config/red" if reference else "config/red-k1")
    cfg.mkdir(parents=True)
    target = str(tree) if name == "absolute" else CASES[name]
    script = cfg / "browse.lua"
    script.write_text(PLUGIN.replace("TARGET", json.dumps(target)))
    (cfg / "config.toml").write_text(f"[plugins]\nbrowse={json.dumps(str(script))}\n")
    if name == "burst":
        for i in range(1, 13):
            child = tree / f"d{i}"
            child.mkdir()
            (child / f"file-{i}.txt").touch()
    if name == "many":
        for i in range(1024):
            (tree / f"file-{i:04}.txt").touch()
        return
    for entry in ("Alpha.txt", "Beta.md", "a-z", "Z.py", "emoji 🌊", "雪", "π", "Αλφα", "z"):
        (tree / entry).touch()
    (tree / "Zulu").mkdir()
    (tree / "Other").mkdir()
    (sub / "leaf").touch()
    if name == "hidden":
        for entry in (".git", ".hg", ".svn", ".bare", ".github", ".cache", ".jj"):
            (tree / entry).mkdir()
        (tree / ".DS_Store").touch()
        (tree / ".ordinary").touch()
    if name in ("names", "alias", "back", "broken", "watch-link"):
        (tree / "alias").symlink_to("sub", target_is_directory=True)
        (tree / "shortcut").symlink_to("Alpha.txt")
        (tree / "broken").symlink_to("nonexistent")
        (sub / "back").symlink_to("..", target_is_directory=True)
    if name in ("watch", "hide", "watch-link"):
        (tree / ".ignore").write_text("*.tmp\n")
        (tree / "masked.tmp").touch()
    if name == "special":
        os.mkfifo(tree / "fifo")
        (tree / "fifo-link").symlink_to("fifo")
    if name == "nonutf":
        with open(os.fsencode(tree) + b"/invalid-\xff", "wb") as f:
            f.write(b"keep")
    if name in ("git", "sub", "outside", "parent", "local", "global", "global-config", "nested"):
        if name != "outside":
            git(tree, env, "init", "-q", "-b", "main")
            (tree / ".git/info/exclude").write_text("*.aux\n!Beta.md\n")
        for folder in (tree, sub):
            for file in ("temp.aux", "drop.tmp", "keep.tmp", "early.log", "keep.log", ".private", "#literal"):
                (folder / file).touch()
        (tree / ".gitignore").write_text("*.tmp\n!keep.tmp\n*.md\n/Other\n\\#literal\n")
        (tree / ".ignore").write_text("*.log\n!keep.log\n!Beta.md\n")
        if name == "parent":
            (tree / ".gitignore").write_text("/sub/leaf\n/sub/*.tmp\n")
            (root / ".ignore").write_text("*.aux\n")
        if name == "local":
            (sub / ".ignore").write_text("!early.log\n*.tmp\n")
            (sub / ".gitignore").write_text("!drop.tmp\nleaf\n")
        if name == "nested":
            git(sub, env, "init", "-q", "-b", "child")
        if name == "global":
            (root / "config/git").mkdir()
            (root / "config/git/ignore").write_text("*.txt\n")
        if name == "global-config":
            (root / ".gitconfig").write_text("[core]\n  excludesFile = ~/global-ignore\n")
            (root / "global-ignore").write_text("*.txt\n")


def run(binary, reference, name, home):
    with first_launch(
        binary, reference, home=home, expect_welcome=False,
        prepare=lambda root, env: setup(root, env, reference, name),
    ) as (ed, cfg):
        ed.sees("untouched")
        settle(ed, 0.2)
        keys = ["listing"]
        if name in ("watch", "hide", "watch-link"):
            ed.send(":WatchTree\r", frame=False)
            ed.sees("watching")
            target = home / CASES[name]
            if name == "hide":
                (target / ".ignore").write_text("*.tmp\n*.txt\n")
            else:
                (target / "added file.txt").touch()
            ed.sees("directory changed")
        elif name == "burst":
            ed.send(":BrowseBatch\r", frame=False)
            ed.sees("batch ready")
        elif name == "simultaneous":
            ed.send(":BrowseBoth\r", frame=False)
            ed.sees("directories ready")
            keys = ["first", "second"]
        else:
            ed.send(":BrowseTree\r", frame=False)
            ed.sees("directory ready")
        settle(ed, 0.1)
        if reference:
            storage = json.loads((cfg / "preferences.json").read_bytes())["plugin_storage"]
            data = [storage["browse:" + key] for key in keys]
        else:
            data = [json.loads((home / f"state/red-k1/plugin-browse.{key}.json").read_bytes()) for key in keys]
        if name in ("watch", "hide", "watch-link"):
            names = [item["name"] for item in data[0]["entries"]]
            assert "masked.tmp" not in names
            assert ("Alpha.txt" not in names) if name == "hide" else ("added file.txt" in names)
        if name == "burst":
            assert data[0] == [f"file-{i}.txt" for i in range(1, 13)]
        if name == "many":
            names = data[0]["names"]
            assert names == ["sub", *(f"file-{i:04}.txt" for i in range(1024))]
            assert data[0]["truncated"] is False
        return (*grid(ed), styled_cells(ed)), data


def compare(red, cases):
    count = replies = 0
    for name in cases:
        with tempfile.TemporaryDirectory(prefix="rk-list-", dir="/tmp") as tmp:
            home = Path(tmp) / "project"
            old, expected = run(red, True, name, home)
            home.rename(home.with_name("reference"))
            new, actual = run(BINARY, False, name, home)
            assert expected == actual, (name, expected, actual)
            assert not (diff := difference(old, new)), (name, diff)
            count += 1
            replies += len(actual)
    print(f"{count} styled directory screens and {replies} matching Lua responses.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    args = parser.parse_args()
    compare(args.red.resolve(), args.cases or CASES)
