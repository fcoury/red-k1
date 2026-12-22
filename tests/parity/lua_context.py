"""Read Red's Agent context from a local Lua command without starting a provider."""

import argparse
import json
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lua_host import BINARY, difference, frame, settle, with_plugin

TEXT = "A🌊bé\nsecond\ne\u0301\tx\nlast\n"
SECRET = "fixture text must stay out of the excerpt"
CASES = {
    "current": [],
    "nested": ["jll"],
    "wide": ["ll"],
    "combined": ["jjl"],
    "dirty": ["A unsaved", "\x1b"],
    "undo": ["A unsaved", "\x1b", "u"],
    "split": [":vsplit other.md\r", "j"],
    "unnamed": [":enew\r", "iunsaved", "\x1b"],
    "empty": [],
    "no-eol": ["G"],
    "crlf": ["j"],
    "long": ["70G"],
    "first": [],
    "last": ["G"],
    "cap": [],
    "over": [],
    "binary": [],
    "late-null": [],
    "ignore-file": [],
    "allowed": [],
    "credential": [],
    "pem": [],
    "secret": [],
    "ignored": [],
    "ignored-child": [],
    "helix": ["l", "j"],
    "helix-dirty": ["i", "changed", "\x1b"],
    "visual": ["v", "ll"],
    "line": ["V", "j"],
    "block": ["\x16", "jl"],
    "diagnostics": [],
    "boundary-notes": ["70G"],
    "note-limit": [],
    "selection-notes": ["V", "j"],
}
SELECT = {"visual", "line", "block", "selection-notes"}
NOTES = {"diagnostics", "boundary-notes", "note-limit", "selection-notes"}
FIXTURE = Path(__file__).resolve().parents[1] / "service_fixture.py"
OMITTED = {"secret", "ignored", "ignored-child", "ignore-file", "credential", "pem", "binary", "late-null"}
PLUGIN = r'''
local red=require("red")
local function capture(ctx, key)
    local value,err = ctx.agent.context()
    ctx.storage.set(key,{value=value,error=err})
    ctx.ui.message("Captured context")
end
red.command {name="Describe",run=function(ctx) capture(ctx,"current") end}
'''
SELECTION = r'''
red.on("cursor:moved", function(ctx, event)
    if event.mode:find("Visual",1,true) then capture(ctx,"selection"..event.x.."-"..event.y) end
end)
'''


def diagnostics(case):
    def note(start, stop, text, severity=2):
        data = {"range": {"start": {"line": start, "character": 0}, "end": {"line": stop, "character": 1}},
                "message": text}
        if severity is not None:
            data["severity"] = severity
        return data

    if case == "boundary-notes":
        return [note(0, 28, "before"), note(4, 29, "touches top"), note(28, 31, "crosses top", 1),
                note(29, 29, "inside", 3), note(109, 115, "touches end", 4), note(110, 114, "past end")]
    if case == "note-limit":
        return [note(i, i, f"note {i}") for i in range(25)]
    return [note(0, 0, "hint", 4), note(1, 1, "bad call 雪", 1), note(2, 3, "range warning"),
            note(4, 4, "no severity", None), note(5, 5, "more details", 3)]


def run(exe, reference, home, case):
    name = {"nested": "nested/file name #1.txt", "secret": ".env",
            "ignored": "ignored.txt", "ignored-child": "private/notes.txt", "ignore-file": "skip.txt",
            "credential": "user.CREDENTIAL.log", "pem": "identity.PEM", "allowed": "private/keep.txt"}.get(case, "sample.txt")
    content = TEXT
    if case in OMITTED:
        content = SECRET + "\n"
    if case in NOTES:
        name = "active.rs"
        content = "".join(f"// line {i}\n" for i in range(1, 138))
    if case in ("long", "first", "last"):
        content = "".join(f"{i} 🌊\n" for i in range(1, 137))
    if case in ("cap", "over"):
        content = "α🌊" * 20000 + ("!" if case == "over" else "")
    if case in ("binary", "late-null"):
        content = SECRET + ("x" * 41000 if case == "late-null" else "") + "\0end\n"
    if case == "empty":
        content = ""
    if case == "no-eol":
        content = TEXT.rstrip()
    if case == "crlf":
        content = TEXT.replace("\n", "\r\n")

    def setup(root, cfg):
        if case in NOTES:
            (home / "notes.json").write_text(json.dumps(diagnostics(case)))
        (root / "other.md").write_text("# Heading\nnew file\n")
        (root / ".gitignore").write_text("ignored.txt\nprivate/*\n")
        (root / ".ignore").write_text("skip.txt\n!private/keep.txt\n")

    options = ["completion.auto_trigger=false"]
    if case.startswith("helix"):
        options.append("editing_model=helix")
    if case in NOTES:
        trace = home / "events"
        args = [str(FIXTURE), str(trace), str(home / "notes.json")]
        options.extend(["lsp.enabled=true", f"lsp.servers.rust.command={json.dumps(sys.executable)}",
                        f"lsp.servers.rust.args={json.dumps(args)}"])
    script = PLUGIN + (SELECTION if case in SELECT else "")
    with with_plugin(exe, reference, home, script, name=name, content=content, setup=setup, options=options) as (ed, storage):
        if case in NOTES:
            ed.wait(lambda: trace.is_file() and "textDocument/didOpen" in trace.read_text())
            ed.sees("■")
        for key in CASES[case]:
            ed.send(key, frame=False)
            settle(ed, 0.17)
        if case in SELECT:
            key = {"visual": "selection2-0", "line": "selection0-1", "block": "selection1-1",
                   "selection-notes": "selection0-1"}[case]
        else:
            key = "current"
            ed.send(":Describe\r", frame=False)
        result = storage(key)
        ed.sees("Captured context")
        settle(ed, 0.12)
        if case in OMITTED:
            assert SECRET not in str(result)
            assert result["value"]["included"] is False
            assert result["value"]["uri"] == "red-buffer://omitted"
        if case == "boundary-notes":
            assert [n["line"] for n in result["value"]["diagnostics"]] == [5, 29, 30, 110]
        if case == "note-limit":
            assert len(result["value"]["diagnostics"]) == 20
        return result, frame(ed)


def compare(red, cases):
    matched = grids = markers = 0
    for name in cases:
        with tempfile.TemporaryDirectory(dir="/tmp", prefix="rk-context-") as tmp:
            home = Path(tmp).resolve() / "home"
            expected, a = run(red, True, home, name)
            home.rename(home.with_name("rust"))
            actual, b = run(BINARY, False, home, name)
            if expected == actual and expected.get("value") is not None:
                matched += 1
            else:
                left = expected.get("value", expected)
                right = actual.get("value", actual)
                for key in sorted(left.keys() | right.keys()):
                    if left.get(key) != right.get(key):
                        print(name, key, "Red", repr(left.get(key))[:160], "K1", repr(right.get(key))[:160])
            if name == "binary":
                # Rust #548. Both replies omit the data. The marker shifts
                # the suffix one cell and takes the last blank's place.
                assert a[0][0] == "  1 " + SECRET + "end"
                assert b[0][0] == "  1 " + SECRET + "·end"
                assert a[1:3] == b[1:3] and a[0][1:] == b[0][1:]
                offset = 4 + len(SECRET)
                row = [c[2:] for c in a[3] if c[0] == 1]
                assert row[-1][0] == " "
                marker = ("·", b"", b"142;142;157", row[offset][-1])
                assert [c[2:] for c in b[3] if c[0] == 1] == row[:offset] + [marker] + row[offset:-1]
                assert a[3][len(row):] == b[3][len(row):]
                markers += 1
            elif reason := difference(a, b):
                print(name, reason)
            else:
                grids += 1
    print(f"{matched}/{len(cases)} Lua contexts, {grids}/{len(cases)} identical styled screens, "
          f"{markers} verified control markers (#548).")
    if grids + markers != len(cases) or matched != len(cases):
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    args = parser.parse_args()
    compare(args.red.resolve(), args.cases or CASES)
