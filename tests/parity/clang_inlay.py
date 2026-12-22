"""Real clangd parameter hints must update with edits and stay out of the saved file."""

import argparse
from pathlib import Path
import shutil
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from clang_completion import server_options
from lua_host import BINARY, difference, settle
from terminal_views import saved_grid
from welcome import first_launch

SOURCE = """int add(int left, int right) { return left + right; }
int single(int amount) { return amount; }
int total(void) {
    return add(2, 5);
}
"""
EDITED = SOURCE.replace("add(2, 5)", "single(2)")
FORMATTED = EDITED.replace("{\n    return single(2);\n}", "{ return single(2); }")
BOTH = "return add(2, 5); <- (left,right)"
ONE = "return single(2); <- (amount)"


def prepare(root, env):
    (root / ".clangd").write_text("InlayHints:\n  Enabled: Yes\n  ParameterNames: Yes\n")


def run(exe, reference, clangd, sync, formatting):
    options = [*server_options(clangd, sync), "plugin_config.inlay_hints.parameter_hints=true"]
    if not formatting:
        options.append("formatting.on_save=false")
    with first_launch(exe, reference, options=options, name="demo.c", content=SOURCE,
                      enable_plugins=("inlay_hints",), prepare=prepare) as (ed, _):
        path = Path(ed.env["HOME"]) / "demo.c"
        frames = []
        steps = [("q", BOTH, None), ("3j", BOTH, None), ("^Creturn single(2);\x1b", ONE, None)]
        if formatting:
            # Formatting and the user's change are separate undo units.
            steps.extend([(":w\r", "} <- (amount)", FORMATTED), ("u", ONE, None)])
        else:
            steps.append((":w\r", ONE, EDITED))
        steps.extend([("u", BOTH, None), (":w!\r" if formatting else ":w\r", BOTH, SOURCE)])
        for keys, label, saved in steps:
            row = 3 if saved == FORMATTED else 4
            ed.send(keys, frame=False)
            ed.wait(lambda: label in ed.lines.get(row, "") and " NORMAL " in ed.lines.get(ed.rows-1, ""), timeout=12)
            if saved is not None:
                ed.wait(lambda: path.read_bytes() == saved.encode())
            settle(ed, 0.38)
            assert label in ed.lines[row], (keys, ed.screen)
            frames.append(saved_grid(ed, path))
        return frames


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("--clangd", default="clangd")
    parser.add_argument("--sync", action="store_true")
    args = parser.parse_args()
    command = shutil.which(args.clangd)
    if not command:
        parser.error("Supply an installed clangd with --clangd")
    original, port = [], []
    for formatting in (False, True):
        original.extend(run(args.red.resolve(), True, command, args.sync, formatting))
        port.extend(run(BINARY, False, command, args.sync, formatting))
    failed = 0
    for i, (left, right) in enumerate(zip(original, port, strict=True)):
        if reason := difference(left, right):
            print(i, reason)
            failed += 1
    print(f"{len(port)-failed}/{len(port)} clangd parameter hint screens and four exact saves.")
    if failed:
        raise SystemExit(1)
