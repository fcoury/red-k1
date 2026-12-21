"""Compare the bundled Find References workflow with the same local server in both editors."""

import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from helix_language import records, settle
from symbols import SOURCE, protocol, server_options
from terminal_views import difference, saved_grid
from welcome import BINARY, first_launch

NEXT = "\x0e"
FIND = " k"
ESC = "\x1b"
PICK = ["j", FIND, NEXT, "\r", "\x0f"]
BUSY = ["j", FIND, "partial", "reply", NEXT, "\r"]
EXTRA = "src/extra.rs"
EXTRA_CONTENT = "// A second file\n\n    fn target() {}\n"
PROGRESS = ("ref-pending", "ref-busy-cancel", "ref-retry", "ref-timeout")
FIDGET = ("ref-fidget", "ref-fidget-light")
PLUGIN = """
local red = require("red")
red.command {
    name = "OnlyUses",
    run = function()
        red.lsp.references(false, function(result)
            if not result.ok then red.ui.message(result.error) return end
            local range = result.references[3].range
            local origin = result.position
            red.ui.message("Usages " .. result.file .. " " .. origin.line .. ":" .. origin.character
                .. " total " .. result.total .. " third " .. range.start.line .. ":" .. range.start.character)
        end)
    end,
}
"""
CASES = {
    "ref-use-only": ["j13l", ":OnlyUses\r", "gg", "j", ":OnlyUses\r"],
    "ref-basic": ["j7l", FIND, NEXT, "\r", "\x0f", "\t"],
    "ref-order": PICK,
    "ref-filter": ["j", FIND, "6:", "\r", "\x0f"],
    "ref-none": ["j", FIND, ESC],
    "ref-current": ["j", FIND, ESC],
    "ref-one": ["j", FIND, "\x0f", "\t"],
    "ref-cross": [*PICK, "\t"],
    "ref-other": ["j", FIND, "\x0f", "\t"],
    "ref-parent": ["j", FIND, "sr", "\r", "\x0f"],
    "ref-dir": ["j", FIND, "src/ex", "\r", "\x0f"],
    "ref-path": ["j", FIND, "xt3", "\r", "\x0f"],
    "ref-disabled": ["j", FIND, ESC, ":LspReferences\r", ESC],
    "ref-burst": ["j", FIND+"iZ", ESC],
    "ref-reject": ["j", FIND, ESC],
    "ref-light": ["j", ":LspReferences\r", NEXT, ESC],
    "ref-narrow": [(34, 13), "j", FIND, NEXT, ESC],
    "ref-top": [(132, 32), "j", FIND, NEXT, ESC],
    "ref-large": ["j", FIND, NEXT, ESC],
    "ref-big-batch": ["j", FIND, NEXT, "\x1b[6~", "\x1b[6~", ESC],
    "ref-helix": ["j", ":LspReferences\r", NEXT, "\r", "\x0f"],
    "ref-cancel": ["j", FIND, ESC, "reply", "3j"],
    "ref-late": ["j", FIND, ESC, "A!", ESC, "reply", "u"],
    "ref-pending": BUSY,
    "ref-busy-cancel": ["j", FIND, "partial", ESC, "reply", "j"],
    "ref-retry": BUSY,
    "ref-timeout": BUSY,
    "ref-fidget": ["j", "partial", "reply", "j", "idle"],
    "ref-fidget-light": [(38, 14), "j", "partial", "reply", "idle"],
}


def prepare(root, _):
    path = root / EXTRA
    path.parent.mkdir()
    path.write_text(EXTRA_CONTENT)


def capture(ed, root, case, step):
    if isinstance(step, tuple):
        ed.resize(*step)
    elif step == "partial":
        (root / "partial").touch()
        ed.wait((root / "one-ended").exists)
    elif step == "reply":
        (root / "release").touch()
    elif step == "idle":
        ed.wait(lambda: "Indexed Index" not in ed.screen, timeout=6)
    elif step:
        ed.send(step, frame=False)

    # Capture a specific spinner phase while the fixture holds the response.
    if case in ("ref-cancel", "ref-late") and step == FIND:
        ed.wait((root / "blocked").exists)
        ed.sees("⠹ Fetching references...")
    elif case in PROGRESS and step in (FIND, "partial"):
        phase = "⠹" if step == FIND else "⠴"
        ed.sees(phase + " Waiting for language server...")
        calls = [m for m in records(root) if m.get("method") == "textDocument/references"]
        assert len(calls) == int(case in ("ref-retry", "ref-timeout")), calls
    elif case in FIDGET and step != "reply" and not (root / "release").exists():
        if step == "partial":
            ed.sees("Parsed Parse")
        ed.sees("Reading files (50%) Index")
        ed.sees("rust " + {"": "⠹", "j": "⠦", "partial": "⠇"}.get(step, "⠼"))
    else:
        if step == FIND + "iZ":
            ed.sees("› iZ")
        if case == "ref-disabled" and step in (FIND, ":LspReferences\r"):
            ed.sees("References unavailable")
        if case in ("ref-cross", "ref-parent", "ref-dir", "ref-path") and step == FIND:
            # Filter the published list. Sending a query during plugin
            # startup is a different workflow from path ranking.
            ed.sees("2 references")
        if case in ("ref-large", "ref-big-batch") and step == FIND:
            ed.sees("99 references")
        if step == ":OnlyUses\r":
            ed.sees("Usages sample.rs")
        if step == "reply" and case in ("ref-pending", "ref-retry", "ref-timeout"):
            ed.sees("2 references")
        if step == "reply" and case in FIDGET:
            ed.sees("Indexed Index")
            ed.sees("rust ✔")
        settle(ed, 0.2 if step else 0.42)
    return saved_grid(ed, root / "sample.rs")


def run(exe, reference, case):
    options = server_options(case)
    if case in ("ref-light", "ref-fidget-light"):
        options.append("theme=red-light.json")
    if case == "ref-top":
        options.append("picker.input_position=top")
    if case == "ref-helix":
        options.append("editing_model=helix")
    plugins = ("fidget",) if case in FIDGET else ()
    customize = case == "ref-use-only"
    source = SOURCE.replace("fn outer", "/*🌊*/ fn outer") if customize else SOURCE

    def install(root, env):
        prepare(root, env)
        if customize:
            script = root / "usages.lua"
            script.write_text(PLUGIN)
            folder = root / ("config/red" if reference else "config/red-k1")
            folder.mkdir(parents=True, exist_ok=True)
            (folder / "config.toml").write_text(f"[plugins]\nusages={json.dumps(str(script))}\n")

    with first_launch(
        exe, reference, options=options, prepare=install, name="sample.rs", content=source,
        enable_plugins=plugins, expect_welcome=not customize,
    ) as (ed, cfg):
        root = cfg.parents[1]
        if customize:
            ed.sees("mod measure")
        else:
            ed.send("q")
        ed.wait((root / "opened").exists)
        frames = [capture(ed, root, case, key) for key in ["", *CASES[case]]]
        assert not (root / "src/server.log").exists()
        assert (root / EXTRA).read_text() == EXTRA_CONTENT
        assert (root / "sample.rs").read_text() == source
        wire = records(root)
        assert wire[0]["params"]["capabilities"]["window"]["workDoneProgress"] is True
        calls = [m["params"] for m in wire if m.get("method") == "textDocument/references"]
        if case in PROGRESS or case in FIDGET:
            created = [m for m in wire if "id" in m and "method" not in m]
            assert [(m["id"], m["result"]) for m in created] == [("parse", None), (17, None)], created
        columns = [7] if case == "ref-basic" else [0]
        if case in FIDGET or case in ("ref-disabled", "ref-busy-cancel"):
            columns = []
        elif case in ("ref-retry", "ref-timeout"):
            columns = [0, 0]
        elif customize:
            # gg preserves the display column up to the shorter first line.
            # The next j crosses the emoji again at that reduced column.
            columns = [14, 12]
            for i, column in zip((2, 5), columns):
                assert frames[i][0][-1] == f"Usages sample.rs 1:{column} total 4 third 3:8", frames[i][0][-1]
        assert len(calls) == len(columns), (case, calls)
        for call, column in zip(calls, columns):
            assert call["context"]["includeDeclaration"] is (not customize)
            assert call["position"] == {"line": 1, "character": column}, call
        if case in ("ref-cross", "ref-other"):
            assert [f[1] for f in frames[-3:]] == [(12, 3), (5, 2), (12, 3)]
            assert "fn target()" in frames[-1][0][2]
        if case in ("ref-none", "ref-current"):
            assert "No references found" in frames[2][0][-1]
        if case in ("ref-cancel", "ref-late"):
            assert "References" not in ed.screen
        return frames, protocol(root, [EXTRA])


def compare(red, names):
    screens = messages = 0
    for name in names:
        old, expected = run(red, True, name)
        new, actual = run(BINARY, False, name)
        assert expected == actual, (name, expected, actual)
        messages += len(actual)
        for i, (a, b) in enumerate(zip(old, new, strict=True)):
            if diff := difference(a, b):
                raise AssertionError(f"{name} {i} {diff}")
            screens += 1
    print(f"{screens} styled reference screens, {messages} matching protocol messages.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    args = parser.parse_args()
    compare(args.red.resolve(), args.cases or CASES)
