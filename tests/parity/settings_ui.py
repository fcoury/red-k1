"""Compare status-line previews, cancellation and exact persisted TOML."""

import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from helix_views import ESC, click, pointer
from terminal_views import STYLE, capture, difference, grid
from welcome import BINARY, first_launch


def preview(exe, reference):
    with first_launch(exe, reference) as (ed, cfg):
        ed.send("q")
        path = cfg / "config.toml"
        assert not path.exists()
        ed.send(":statusline\r")
        ed.sees("Statusline Layout")
        ed.sees("Available")
        ed.send("lLK")
        ed.wait(lambda: ed.lines[ed.rows - 1].find("NORMAL") > ed.cols // 2)
        assert not path.exists()
        ed.send("s")
        ed.sees("saved status-line layout")
        saved = path.read_bytes()
        ed.send(":statusline\r")
        ed.sees("Statusline Layout")
        ed.send("x")
        ed.send("\x1b")
        ed.wait(lambda: ("Statusline Layout" not in ed.screen and ed.lines[ed.rows - 1].find("NORMAL") > ed.cols // 2))
        assert path.read_bytes() == saved
        return saved


OPEN = ":statusline\r"
HELP = "\x1bOP"
BACKTAB = "\x1b[Z"
CASES = {
    "preview": [OPEN, "j", "jjjjjj", "h", "H", "K", "L", "x", "\t", ESC],
    "wide": [(129, 31), OPEN, "l", "jj", BACKTAB, "\x03"],
    "narrow": [(49, 17), OPEN, "j", "L", "H", "x", "s"],
    "small": [(31, 10), OPEN, "jj", "l", "jj", "l", "h", "s"],
    "tiny": [(21, 8), OPEN, "j", "L", "x", ESC],
    "resize": [OPEN, "jjjjjjjjj", (64, 13), (38, 7), (16, 6), (96, 24), ESC],
    "pointer": [OPEN, pointer(8, 13, 65), click(43, 12), "lKJs"],
    "light": [OPEN, "l", "h", "H", "jj", "L", "x", ESC],
    "no-icons": [OPEN, "l", "jjj", "x", "l", "L", "s"],
    "help": [OPEN, HELP, ESC, ESC],
    "click-help": [OPEN, click(87, 15), ESC, ESC],
    "click-narrow": [(49, 17), OPEN, "l", click(43, 11), ESC, ESC],
    "click-covered": [(49, 17), OPEN, click(43, 11), ESC, ESC],
    "help-select": [OPEN, "l", HELP, "/select", "\r", "\r", ESC],
    "help-cancel": [OPEN, HELP, "\r", ESC],
    "help-save": [OPEN, "L", HELP, "/save", "\r", "\r", ESC],
    "threshold": [OPEN, (73, 19), (74, 19), (23, 8), "\t", BACKTAB, "j", "l", ESC],
    "help-move": [OPEN, "l", "l", "k", HELP, "/move left", "\r", "\r", ESC],
    "tabs": [(51, 13), OPEN, "l", "l", ESC],
    "remove": [OPEN, "l", "l", "x", "lx", "lx", "l", "l", ESC],
    "arrows": [OPEN, "\x1b[B", "\x1b[C", "\x1b[A", "J", "\x1b[D", "jj", "H", "s"],
    "no-fields": [OPEN, "l", "l", "h", "h", "jj", "L", "s"],
    "ascii": [OPEN, "l", "K", "x", "H", "L", "J", "K", "s"],
    "unicode": [OPEN, "jjjjjjj", "H", "K", "K", "L", "x", ESC],
}
SAVED = {"narrow", "small", "pointer", "no-icons", "help-save", "arrows", "no-fields", "ascii"}


def painted(ed):
    cells = []
    for row in range(1, ed.rows + 1):
        x = 0
        for flags, fg, bg, run in STYLE.findall(ed.ansi_rows[row]):
            for ch in run.decode():
                cells.append((row, x, ch, flags, fg, bg))
                x += 1
        assert x, (row, ed.ansi_rows[row])
    return (*grid(ed), cells)


def layout(exe, reference, case):
    options = ["key_hints.enabled=false"]
    if case == "light":
        options.append("theme=red-light.json")
    if case in ("no-icons", "ascii", "unicode"):
        style = "none" if case == "no-icons" else case
        options.append(f"statusline.icons.style={style}")
    if case == "no-fields":
        options.extend(["statusline.left=[]", "statusline.right=[]"])
    with first_launch(exe, reference, options=options, name="sample.rs", content="fn main() {}\n") as (ed, cfg):
        path = cfg / "config.toml"
        snapshots = []

        def inspect(editor):
            snapshots.append(path.read_bytes() if path.is_file() else None)
            return painted(editor)

        frames = capture(ed, CASES[case], inspect)
        writes = [data for data in snapshots if data is not None]
        assert bool(writes) == (case in SAVED), (case, writes)
        if case in SAVED:
            assert all(data == writes[0] for data in writes)
            assert all(data is None for data in snapshots[: -len(writes)])
        return frames, snapshots


def compare(red, cases):
    passed = total = saves = 0
    for name in cases:
        expected, original = layout(red, True, name)
        actual, saved = layout(BINARY, False, name)
        assert original == saved, (name, original, saved)
        saves += int(saved[-1] is not None)
        for i, (step, before, after) in enumerate(zip(CASES[name], expected, actual, strict=True)):
            total += 1
            diff = difference(before, after)
            if diff:
                print(f"{name} {i} {step!r} {diff}")
            else:
                passed += 1
    print(f"{passed}/{total} styled layout screens and {saves} saved TOML files matched.")
    return passed == total


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    args = parser.parse_args()
    if not args.cases:
        expected = preview(args.red.resolve(), True)
        actual = preview(BINARY, False)
        if expected != actual:
            raise AssertionError((expected, actual))
        print("Both previews, cancellation and the saved status-line TOML matched.")
    if not compare(args.red.resolve(), args.cases or CASES):
        raise SystemExit(1)
