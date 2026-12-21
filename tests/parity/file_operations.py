"""Compare file operation replies, directory entries, link targets and bytes in two fresh workspaces."""

import argparse
import json
import os
from pathlib import Path
import stat
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from git_dashboard import settle
from terminal_views import difference, grid, styled_cells
from welcome import BINARY, first_launch


def create(name, kind="create"):
    return {"kind": kind, "path": name}


def transfer(source, destination, kind="move"):
    return {"kind": kind, "source": source, "destination": destination}


def inspect(path):
    return {"kind": "stat", "path": path}


CASES = {
    "create": [create("lab/new.txt"), create("lab/deep/further/"), create("lab/deep/x", "create_file")],
    "kinds": [create("lab/name/", "create_file"), create("./lab//sub", "create_directory")],
    "brace": [create("lab/{a,b}/{01..03}.md"), create("lab/dir{a..e..2}/")],
    "range": [create("lab/{03..-3..-2}.txt"), create("lab/{界..畎..5}"), create("lab/{x..a..2}")],
    "nested": [create("lab/{left,{mid,right}}/{one,two}.txt"), create("lab/end{,x}")],
    "duplicates": [create("lab/{x,x}"), create("lab/{alias,src}/note.md")],
    "collisions": [create("lab/{new,src/file.txt}"), create("lab/src"), create("lab/broken")],
    "validation": [{}, {"kind": "invalid"}, create("  "), create("."), create("lab/../outside")],
    "malformed": [create("lab/{abc"), create("lab/abc}"), create("lab/{0..3..0}"), create("lab/{a..c..x}")],
    "limit": [create("lab/{1..257}"), create("lab/{a,b}/{0..150}")],
    "stat": [inspect("lab/src/file.txt"), inspect("lab/src"), inspect("lab/link"), inspect("lab/broken")],
    "readonly": [inspect("lab/readonly.txt"), inspect("lab/missing"), inspect("lab/alias/file.txt")],
    "paths": [inspect("../peer/file.txt"), inspect("/outside"), inspect("lab/away/file.txt"), inspect("lab/away")],
    "aliases": [create("lab/alias/new.md"), create("lab/away/no"), create("lab/broken/no")],
    "file-parent": [create("lab/src/file.txt/other"), create("lab/src/file.txt/sub/child")],
    "rename": [transfer("lab/src/file.txt", "lab/src/renamed.txt", "rename")],
    "move": [transfer("lab/src", "lab/new/renamed"), transfer("lab/new/renamed/file.txt", "lab/other.txt")],
    "move-link": [transfer("lab/alias", "lab/other"), transfer("lab/broken", "lab/new-link")],
    "sync-create": [create("lab/one/two"), inspect("lab/one/two"), create("lab/one/two")],
    "move-errors": [transfer("lab/src", "lab/alias/deep"), transfer("lab/away/file.txt", "lab/bad")],
    "transfer-errors": [transfer("lab/no", "lab/not-here"), transfer("lab/src", "lab/src"), transfer("lab/src", ".")],
    "open-rename": [transfer("lab/src/file.txt", "lab/src/other.txt", "rename")],
    "open-move": [transfer("lab/alias", "lab/new-link"), transfer("lab/src", "lab/sub")],
}


PLUGIN = """
local red = require("red")
local ops = red.json.decode(REQUESTS)
local sync = SYNCHRONOUS
red.command {name="FileTrial", run=function()
    local replies = red.array()
    local function request(i)
        if i > #ops then
            red.storage.set("trial", replies)
            red.ui.message("Trial complete")
            return
        end
        local expected
        expected = red.workspace.file_operation(ops[i], function(value, id)
            assert(id == expected)
            replies[i] = value
            request(i + 1)
        end)
    end
    if sync then
        for _, item in ipairs(ops) do
            local value, err = red.workspace.file_operation(item)
            if err then
                assert(err.code == "host_error" and err.message == err.result.error)
                value = err.result
            end
            replies[#replies + 1] = value
        end
        red.storage.set("trial", replies)
        red.ui.message("Trial complete")
    else
        request(1)
    end
end}
"""


def setup(root, reference, case):
    cfg = root / ("config/red" if reference else "config/red-k1")
    cfg.mkdir(parents=True)
    script = cfg / "operations.lua"
    operations = json.dumps(CASES[case], ensure_ascii=False)
    script.write_text(PLUGIN.replace("SYNCHRONOUS", json.dumps(case.startswith("sync-")))
                      .replace("REQUESTS", json.dumps(operations, ensure_ascii=False)))
    (cfg / "config.toml").write_text(f"[plugins]\noperations={json.dumps(str(script))}\n")
    lab = root / "lab"
    (lab / "src/nested").mkdir(parents=True)
    (lab / "src/file.txt").write_bytes(b"kept on disk\n")
    (lab / "src/nested/binary").write_bytes(b"\0\xff\n")
    (lab / "readonly.txt").write_bytes(b"unchanged")
    (lab / "readonly.txt").chmod(0o444)
    (lab / "alias").symlink_to("src", target_is_directory=True)
    (lab / "src/nested/parent").symlink_to("..", target_is_directory=True)
    (lab / "link").symlink_to("src/file.txt")
    (lab / "broken").symlink_to("unknown")
    # Both sides of the workspace boundary are private to this trial.
    (lab / "away").symlink_to("../../peer", target_is_directory=True)


def entries(base):
    result = {}
    for path in sorted(base.rglob("*")):
        mode = path.lstat().st_mode
        name = str(path.relative_to(base))
        if stat.S_ISLNK(mode):
            result[name] = ("symlink", os.readlink(path))
        elif stat.S_ISDIR(mode):
            result[name] = ("directory", stat.S_IMODE(mode))
        else:
            assert stat.S_ISREG(mode)
            result[name] = ("file", stat.S_IMODE(mode), path.read_bytes())
    return result


def check_metadata(root, operation, reply):
    info = (root / operation["path"]).lstat()
    assert reply["size"] == info.st_size
    assert reply["readonly"] == (info.st_mode & 0o222 == 0)
    # A new workspace has its own clock. Verify every timestamp before comparing.
    assert reply.pop("modified_ms") == info.st_mtime_ns // 1_000_000
    created = reply.pop("created_ms")
    if hasattr(info, "st_birthtime_ns"):
        assert created == info.st_birthtime_ns // 1_000_000
    elif hasattr(info, "st_birthtime"):
        assert abs(created - info.st_birthtime * 1000) < 1.01
    else:
        assert created is None or isinstance(created, int)
    if stat.S_ISDIR(info.st_mode):
        reply.pop("size")


def run(binary, reference, case, home):
    frames = []
    with first_launch(
        binary, reference, home=home, expect_welcome=False, options=["completion.auto_trigger=false"],
        prepare=lambda root, _: setup(root, reference, case),
    ) as (ed, cfg):
        ed.sees("untouched")
        settle(ed, 0.3)
        if case.startswith("open-"):
            ed.send(":e lab/src/file.txt\r", frame=False)
            ed.sees("kept on disk")
            ed.send("iEDIT \x1b", frame=False)
            ed.sees("EDIT kept on disk")
            settle(ed, 0.14)
        ed.send(":FileTrial\r", frame=False)
        ed.sees("Trial complete")
        settle(ed, 0.2)
        if reference:
            replies = json.loads((cfg / "preferences.json").read_bytes())["plugin_storage"]["operations:trial"]
        else:
            replies = json.loads((home / "state/red-k1/plugin-operations.trial.json").read_bytes())
        for operation, reply in zip(CASES[case], replies, strict=True):
            if operation.get("kind") == "stat" and reply["ok"]:
                check_metadata(home, operation, reply)
        frames.append((*grid(ed), styled_cells(ed)))
        if case.startswith("open-"):
            path = home / {"open-move": "lab/sub/file.txt", "open-rename": "lab/src/other.txt"}[case]
            assert not (home / "lab/src/file.txt").exists()
            ed.send(":w\r", frame=False)
            ed.wait(lambda: path.exists() and path.read_bytes() == b"EDIT kept on disk\n")
            settle(ed, 0.18)
            frames.append((*grid(ed), styled_cells(ed)))
            ed.send("u:w\r", frame=False)
            ed.wait(lambda: path.read_bytes() == b"kept on disk\n")
            settle(ed, 0.18)
            frames.append((*grid(ed), styled_cells(ed)))
        actual = entries(home / "lab")
        assert entries(home.parent / "peer") == {"file.txt": ("file", 0o600, b"outside\n")}
    return frames, replies, actual


def compare(red, cases):
    count = events = 0
    for case in cases:
        with tempfile.TemporaryDirectory(prefix="rk-ops-", dir="/tmp") as tmp:
            base = Path(tmp).resolve()
            peer = base / "peer"
            peer.mkdir()
            (peer / "file.txt").write_bytes(b"outside\n")
            (peer / "file.txt").chmod(0o600)
            home = base / "project"
            before, expected, old = run(red, True, case, home)
            home.rename(base / "reference")
            after, actual, new = run(BINARY, False, case, home)
            assert expected == actual, (case, expected, actual)
            assert old == new, (case, old, new)
            events += len(expected)
            for a, b in zip(before, after, strict=True):
                assert not (diff := difference(a, b)), (case, diff)
                count += 1
    print(f"{count} styled screens and {events} file operation replies matched in {len(cases)} workspaces.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    args = parser.parse_args()
    compare(args.red.resolve(), args.cases or CASES)
