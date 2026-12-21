"""Compare Helix wheel events, selection targets, edits and undo with Rust Red."""

import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from helix_language import settle
from helix_views import pointer, click, ESC
from terminal_views import saved_grid, difference
from welcome import first_launch, BINARY

DOWN = pointer(13, 5, 65)
UP = pointer(13, 5, 64)
SAVE = ":w!\r"
BASE = ["6j", DOWN, DOWN]
CASES = {
    "eight-lines": ["6j", DOWN, DOWN, UP, "20j", "iZ", ESC],
    "no-newline": ["6j", DOWN, DOWN, UP, "20j", "iZ", ESC],
    "fresh": [DOWN, DOWN, "rZ"],
    "fresh-insert": [DOWN, DOWN, "iZ", ESC],
    "top": ["2j", DOWN, UP, "rZ"],
    "top-count": ["6j", "3", DOWN, DOWN, "j", "rZ"],
    "bottom": ["80j", UP, UP, DOWN, "iZ", ESC],
    "primary": ["6j", DOWN, DOWN, DOWN, click(12, 3, alt=True), "rZ"],
    "pending": ["6j", DOWN, DOWN, DOWN, "r", "Z"],
    "jump": ["6j", DOWN, DOWN, DOWN, "25G", "rZ"],
    "small": ["6j", DOWN, DOWN, DOWN, "gj", "rZ"],
    "repeat": ["6j", DOWN, DOWN, "rZ", SAVE, "u", "U"],
    "repeat-far": ["6j", DOWN * 9, "rZ", SAVE, "u", "U"],
    "replace": [*BASE, "rZ"],
    "insert": [*BASE, "iZ", ESC],
    "select": [*BASE, "v", "j", "rZ"],
    "click": [*BASE, DOWN, click(11, 4), "rZ"],
    "far": [*BASE, DOWN * 5, "rZ"],
    "up": ["24j", UP, UP, UP * 4, "rZ"],
    "return": [*BASE, DOWN * 3, UP * 4, UP, "rZ"],
    "move": [*BASE, DOWN * 2, "j", "l", "rZ"],
    "extend": ["6j", "v", "j", DOWN, DOWN, DOWN, "rZ"],
    "extra": ["6j", click(8, 2, alt=True), DOWN, DOWN, DOWN, "rZ"],
    "during": ["6j", "i", DOWN, DOWN, DOWN, "Z", ESC],
    "horizontal": ["6j", "8l", DOWN, DOWN, DOWN, "rZ"],
    "many": ["6j", DOWN * 12, "rZ"],
    "nowrap": [*BASE, DOWN * 29, "rZ"],
    "end": ["79j", DOWN, DOWN, DOWN, UP, "rZ"],
    "split": ["6j", "\x17v", DOWN, DOWN, DOWN, "\x17w", "rZ"],
    "none": [*BASE, "rZ"],
    "narrow": ["6j", DOWN, DOWN, DOWN, UP, "k", "rZ"],
}


def run(exe, reference, name):
    options = [
        "key_hints.enabled=false", "editing_model=helix", "scrolloff=3",
        "wrap=" + str(name != "nowrap").lower(), "completion.auto_trigger=false",
    ]
    if name == "none":
        options.append("mouse_scroll_lines=0")
    text = "".join(" " * ((i % 4) * 2) + f"row {i:02} abcdefg\n" for i in range(1, 81))
    if name == "eight-lines":
        text = "".join(text.splitlines(keepends=True)[:8])
    if name == "no-newline":
        text = "\n".join(text.splitlines()[:9])
    with first_launch(exe, reference, name="rows.txt", content=text, options=options) as (ed, cfg):
        path = cfg.parents[1] / "rows.txt"
        ed.send("q")
        ed.wait(lambda: "Take the guided tour" not in ed.screen)
        ed.resize(22 if name == "narrow" else 80, 12)
        settle(ed)
        frames, saves = [], []
        for step in [*CASES[name], SAVE, "u", SAVE]:
            ed.send(step, frame=False)
            settle(ed, 0.18)
            frames.append(saved_grid(ed, path))
            if step == SAVE:
                saves.append(path.read_bytes())
        assert saves[-1] == text.encode(), (name, saves[-1][:200])
        assert saves[0] != saves[-1], name
        if len(saves) == 3:
            assert saves[0] == saves[1], (name, "redo")
        return frames, saves


# Rust #536. Use the pre-scroll Rust selection and status line as the
# oracle. Only the misplaced caret and its line highlight may be removed.
PAPER = b"16;16;20"
TEXT = b"216;216;222"
INACTIVE = {
    (b"110;110;120", PAPER): (b"60;60;70", PAPER),  # Line number.
    (TEXT, b"22;22;27"): (TEXT, PAPER),
    (PAPER, b"229;72;77"): (TEXT, PAPER),  # Extra block cursor.
    (PAPER, b"242;164;166"): (PAPER, b"241;156;158"),  # Secondary selection.
}


def position(frame):
    return frame[0][-2].rsplit("", 1)[-1].split()[0]


def source_row(frame, line):
    if line == "81":
        # The empty row after the trailing newline has no gutter label.
        previous = source_row(frame, "80")
        return previous + 1 if previous and previous < len(frame[0]) - 2 else None
    return next((y for y, row in enumerate(frame[0][:-2], 1) if row[:5].strip() == line), None)


def corrected(original, before, split):
    rows, cursor, native, cells = original
    target = position(before).split(":")[0]
    old_row = source_row(before, target)
    new_row = source_row(original, target)
    assert old_row is not None and cursor is not None
    status = len(rows) - 1
    restore = {(y, x): style for y, x, *style in before[3] if y in (old_row, status)}
    stale = {cursor[1]}
    # The narrow fixture also wraps the line containing Rust's extra cursor.
    while max(stale) < status - 1:
        following = rows[max(stale)]
        if not following or following[:5].strip():
            break
        stale.add(max(stale) + 1)
    expected = []
    for y, x, ch, flags, fg, bg in cells:
        if y == status:
            expected.append((y, x, *restore[y, x]))
            continue
        if not split or x < 39:
            if y == new_row:
                expected.append((y, x, *restore[old_row, x]))
                continue
            if y in stale:
                fg, bg = INACTIVE.get((fg, bg), (fg, bg))
        expected.append((y, x, ch, flags, fg, bg))
    visible = (native[0], new_row) if native and new_row else None
    return [*rows[:-2], before[0][-2], rows[-1]], visible, visible, expected


def compare(red, names):
    matched = corrections = saved = 0
    for name in names:
        old, expected = run(red, True, name)
        new, actual = run(BINARY, False, name)
        assert actual == expected, (name, "file contents")
        if name in ("replace", "insert", "fresh", "fresh-insert"):
            lines = actual[-1].splitlines(keepends=True)
            # A new document has no Felix selection until the first command.
            row = 9 if name.startswith("fresh") else 6
            cut = 0 if name.endswith("insert") else 1
            lines[row] = b"Z" + lines[row][cut:]
            assert actual[0] == b"".join(lines), name
        saved += len(actual)
        before = None
        steps = [*CASES[name], SAVE, "u", SAVE]
        for i, (step, a, b) in enumerate(zip(steps, old, new, strict=True)):
            scroll = step.startswith((DOWN, UP)) and not name.startswith("fresh")
            if scroll and position(a) != position(before):
                a = corrected(a, before, name == "split")
                corrections += 1
            elif name == "split" and i >= 5:
                # The unfocused left pane retains a bright number on line 13,
                # where Rust showed the stray cursor before changing focus.
                assert a[0][3].startswith("  13 ")
                a = (*a[:3], [
                    (y, x, ch, flags, b"60;60;70", bg) if y == 4 and 2 <= x <= 4
                    else (y, x, ch, flags, fg, bg)
                    for y, x, ch, flags, fg, bg in a[3]
                ])
                corrections += 1
            else:
                before = a
                matched += 1
            if diff := difference(a, b):
                raise AssertionError(f"{name} {i} {step!r} {diff}")
    print(f"{matched} matching screens, {corrections} checked cursor corrections, {saved} saves.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    args = parser.parse_args()
    compare(args.red.resolve(), args.cases or CASES)
