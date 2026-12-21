"""Compare the first match and final Lua callback inside both running editors."""

import argparse
import codecs
import json
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from git_dashboard import settle
from terminal_views import difference, grid, styled_cells
from welcome import BINARY, first_launch


def query(pattern="orchid", **options):
    return dict(pattern=pattern, regex=True) | options


CASES = {
    "defaults": [query()],
    "literal": [query("a.b", regex=False, preview=False, generation=-7)],
    "smart": [query("Orchid", generation=98)],
    "regex": [query(r"\borchid\b", preview=True)],
    "empty": [query("")],
    "none": [query("absent")],
    "error": [query("[", generation=107)],
    "hidden": [query("violet", hidden=True)],
    "link-default": [query("magnolia")],
    "link-file": [query("magnolia", follow=True)],
    "link-folder": [query("tulip", follow=True)],
    "link-scoped": [query("magnolia", follow=False), query("magnolia", follow=True), query("magnolia")],
    "ignored": [query("lilac", ignored=True)],
    "crlf": [query("lily")],
    "le": [query("rose")],
    "be": [query("marigold")],
    "invalid": [query("daisy")],
    "clipped": [query("peony")],
    "sync": [query()],
    "row-limit": [query("orchid")],
    "spans": [query("orchid")],
    "bytes": [query("orchid")],
    "no-preview-bytes": [query("orchid", preview=False)],
    "overlap": [query(), query("Orchid", generation=2), query("lily", preview=False)],
    "cancel-first": [query(), query("lily"), query("Orchid", generation=2)],
    "cancel-middle": [query("lily"), query(), query("Orchid", generation=2)],
    "changed": [query()],
}


PLUGIN = """
local red = require("red")
local options = red.json.decode(QUERIES)
local current, previous, first = {}, {}, {}
local sync_preview
red.on("workspace_search:first_match", function(_, event)
    local id = event.request_id
    if SYNC then
        assert(not sync_preview and type(id) == "number")
        sync_preview = event.item
        return
    end
    assert(current[id], "wrong owner for preview")
    assert(not first[id], "duplicate first match")
    first[id] = event.item
end)

red.command {name="SearchTrial", run=function()
    local replies, left = red.array(), #options
    local cancel = CANCEL
    if cancel > 0 then left = left - 1 end
    local function complete()
        red.storage.set("result", replies)
        red.ui.message("Search complete")
    end
    if SYNC then
        local data, err = red.workspace.search_content(options[1])
        assert(data and not err)
        replies[1] = {result=data, first=sync_preview}
        complete()
        return
    end
    local function search(i, opts)
        local expected
        expected = red.workspace.search_content(opts, function(data, id)
            assert(id == expected and current[id] == i, "wrong callback id")
            assert(cancel ~= i, "unexpected callback after cancel")
            current[id] = nil
            if SUMMARY then
                local n = #data.items
                data.kept = n
                data.items = {data.items[1], data.items[n]}
            end
            replies[i] = {result=data, first=first[id]}
            left = left - 1
            if left == 0 then complete() end
        end)
        assert(type(expected) == "number" and not previous[expected], "reused request id")
        previous[expected], current[expected] = true, i
        return expected
    end
    local ids = {}
    for i, opts in ipairs(options) do ids[i] = search(i, opts) end
    if cancel > 0 then
        replies[cancel] = {cancelled=true}
        red.workspace.cancel_search(ids[cancel])
        red.workspace.cancel_search(ids[cancel])
        current[ids[cancel]] = nil
    end
end}
"""


def setup(root, reference, case):
    cfg = root / ("config/red" if reference else "config/red-k1")
    cfg.mkdir(parents=True)
    # Keep the script's query literals outside the search even with
    # hidden and ignored files enabled.
    script = root / ".git/scope.lua"
    script.parent.mkdir()
    cancel = {"cancel-first": 1, "cancel-middle": 2}.get(case, 0)
    script.write_text(PLUGIN.replace("QUERIES", json.dumps(json.dumps(CASES[case], ensure_ascii=False)))
                      .replace("SUMMARY", json.dumps(case in ("row-limit", "bytes", "no-preview-bytes")))
                      .replace("CANCEL", str(cancel)).replace("SYNC", json.dumps(case == "sync")))
    (cfg / "config.toml").write_text(f"[plugins]\nscope={json.dumps(str(script))}\n")
    (root / ".ignore").write_text("config/\nstate/\ncache/\ndata/\n")
    (root / ".rgignore").write_text("skipped\n")
    if case.startswith("link-"):
        outside = root.parent / "surrounding"
        outside.mkdir(exist_ok=True)
        (outside / "other").mkdir(exist_ok=True)
        (outside / "external.txt").write_text("not a match\n花 magnolia\n")
        (outside / "other/notes.txt").write_text("tulip\n")
        (root / "alias.txt").symlink_to(outside / "external.txt")
        (root / "linked").symlink_to(outside / "other", target_is_directory=True)
    (root / ".hidden").write_text("violet\n")
    (root / "skipped").write_text("lilac\n")
    (root / "src").mkdir()
    (root / 'src/🌺 "a".txt').write_bytes("intro\r\n🌱 à Orchid orchid\r\norchids and ORCHID\n"
                                         "a.b a-b\n\tlily lily  \r\n".encode())
    if case in ("row-limit", "spans", "bytes", "no-preview-bytes"):
        rows = {"row-limit": 501, "spans": 1}.get(case, 500)
        per_row = {"row-limit": 1, "spans": 257}.get(case, 256)
        (root / 'src/🌺 "a".txt').write_text(("orchid " * per_row + "\n") * rows)
    (root / "invalid").write_bytes(b"\xf0\x9f\x98daisy\xffDAISY\n")
    (root / "utf16le").write_bytes(codecs.BOM_UTF16_LE + "🐞 rose 玫瑰\n".encode("utf-16-le"))
    (root / "utf16be").write_bytes(codecs.BOM_UTF16_BE + "🐞 marigold 金盏花\n".encode("utf-16-be"))
    (root / "long").write_bytes(("🐞" * 16384 + "peony" + "花" * 1000 + "peony\n").encode())


def run(exe, reference, home, case):
    screens, replies = [], []
    with first_launch(exe, reference, home=home, expect_welcome=False,
                      prepare=lambda root, env: setup(root, reference, case)) as (ed, cfg):
        ed.sees("untouched")
        settle(ed, 0.18)

        def request():
            ed.send(":SearchTrial\r", frame=False)
            ed.sees("Search complete")
            settle(ed, 0.1)
            if reference:
                data = json.loads((cfg / "preferences.json").read_bytes())["plugin_storage"]["scope:result"]
            else:
                data = json.loads((home / "state/red-k1/plugin-scope.result.json").read_bytes())
            assert len(data) == len(CASES[case]), (case, data)
            for answer, opts in zip(data, CASES[case], strict=True):
                if answer.get("cancelled"):
                    continue
                result = answer["result"]
                assert result["generation"] == opts.get("generation", 0)
                assert result["root"] == ("" if case == "error" else str(home)), result["root"]
                expected = result["items"][0] if result["items"] else None
                assert answer.get("first") == expected, (case, answer)
                if case.startswith("link-"):
                    assert result["total"] == int(opts.get("follow", False))
                    if result["total"]:
                        alias = "linked/notes.txt" if case == "link-folder" else "alias.txt"
                        assert expected["data"]["location"]["path"] == str(home / alias)
                if case in ("row-limit", "bytes", "no-preview-bytes"):
                    assert result["total"] == 500 and result["truncated"]
                    assert 0 < result["kept"] <= 500
                if case == "spans":
                    assert result["total"] == 1 and result["truncated"]
                    assert len(expected["detail_matches"]) == 256
                replies.append(answer)
            screens.append((*grid(ed), styled_cells(ed)))

        request()
        if case == "changed":
            target = home / 'src/🌺 "a".txt'
            (home / "next").write_text("orchid replaced\n")
            (home / "next").replace(target)
            ed.send(":nohlsearch\r", frame=False)
            settle(ed, 0.15)
            request()
            assert [a["result"]["total"] for a in replies] == [2, 1]
            assert replies[-1]["result"]["items"][0]["detail"] == "orchid replaced"
    return screens, replies


def compare(red, cases):
    frames = callbacks = events = 0
    for case in cases:
        with tempfile.TemporaryDirectory(prefix="rk-cs-", dir="/tmp") as tmp:
            home = Path(tmp).resolve() / "project"
            before, expected = run(red, True, home, case)
            home.rename(home.with_name("reference"))
            after, actual = run(BINARY, False, home, case)
            for a, b in zip(expected, actual, strict=True):
                assert a == b, (case, a, b)
                callbacks += 1
                events += "first" in b
            for a, b in zip(before, after, strict=True):
                assert not (diff := difference(a, b)), (case, diff)
                frames += 1
    print(f"{frames} styled screens, {callbacks} matching Lua replies and {events} first-match events.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    args = parser.parse_args()
    compare(args.red.resolve(), args.cases or CASES)
