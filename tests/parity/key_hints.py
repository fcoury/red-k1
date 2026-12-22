"""Compare delayed keymap popups and the prefixes that dismiss them."""

import argparse
from pathlib import Path
import re
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from terminal_views import difference, menu_grid
from welcome import BINARY, first_launch


TEXT = "alpha\nsecond\nthird\nfour\nfive\nsix\nseven\neight\nnine\nten\n"
BOX = re.compile(r"╭[^╮]*╮|│[^│]*│|╰[^╯]*╯")
WINDOW = "\x17"
ESC = "\x1b"
MOVE = "\x1b[<35;9;2M"
COMMON = [" ", "g", WINDOW, "z"]
BINDINGS = [
    'keys.normal.Q.u="Undo"', 'keys.normal.Q.z.S="Save"',
    'keys.normal.g.T="MoveToTop"', 'keys.normal." ".p="MoveDown"',
]
# Each prefix starts from Normal. A second Escape leaves a visual selection.
CASES = {
    "normal": ([], [*COMMON, " h", " c", " e", " ]", " [", "3g", "[", "]",
                    "v ", "vg", "V ", "\x16 "]),
    "operators": ([], ["d", ">", "<", "m", "f", "y", "dg", "u", "gc", "ci", "r", " z"]),
    "bindings": (BINDINGS, ["Q", "Qz", "g", " "]),
    "markdown": ([], COMMON),
    "light": (['theme="red-light.json"'], COMMON),
    "disabled": (["key_hints.enabled=false"], COMMON),
    "compact": ([], ["g", WINDOW, " ", " h"]),
    "helix": (['editing_model="helix"'], [" ", WINDOW, " w", " z", " o", " B",
                                        WINDOW + "n", WINDOW + "e", "g"]),
}


def settle(ed, seconds=0.115):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        ed.pump()
    assert ed.proc.poll() is None


def snapshot(ed, visible):
    assert ("· keymaps" in ed.screen) == visible, ed.screen
    frame = menu_grid(ed, BOX)
    assert bool(frame[-1]) == visible, ed.screen
    return frame


def timed(ed):
    # Both a pending prefix and an already visible popup survive the mouse.
    ed.send("g")
    ed.send(MOVE, frame=False)
    settle(ed, 0.045)
    yield "before delay", snapshot(ed, False)
    ed.sees("g · keymaps")
    yield "after delay", snapshot(ed, True)
    ed.send(MOVE, frame=False)
    settle(ed)
    yield "pointer", snapshot(ed, True)
    ed.send("g", frame=False)
    settle(ed)
    yield "continuation", snapshot(ed, False)
    ed.send("gg", frame=False)
    settle(ed, 0.45)
    yield "fast continuation", snapshot(ed, False)
    ed.send(" ", frame=False)
    ed.sees("Space · keymaps")
    ed.resize(29, 8)
    ed.sees("4/33")
    yield "resize", snapshot(ed, True)
    ed.send(ESC, frame=False)
    settle(ed)
    yield "cancel", snapshot(ed, False)


def counts(ed):
    # Host key groups and editing operators have different cancellation rules.
    for command in ["2g", "2 ", "2" + WINDOW, "2d", "2z", "2[", "2Qz", "2 h", "2 e",
                    "vg", "v ", "Vg"]:
        for key in (command, ESC, "j"):
            ed.send(key, frame=False)
            settle(ed, 0.17)
            yield (command, key), menu_grid(ed, BOX)
        if not ed.lines[ed.rows - 1].startswith(" NORMAL "):
            ed.send(ESC, frame=False)
            settle(ed)
        ed.send("gg", frame=False)
        settle(ed)


def trial(exe, reference, case):
    name = "demo.md" if case == "markdown" else "demo.txt"
    opts, keys = CASES.get(case, (BINDINGS if case == 'counts' else [], []))
    delay = 350 if case == "timing" else 60
    with first_launch(exe, reference, name=name, content=TEXT,
                      options=[*opts, f"key_hints.delay_ms={delay}"]) as (ed, _):
        ed.send("q")
        ed.wait(lambda: "Take the guided tour" not in ed.screen)
        if case == "timing":
            return list(timed(ed))
        if case == "counts":
            return list(counts(ed))
        if case == "compact":
            ed.resize(29, 8)
            settle(ed)
        frames = []
        for key in keys:
            ed.send(key, frame=False)
            visible = case not in ("operators", "disabled") and (case, key) != ("helix", "g")
            if visible:
                ed.sees("· keymaps")
            else:
                settle(ed, 0.19)
            frames.append((key, snapshot(ed, visible)))
            ed.send(ESC, frame=False)
            settle(ed)
            if case == "normal" and key.startswith(("v", "V", "\x16")):
                ed.send(ESC, frame=False)
                settle(ed)
        return frames


def compare(red, cases):
    total = failed = styled = 0
    for case in cases:
        rust = trial(red, True, case)
        k1 = trial(BINARY, False, case)
        for (key, old), (step, new) in zip(rust, k1, strict=True):
            assert step == key
            total += 1
            if diff := difference(old, new):
                print(f"{case} {key!r} {diff}")
                failed += 1
            elif old[-1]:
                styled += 1
    print(f"{total - failed}/{total} keymap screens matched including {styled} styled popups.")
    return failed == 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    args = parser.parse_args()
    if not compare(args.red.resolve(), args.cases or ["timing", "counts", *CASES]):
        raise SystemExit(1)
