"""Check Vim repeat, both saves, and both independent undo steps in real terminals."""

import argparse
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from editor_views import check_shift_cursor
from terminal_views import difference, saved_grid
from vim_objects import BINARY, ESC, first_launch, settle

BS, BLOCK = "\x7f", "\x16"
LINES = "abcd\nefgh\nijkl\nmnop\n"
SHIFT = "  abcd\n   efghij\n0123456789\nmore text\n"
SAVE = ":w!\r"
# Each history produces two independently undoable edits. Saving after
# the initial shift resets the preferred column before the next move.
CASES = {
    "direct": ("abc\ndef", ["x"], ["j."], "bc\nef"),
    "insert": ("one\ntwo", ["iX", ESC], ["j."], "Xone\nXtwo"),
    "period": ("one\ntwo", ["i.foo", ESC], ["j."], ".fooone\ntw.fooo"),
    "replace": ("ab\ncd", ["r."], ["j."], ".b\n.d"),
    "find": ("a.b\nc.d", ["df."], ["j."], "b\nd"),
    "operator": ("alpha beta\ngamma delta", ["dw"], ["j."], "beta\ndelta"),
    "count": ("abcdef", ["x"], ["2."], "def"),
    "failed": ("a\n\nbc", ["x"], ["jxj."], "\n\nc"),
    "object": ("alpha beta\ngamma delta", ["diw"], ["j."], " beta\n delta"),
    "replace-count": (LINES, ["3rX"], ["j.", "0."], "XXXd\nXXXh\nijkl\nmnop\n"),
    "paste": ("one\ntwo\nthree\nfour", ["yyjp"], ["j."], "one\ntwo\none\nthree\none\nfour"),
    "join": ("one\n  two\nthree\n  four", ["J"], ["j."], "one two\nthree four"),
    "backwards": (LINES, ["lvhd"], ["3G0."], "cd\nefgh\nkl\nmnop\n"),
    "backwards-case": (LINES, ["lvhU"], ["3G0."], "ABcd\nefgh\nIJkl\nmnop\n"),
    "change": (LINES, ["lvhcZ", ESC], ["3G0."], "Zcd\nefgh\nZkl\nmnop\n"),
    "line-change": (LINES, ["VjcX", ESC], ["j0."], "X\nX\n"),
    "block": ("a\nb\nc\nd", [BLOCK, "jIX", ESC], ["jj."], "Xa\nXb\nXc\nXd"),
    "block-end": (LINES, [BLOCK, "jlA!", ESC], ["3G0."], "ab!cd\nef!gh\nij!kl\nmn!op\n"),
    "block-delete": (LINES, [BLOCK, "jld"], ["3G0."], "cd\ngh\nkl\nop\n"),
    "block-case": (LINES, [BLOCK, "jl~"], ["3G0."], "ABcd\nEFgh\nIJkl\nMNop\n"),
    "block-replace": (LINES, [BLOCK, "jlrZ"], ["3G0."], "ZZcd\nZZgh\nZZkl\nZZop\n"),
    "shift-lines": (LINES, ["Vj>"], ["2j."], "    abcd\n    efgh\n    ijkl\n    mnop\n"),
    "shift-back": (LINES, ["jVk>"], ["j."], "    abcd\n        efgh\n    ijkl\nmnop\n"),
    "shift-level": (LINES, ["Vj>"], ["2j2."], "    abcd\n    efgh\n        ijkl\n        mnop\n"),
    "shift-motion": (SHIFT, ["2l>>"], ["jrx"], "      abcd\nx  efghij\n0123456789\nmore text\n"),
    "open-above": (LINES, ["O+", ESC], ["j2."], "+\n+\n+\nabcd\nefgh\nijkl\nmnop\n"),
    "open-below": (LINES, ["2o+", ESC], ["j."], "abcd\n+\n+\nefgh\n+\n+\nijkl\nmnop\n"),
    "break": ("a\n  b\n    c\n", ["jA\rx", ESC], ["j."], "a\n  b\n  x\n    c\n  x\n"),
    "tab": ("word\n  abc\n", ["i\t", ESC], ["j."], "    word\n  a    bc\n"),
    "erase": ("abc\ndef", ["i", BS, "X", ESC], ["j."], "Xabc\nXdef"),
    "erase-count": ("abc\ndef", ["2a", BS, "hi", ESC], ["j."], "hihibc\ndehihi"),
    "unicode": ("α🌊π éë\n水波β 🏔x\n", ["lrλ"], ["j."], "αλπ éë\nλ波β 🏔x\n"),
}


def run(exe, reference, home, name):
    source, first, repeat, expected = CASES[name]
    frames, writes = [], []
    options = ["key_hints.enabled=false", "completion.auto_trigger=false", "formatting.on_save=false"]
    with first_launch(exe, reference, name="file.txt", home=home, options=options, content=source) as (ed, _):
        path = home / "file.txt"
        ed.send("q")
        ed.sees("NORMAL")
        for key in (*first, SAVE, *repeat, SAVE, "u", SAVE, "u", SAVE):
            before = ed.frames
            ed.send(key, frame=False)
            if key == SAVE:
                # A count can leave the preceding write notice on screen.
                previous = writes[-1] if writes else source.encode()
                ed.wait(lambda: ed.frames > before and path.read_bytes() != previous)
                ed.saved(path)
                writes.append(path.read_bytes())
            settle(ed, 0.13)
            frames.append(saved_grid(ed, path))
        assert writes[0] == writes[2] and writes[3] == source.encode(), (name, reference, writes)
        assert writes[1] == expected.encode(), (name, reference, writes)
    return frames, writes


def compare(red, names, strict):
    total = mismatches = saved = corrected = 0
    for name in names:
        with tempfile.TemporaryDirectory(dir="/tmp", prefix="rk-repeat-") as tmp:
            home = Path(tmp).resolve() / "work"
            old, wanted = run(red, True, home, name)
            home.rename(home.with_name("reference"))
            new, actual = run(BINARY, False, home, name)
            assert wanted == actual, (name, wanted, actual)
            saved += len(wanted)
            for step, (a, b) in enumerate(zip(old, new, strict=True)):
                if not strict and name == "shift-motion" and step == 0 and a != b:
                    check_shift_cursor(a, b, (7, 1))
                    corrected += 1
                    continue
                total += 1
                if diff := difference(a, b):
                    mismatches += 1
                    print(name, step, diff)
    if corrected:
        print(f"Verified {corrected} separate Vim cursor check (#535).")
    print(f"{total - mismatches}/{total} repeat grids and {saved}/{saved} saves matched.")
    if mismatches:
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    parser.add_argument("--strict", action="store_true")
    args = parser.parse_args()
    compare(args.red.resolve(), args.cases or CASES, args.strict)
