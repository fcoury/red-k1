"""Compare the whole visible terminal and cursor through a live pane workflow."""

import argparse
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from git_dashboard import settle
from terminal_views import difference, grid, styled_cells
from welcome import BINARY, first_launch

PANE = "\x17"
STEPS = [
    "q", PANE + "v", PANE + ">", PANE + "r", "h", "l", "\x1b",
    PANE + "_", PANE + "=", PANE + "z", PANE + "z", PANE + "H", PANE + "s",
    PANE + "r", "j", "k", "\r", PANE + "c", PANE + "o",
    PANE + "v", "\x1b[<0;48;3M", "\x1b[<32;61;4M", "\x1b[<0;61;4m",
    (119, 31), PANE + "s", PANE + "K", PANE + "=", PANE + "w", PANE + "o",
]


ESC, ENTER = "\x1b", "\r"
LEFT, UP, RIGHT, DOWN = (ESC + "[" + s for s in "DACB")
V, H, R, NEXT = (PANE + c for c in "vsrw")
BALANCE = PANE + "="


def drag(x, y, dx, dy):
    return [f"{ESC}[<0;{x};{y}M", f"{ESC}[<32;{dx};{dy}M", f"{ESC}[<0;{dx};{dy}m"]


CASES = {
    "workflow": STEPS[1:],
    "none": [R, ESC, PANE + "_", BALANCE, PANE + "z", PANE + "H"],
    "left": [V, NEXT, R, "l", "l", LEFT, ESC, PANE + ">", PANE + "<", BALANCE],
    "right": [V, R, LEFT, RIGHT, "l", "h", ENTER, PANE + ">", PANE + "<", BALANCE],
    "above": [H, NEXT, R, "j", "k", UP, DOWN, ESC, PANE + "+", PANE + "-", BALANCE],
    "below": [H, R, UP, DOWN, "k", "j", ENTER, PANE + "+", PANE + "-", BALANCE],
    "corner": [H, V, R, "l", "l", "h", "j", "k", ESC, PANE + "H", BALANCE],
    "nested": [V, V, NEXT, R, "h", "l", RIGHT, ENTER, NEXT, PANE + "<", BALANCE],
    "three": [V, H, V, PANE + "w", R, "l", "h", "j", "k", ESC, PANE + "o"],
    "cross": [V, H, PANE + "h", H, R, RIGHT, DOWN, ESC, BALANCE],
    "tiny": [(23, 9), V, H, R, "h", "l", "j", "k", ESC, BALANCE],
    "narrow": [(40, 12), H, V, R, "l", "h", "j", "k", ESC, BALANCE],
    "odd": [(103, 31), V, H, R, "l", "h", "j", "k", ESC, BALANCE],
    "light": [V, H, R, LEFT, DOWN, ESC, PANE + "_", BALANCE, PANE + "o"],
    "ascii": [V, H, R, LEFT, DOWN, ESC, PANE + "_", BALANCE, PANE + "o"],
    "vertical-drag": [V, *drag(48, 4, 66, 6), PANE + "w", BALANCE, *drag(48, 3, 7, 6)],
    "horizontal-drag": [H, *drag(32, 12, 40, 6), PANE + "w", BALANCE, *drag(12, 12, 9, 24)],
    "extreme": [V, *drag(48, 3, 96, 5), BALANCE, *drag(48, 4, 1, 2), PANE + "o"],
    "focus": [V, R, "h", ESC + "[O", ESC + "[I", PANE + "w", PANE + "o"],
    "cancel": [V, R, (110, 30), PANE + "w", R, ESC],
    "drag-focus": [V, ESC + "[<0;48;3M", ESC + "[O", ESC + "[I",
                   ESC + "[<32;70;4M", ESC + "[<0;70;4m", BALANCE],
    "drag-resize": [V, ESC + "[<0;48;3M", (104, 33), ESC + "[<32;70;4M", ESC + "[<0;70;4m"],
}


def run(exe, reference, home, name):
    options = {"light": ["theme=red-light.json"], "ascii": ["window_borders_ascii=true"]}
    results = []
    with first_launch(exe, reference, home=home, options=options.get(name, [])) as (ed, _):
        for key in ["q", *CASES[name]]:
            if isinstance(key, tuple):
                ed.resize(*key)
            else:
                ed.send(key, frame=False)
            settle(ed, 0.20 if isinstance(key, tuple) else 0.12)
            if name == "workflow":
                assert ed.cursor is not None, (key, ed.screen, ed.native_cursor)
            results.append((*grid(ed), styled_cells(ed)))
    return results


def compare(red, names):
    failures = count = 0
    for name in names:
        with tempfile.TemporaryDirectory(prefix="rk-win-", dir="/tmp") as tmp:
            folder = Path(tmp).resolve() / "home"
            old = run(red, True, folder, name)
            folder.rename(folder.with_name("original"))
            new = run(BINARY, False, folder, name)
            for i, (left, right) in enumerate(zip(old, new, strict=True)):
                count += 1
                if diff := difference(left, right):
                    failures += 1
                    print(name, i, repr((["q", *CASES[name]])[i]), diff)
    print(f"{count-failures}/{count} styled pane screens and cursor positions matched.")
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    args = parser.parse_args()
    compare(args.red.resolve(), args.cases or CASES)
