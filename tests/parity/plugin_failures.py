"""Open a failing Lua plugin from the status picker in two isolated editors."""

import argparse
import json
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from git_dashboard import settle
from terminal_views import difference, grid, styled_cells
from welcome import BINARY, first_launch

PRELUDE = 'local red=require("red")\n'
SOURCES = {
    "syntax": PRELUDE + "local thing =\n",
    "invalid": "bad Lua source",
    "fault": PRELUDE + 'red.command{name="StopTest",run=function()\n    error("local failure")\nend}\n',
    "load": PRELUDE + 'error("local load failure")\n',
    "activate": PRELUDE + 'red.lifecycle("activate",function()\n    error("activate failed")\nend)\n',
    "module": PRELUDE + 'require("test_missing")\n',
}
CASES = {
    "syntax": ("syntax", 2), "invalid": ("invalid", 1), "fault": ("fault", 3),
    "load": ("load", 2), "activate": ("activate", 3), "module": ("module", 2),
    "wide-syntax": ("syntax", 2), "wide-fault": ("fault", 3),
    "wide-load": ("load", 2), "wide-activate": ("activate", 3), "wide-module": ("module", 2),
}


def run(exe, reference, root, name):
    kind, row = CASES[name]
    plugin = root / "sample.lua"

    def setup(folder, env):
        directory = folder / ("config/red" if reference else "config/red-k1")
        directory.mkdir(parents=True)
        plugin.write_text(SOURCES[kind])
        (directory / "config.toml").write_text(f"[plugins]\nsample={json.dumps(str(plugin))}\n")

    grids = []
    with first_launch(exe, reference, name="demo.txt", home=root, expect_welcome=False,
                      options=["key_hints.enabled=false"], prepare=setup) as (ed, _):
        ed.sees("NORMAL")
        if name.startswith("wide-"):
            ed.resize(150, 35)
        settle(ed, 0.32)
        if kind == "fault":
            ed.send(":StopTest\r", frame=False)
        ed.sees("stopped for this session")
        settle(ed, 0.10)
        grids.append((*grid(ed), styled_cells(ed)))
        if kind == "fault":
            ed.send(":StopTest\r", frame=False)
            ed.sees("`StopTest` is unavailable")
            settle(ed, 0.10)
            grids.append((*grid(ed), styled_cells(ed)))
        for key in (":plugin-status\r", "sample", "\r"):
            ed.send(key, frame=False)
            settle(ed, 0.18)
            grids.append((*grid(ed), styled_cells(ed)))
        status = ed.lines[ed.rows - 1]
        assert "sample.lua" in status and status.endswith(f"{row}:1"), status
        assert plugin.read_text() == SOURCES[kind]
    return grids


def advice(screen):
    return next(y for y, row in enumerate(screen[0]) if "Red stopped this plugin" in row)


def host_trace(screen, name, root, rust, bottom):
    """Check the real host's stack frames. Keep every other cell comparable."""
    rows, cursor, native, styles = screen
    heading = next(y for y, row in enumerate(rows) if "stack traceback:" in row)
    start = rows[heading].index("stack traceback:")
    end = rows[heading].index("│", start)
    footer = advice(screen)
    trace = "".join(row[start:end].strip() for row in rows[heading + 1:footer])
    source = root / "sample.lua"
    if name == "wide-module":
        expected = ("[C]: in global 'require'" if rust else "") + f"{source}:2: in main chunk"
    else:
        caller = ("upvalue 'fn' src/plugin/lua/mod.rs:392:5: in function <src/plugin/lua/mod.rs:392:4>"
                  if rust else f"function <{source}:2>")
        expected = f"[C]: in global 'error'{source}:3: in {caller}"
    assert "".join(trace.split()) == "".join(expected.split()), trace
    # Only the right pane shifts with the extra stack frames. Compare the
    # explanation at its own offset and the rest at absolute coordinates.
    rest, explanation = [], []
    for y, x, ch, *style in styles:
        if not (heading < y - 1 < bottom and start <= x < end):
            rest.append((y, x, ch, *style))
        elif footer <= y - 1 < footer + 4:
            explanation.append((y - 1 - footer, x, ch, *style))
        elif y - 1 >= footer + 4:
            assert ch == " ", (y, x, ch)
    return cursor, native, rest, explanation


def compare(red, names, show, strict=False):
    matched = traces = total = 0
    for name in names:
        with tempfile.TemporaryDirectory(dir="/tmp", prefix="rs") as tmp:
            root = Path(tmp).resolve() / "dir"
            expected = run(red, True, root, name)
            root.rename(root.with_name("rust"))
            actual = run(BINARY, False, root, name)
            for i, (a, b) in enumerate(zip(expected, actual, strict=True)):
                total += 1
                if diff := difference(a, b):
                    if name in ("wide-fault", "wide-module") and i in (len(actual) - 3, len(actual) - 2):
                        bottom = max(advice(a), advice(b)) + 4
                        left = host_trace(a, name, root, True, bottom)
                        right = host_trace(b, name, root, False, bottom)
                        assert left == right, diff
                        traces += 1
                        if not show:
                            continue
                    print(name, i, diff)
                    if show:
                        for j, (left, right) in enumerate(zip(a[0], b[0], strict=True)):
                            if left != right:
                                print(j+1, " ".join(left.split()), "/", " ".join(right.split()))
                else:
                    matched += 1
    print(f"{matched}/{total} styled failure screens, {traces} host traceback differences, {len(names)} source jumps.")
    if matched + traces != total or (strict and traces):
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    parser.add_argument("--show", action="store_true")
    parser.add_argument("--strict", action="store_true", help="also fail on different host traceback frames")
    args = parser.parse_args()
    compare(args.red.resolve(), args.cases or CASES, args.show, args.strict)
