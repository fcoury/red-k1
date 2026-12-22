"""Check the visible Vim edit target and Helix navigation over eight kinds of line break."""

import argparse
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from git_dashboard import BINARY, first_launch, settle
from terminal_views import difference, saved_grid

BREAKS = {"lf": "\n", "crlf": "\r\n", "cr": "\r", "vt": "\v", "ff": "\f",
          "nel": "\u0085", "ls": "\u2028", "ps": "\u2029"}
CASES = {f"{mode}-{kind}": (mode, end) for mode in ("vim", "helix") for kind, end in BREAKS.items()}
SAVE = ":w\r"


def run(exe, reference, home, mode, end, visible=False):
    original = end.join(("ab", "cd", "ef")) + "\n"
    path = home / "sample.txt"
    options = ["key_hints.enabled=false", "formatting.on_save=false", f"editing_model={mode}"]
    # Red #549. Approach d directly, then put the cursor back on c so the
    # second run supplies the actual styled cells for the corrected target.
    keys = ("j", "l", "x0") if visible else ("j", "$", "x")
    if mode == "helix":
        keys = ("j", "l", "rZ")
    frames, writes = [], []
    with first_launch(exe, reference, home=home, name=path.name, content=original, options=options) as (ed, _):
        ed.send("q")
        ed.wait(lambda: "Take the guided tour" not in ed.screen)
        settle(ed, 0.13)
        frames.append(saved_grid(ed, path))
        for step in (*keys, SAVE, "u", SAVE):
            before = ed.frames
            ed.send(step, frame=False)
            if step == SAVE:
                ed.wait(lambda: ed.frames > before and "written" in ed.lines.get(ed.rows, ""))
                writes.append(path.read_bytes())
            settle(ed, 0.14)
            frames.append(saved_grid(ed, path))
    assert writes[1] == original.encode(), (mode, end, writes)
    if mode == "helix":
        # Felix counts LF for vertical moves. When the only LF ends the
        # file, j reaches the last empty row and rZ has no selection to edit.
        expected = original.replace("cd", "cZ") if end.endswith("\n") else original
    elif reference and not visible and end != "\n":
        assert frames[2][0][-2].endswith("2:3")
        assert frames[2][1] == ((7, 2) if end in ("\u2028", "\u2029") else (6, 2))
        expected = original if end == "\r\n" else f"ab{end}cdef\n"
    else:
        assert frames[2][0][-2].endswith("2:2") and frames[2][1] == (6, 2)
        assert frames[2][0][1][5] == "d"
        assert frames[3][0][-2].endswith("2:1") and frames[3][1] == (5, 2)
        expected = original.replace("cd", "c")
    assert writes[0] == expected.encode(), (mode, end, writes)
    return frames, writes


def compare(red, names):
    shared = corrected = writes = 0
    for name in names:
        mode, end = CASES[name]
        with tempfile.TemporaryDirectory(prefix="rk-lines-", dir="/tmp") as tmp:
            home = Path(tmp).resolve() / "home"
            old, original = run(red, True, home, mode, end)
            home.rename(home.with_name("rust"))
            expected, target = old, original
            if mode == "vim" and end != "\n":
                expected, target = run(red, True, home, mode, end, visible=True)
                home.rename(home.with_name("target"))
                assert old[:2] == expected[:2] and original[0] != target[0]
            actual, files = run(BINARY, False, home, mode, end)
            assert target == files, name
            writes += len(files)
            for i, (raw, a, b) in enumerate(zip(old, expected, actual, strict=True)):
                assert a == b, (name, i, difference(a, b))
                if raw == b:
                    shared += 1
                else:
                    corrected += 1
    print(f"{shared} shared grids, {corrected} corrected Vim grids, {writes} saves including undo.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    args = parser.parse_args()
    compare(args.red.resolve(), args.cases or CASES)
