"""Check what :set accepts and whether a rejected command changes the editor."""

import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from helix_language import settle
from terminal_views import difference, saved_grid
from welcome import BINARY, first_launch

ESC = "\x1b"
TEXT = "first\n  second\nlong " + "word " * 25 + "\nlast\n"
VALID = ["j", ":set rnu", "j", ":set nornu", ":set relativenumber", "k", ":set norelativenumber"]
UNSUPPORTED = [":set", ":set number", ESC, ":set nonu", ":set wrap?", ":set nowrap", ":set rnu!", ":set rnu?"]
SAVE = ":w!"
CASES = {
    "vim": [*VALID, *UNSUPPORTED],
    "helix": [*VALID, *UNSUPPORTED],
    "syntax": [":se rnu", ":set nornu", ":set! rnu", ":set NO", ":set x=y", ':set "foo"', ":set rnu nornu"],
    "multiple": [":set rnu nowrap", "j", ":set nu rnu", ":set norelativenumber rnu", ":set  rnu  ", "k"],
    "wrap": [":wrap", ":set wrap!", ":nowrap", ":set wrap", ":wrap", ":set nowrap", "gW", "gW"],
    "indent": [":set tabstop=2", ":set noet", "A\tZ", ESC, SAVE, "u", SAVE],
    "buffer": [":set ro", "iZ", ESC, SAVE, "u", SAVE],
}


def run(exe, reference, case):
    options = ["key_hints.enabled=false"]
    if case == "helix":
        options.append("editing_model=helix")
    with first_launch(exe, reference, name="rows.txt", content=TEXT, options=options) as (ed, cfg):
        source = cfg.parents[1] / "rows.txt"
        ed.send("q")
        ed.wait(lambda: "Take the guided tour" not in ed.screen)
        screens, writes = [], []
        for step in CASES[case]:
            ed.send(step + "\r" if step.startswith(":") else step, frame=False)
            settle(ed, 0.16)
            if step == SAVE:
                writes.append(source.read_bytes())
            screens.append(saved_grid(ed, source))
        if writes:
            assert writes[0] != writes[1] and writes[1] == TEXT.encode()
        return screens, writes


def compare(red, names):
    screens = failures = saves = 0
    for name in names:
        old, expected = run(red, True, name)
        new, actual = run(BINARY, False, name)
        assert actual == expected, (name, expected, actual)
        saves += len(expected)
        for key, a, b in zip(CASES[name], old, new, strict=True):
            screens += 1
            if diff := difference(a, b):
                print(f"{name} {key!r} {diff}")
                failures += 1
    print(f"{screens-failures}/{screens} styled option screens and {saves} saves matched.")
    return not failures


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    args = parser.parse_args()
    if not compare(args.red.resolve(), args.cases or CASES):
        raise SystemExit(1)
