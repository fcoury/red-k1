"""Compare real Vim scroll commands, source positions and wheel input."""

import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from helix_language import settle
from terminal_views import difference, grid, styled_cells
from welcome import BINARY, first_launch

UP = "\x19"
DOWN = "\x1be"
PAGE_UP = "\x1b[5~"
PAGE_DOWN = "\x1b[6~"
SIZE = (80, 12)
WALK = [SIZE, "24G", UP, "2" + UP, DOWN, "4" + DOWN, "gg", UP, "G", DOWN]
BOUNDS = [SIZE, DOWN, "4" + DOWN, "3" + UP, "20" + UP, "31G", "60" + DOWN, "3" + UP]
SCREEN = [SIZE, "24G", "H", "3H", "L", "3L", "M", "\x0f", "\t"]
WRAP = [(28, 12), DOWN, DOWN, "3" + DOWN, "2" + UP, "4" + UP, "6" + DOWN]
CASES = {
    "margin-first": [(80, 24), "19j", "2H", "20j", "H", "gg", "21j", "2H"],
    "margin-last": [(80, 24), "75j", "H", "gg", "75j", "L", "G", "2H", "M"],
    "margin-last-small": [(54, 12), "75j", "H", "L", "gg", "76j", "2H", "3L"],
    "jump-wrap-top": [(46, 16), "j", "gj", "G", "gg"],
    "jump-wrap-count": [(46, 16), "2gj", "G", "2gg"],
    "jump-wrap-mapped": [(46, 16), "j", "gj", "G", "\x18"],
    "jump-top-mapped": [(46, 16), "j", "4l", "\x18"],
    "short-middle": [(62, 8), "\x06", "\x06", "\x02", "\x02", "20G", "\x06", "\x02"],
    "short-wrapped": [(62, 8), "\x06", "\x02", "20G", (62, 6), "\x06", "\x02", "12G", (62, 12), "j"],
    "fit-height": [(62, 18), "32G", (62, 11), (62, 9), (62, 6), (62, 14), "j", "4k"],
    "short-even": [(52, 6), "\x06", "\x02", (52, 4), "\x06", "\x02", (52, 10), "\x06"],
    "line": WALK,
    "gutter": [SIZE, "G", "gg", "4j", "7l", DOWN, UP, "G"],
    "gutter-no-newline": [SIZE, "G", "gg", "4j", "7l", DOWN, UP, "G"],
    "wrap": WALK,
    "bounds": BOUNDS,
    "bounds-wrap": BOUNDS,
    "no-margin": [SIZE, "6j", DOWN, "3" + DOWN, "6" + DOWN, "5" + UP, "18" + UP, "gg", DOWN],
    "goal": [SIZE, "24G", "6l", "3" + DOWN, DOWN, "5" + UP, UP, "k", "j", "l", "8" + DOWN],
    "remap": [SIZE, "5j", "2\x18", "\x18", "\x19", "4\x18"],
    "half": [SIZE, "3\x04", "3", "\x04", "\x15", "\x04", "\x04", "\x15"],
    "soft": WRAP,
    "tab": WRAP,
    "view": SCREEN,
    "view-wrap": [(28, 12), "H", "2H", "L", "3L", "M", DOWN, "H", "2H", "3L"],
    "short": [SIZE, "M", "H", "L", "3H", "4L", "gg", "99L"],
    "full": [SIZE, PAGE_DOWN, PAGE_DOWN, PAGE_UP, "2" + PAGE_DOWN, "G", PAGE_UP, PAGE_UP],
    "ctrl": [SIZE, "\x06", "\x06", "\x02", "6j", "\x06", "\x02"],
    "horizontal": [(30, 12), "j", "25l", "zh", "zl", "zL", "zH", "zs", "ze", "0", "$"],
    "vertical": [SIZE, "24G", "zt", "zb", "zz", "4j", "zb", "zt", "M"],
    "split": [SIZE, ":vsplit\r", "8j", "2" + DOWN, "\x17w", "2" + UP, "5" + DOWN, "\x17w", "3" + UP, "\x17c"],
    "bar": [SIZE, "18G", DOWN, "2" + DOWN, "5" + UP, "gg", DOWN, "G", UP],
}
WHEEL_UP = "\x1b[<64;13;5M"
WHEEL_DOWN = "\x1b[<65;13;5M"
WHEEL = [SIZE, "24G", WHEEL_UP, WHEEL_DOWN, WHEEL_DOWN, WHEEL_DOWN, WHEEL_UP, "G", WHEEL_DOWN, WHEEL_UP]
EXTRA = {
    "history": [SIZE, "80G", "15G", "2G", "\x0f", "\x0f", "\t", "\t", "79G", "gg", "\x0f", "\x0f"],
    "center": [SIZE, "1G", "2G", "4G", "40G", "76G", "77G", "78G", "79G", "80G", "81G", "9999G"],
    "page-high": [SIZE, "12G", "2\x06", "3\x02", "G", "\x06", "\x02", "\x02", "gg", "\x02"],
    "page-small": [SIZE, "\x06", "\x02", "G", "\x02", "2G", "\x06"],
    "walk": [
        SIZE,
        "24G",
        "20" + UP,
        DOWN,
        DOWN,
        UP,
        "3" + DOWN,
        "3" + UP,
        "20" + DOWN,
        "20" + DOWN,
        "20" + DOWN,
        "20" + DOWN,
    ],
    "page-goal": [SIZE, "5l", "\x06", "\x06", "\x02", "\x02", "2\x06", "3\x02"],
    "remap-amount": [SIZE, "9j", "\x18", "3\x18", "\x18", "2\x19", DOWN],
    "huge": [SIZE, "802" + DOWN, "900" + UP, "125" + DOWN, "257" + UP],
    "jump-emoji": [SIZE, "j", "2l", "G", "gg", "j", "3G", "k", "99G"],
    "jump-tab": [SIZE, "2j", "2l", "gg", "j", "G", "3G", "gg"],
    "jump-into-wide": [SIZE, "3l", "2G", "j", "G", "gg", "3G"],
    "jump-through-short": [SIZE, "5l", "4G", "G", "gg", "k", "3j", "G"],
    "jump-combining": [SIZE, "4j", "3l", "gg", "5G", "6G", "2G"],
    "jump-gg": [SIZE, "j", "2l", "gg", "j", "2l", "gg", "\x0f", "\t"],
    "jump-center": [(46, 7), "j", "2l", "12G", "3G", "gg", "G", "1G"],
    "goal-wide": [(34, 9), "9l", DOWN, "3" + DOWN, UP, "5" + DOWN, "4" + UP, UP],
    "wheel": WHEEL,
    "wheel-off": WHEEL,
    "wheel-many": [SIZE, "4j", WHEEL_DOWN * 2, WHEEL_DOWN * 3, WHEEL_UP * 4, "k", WHEEL_DOWN],
    "wheel-zero": WHEEL,
    "wheel-step": WHEEL,
    "wheel-long": [(28, 12), WHEEL_DOWN, WHEEL_DOWN, WHEEL_UP, WHEEL_UP, WHEEL_DOWN, "l", WHEEL_UP],
    "wheel-split": [SIZE, ":vsplit\r", "11j", WHEEL_DOWN, WHEEL_DOWN, "\x17w", "k", WHEEL_UP, "\x17c"],
    "wheel-insert": [SIZE, "9j", "i", WHEEL_DOWN, WHEEL_DOWN, WHEEL_UP, "\x1b"],
}
CASES.update(EXTRA)


def configuration(name):
    options = ["key_hints.enabled=false", "scrolloff=" + str(0 if name == "no-margin" else 3)]
    wrapped = name in ("wrap", "bounds-wrap", "bar", "soft", "tab", "view-wrap", "short-wrapped")
    if name.startswith(("jump-wrap-", "margin-")):
        wrapped = True
    if name.startswith("wheel") and name != "wheel-off":
        wrapped = True
    options.append("wrap=" + str(wrapped).lower())
    if name in ("wheel-zero", "wheel-step"):
        options.append("mouse_scroll_lines=" + ("0" if name == "wheel-zero" else "2"))
    if name in ("remap", "remap-amount"):
        amount = 4 if name == "remap-amount" else 0
        options.append(f'keys.normal."Ctrl-x"={{ ScrollLineDown={amount} }}')
    text = "".join(" " * ((i % 4) * 2) + f"row {i:02} abcdefg\n" for i in range(1, 81))
    if name == "gutter":
        text = "".join(text.splitlines(keepends=True)[:8])
    if name == "gutter-no-newline":
        text = "\n".join(text.splitlines()[:9])
    if name in ("soft", "view-wrap", "tab", "wheel-long"):
        prefix = "\t" if name == "tab" else ""
        text = prefix + "".join(f"{i:02}abc" for i in range(35)) + "\n" + text
    if name == "goal-wide":
        text = ("a👋bcdefghijklmn\näb\n0123456789xyz\n  \n\n" + "\twhat\n" * 2) * 12
    if name in ("short", "page-small"):
        text = "one\n  two\n    three\nend\n"
    if name == "horizontal":
        text = "first\n" + "".join(f"{i:02}abc" for i in range(32)) + "\n"
    if name.startswith("jump-"):
        text = "abcdefghijk\nπ🌊 and e\u0301\na\tbcd\nx\ne\u0301猫🐟abcd\n" + "12345678\n" * 15
    if name.startswith("jump-wrap-"):
        text = (("many words " * 13).rstrip() + "\n") * 4
    if name.endswith("-mapped"):
        options.append('keys.normal."Ctrl-x"="MoveToTop"')
    plugins = ("barbecue", "indent_guides") if name == "bar" else ()
    return options, text, plugins


def run(exe, reference, name):
    options, text, plugins = configuration(name)
    with first_launch(exe, reference, options=options, name="rows.txt", content=text, enable_plugins=plugins) as (
        ed,
        cfg,
    ):
        ed.send("q")
        ed.wait(lambda: "Take the guided tour" not in ed.screen)
        if plugins:
            ed.wait(lambda: "rows.txt" in ed.lines.get(1, ""))
        frames = []
        for step in CASES[name]:
            if isinstance(step, tuple):
                ed.resize(*step)
            else:
                ed.send(step, frame=False)
            settle(ed, 0.3 if plugins else 0.15)
            frames.append((*grid(ed), styled_cells(ed)))
        if name == "half":
            # Typing the next count must not pull the caret into the scrolloff margin.
            assert [frame[0][0][:4].strip() for frame in frames[:4]] == ["1", "4", "4", "7"]
        if name == "full":
            # The physical Page keys have no Vim binding. The pending 2 still reaches G.
            assert "2:1" in frames[5][0][-2]
        if name == "wheel-zero":
            assert all(f == frames[1] for f in frames[2:7])
        writes = []
        if name.startswith("jump-"):
            path = cfg.parent.parent / "rows.txt"
            for edit in ("rQ", "u"):
                ed.send(edit, frame=False)
                settle(ed, 0.09)
                ed.send(":w\r", frame=False)
                ed.saved(path)
                writes.append(path.read_bytes())
            assert writes[0] != writes[-1] == text.encode(), (name, writes)
        return frames, writes


def compare(red, names):
    total = failed = saves = mismatched_saves = 0
    for name in names:
        before, expected = run(red, True, name)
        after, actual = run(BINARY, False, name)
        if expected != actual:
            print(name, "edited or restored bytes differ", expected, actual)
            mismatched_saves += sum(a != b for a, b in zip(expected, actual, strict=True))
        saves += len(expected)
        for step, a, b in zip(CASES[name], before, after, strict=True):
            total += 1
            if diff := difference(a, b):
                failed += 1
                print(f"{name} {step!r} {diff}")
    print(f"{total-failed}/{total} styled scrolling screens, {saves-mismatched_saves}/{saves} saves matched.")
    return not (failed or mismatched_saves)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    args = parser.parse_args()
    if not compare(args.red.resolve(), args.cases or CASES):
        raise SystemExit(1)
