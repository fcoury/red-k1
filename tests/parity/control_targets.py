"""Keep the control byte and its neighbor independently visible and editable (#548)."""

import argparse
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from git_dashboard import BINARY, first_launch, settle
from terminal_views import difference, saved_grid

SAVE = ":w\r"
CASES = {
    f"{mode}-{name}": (mode, char)
    for mode in ("vim", "helix")
    for name, char in (("nul", "\0"), ("bell", "\a"), ("esc", "\x1b"), ("unit", "\x1f"), ("del", "\x7f"))
}


def run(exe, reference, home, mode, char):
    options = ["key_hints.enabled=false", "formatting.on_save=false", f"editing_model={mode}"]
    source = f"abc{char}def\n"
    edit, replacement = ("x", "") if mode == "vim" else ("rZ", "Z")
    steps = ("lll", edit, SAVE, "u", SAVE, "l", edit, SAVE, "u", SAVE)
    path = home / "sample.txt"
    frames, saves = [], []
    with first_launch(exe, reference, name=path.name, home=home, content=source, options=options) as (ed, _):
        ed.send("q")
        ed.wait(lambda: "Take the guided tour" not in ed.screen)
        for step in steps:
            before = ed.frames
            ed.send(step, frame=False)
            if step == SAVE:
                ed.wait(lambda: ed.frames > before and "written" in ed.lines.get(ed.rows, ""))
                saves.append(path.read_bytes())
            settle(ed, 0.13)
            frames.append(saved_grid(ed, path))
    assert saves == [
        f"abc{replacement}def\n".encode(), source.encode(),
        f"abc{char}{replacement}ef\n".encode(), source.encode(),
    ], saves
    return frames, saves


def check_marker(raw, visible, actual, mode, step):
    # Draw the same positions in Rust with a literal middle dot. The
    # original file still supplies the save notice and exact byte count.
    line = visible[0][0]
    assert line[7] == "·"
    assert raw[0][0] == line[:7] + ("" if mode == "vim" else " ") + line[8:]
    assert visible[0][1:-1] == raw[0][1:-1]
    if mode == "vim":
        assert raw[1] == (8, 1) and visible[1] == (8 + int(step >= 5), 1)
    else:
        assert raw[1:3] == visible[1:3] == (None, None)
    row = []
    for y, x, ch, flags, fg, bg in visible[3]:
        if y != 1:
            break
        # Control markers use the theme's dim text when the cursor
        # moves away. Preserve the real selection and caret colors.
        if x == 7 and step >= 5:
            fg = b"142;142;157"
        row.append((y, x, ch, flags, fg, bg))
    expected = ([line, *raw[0][1:]], *visible[1:3], row + [c for c in raw[3] if c[0] > 1])
    assert actual == expected, (mode, step, difference(expected, actual))


def compare(red, cases):
    same = markers = writes = 0
    for name in cases:
        mode, char = CASES[name]
        with tempfile.TemporaryDirectory(dir="/tmp", prefix="rk-byte-") as tmp:
            home = Path(tmp).resolve() / "home"
            old, saved = run(red, True, home, mode, char)
            home.rename(home.with_name("rust"))
            dots, _ = run(red, True, home, mode, "·")
            home.rename(home.with_name("visible"))
            new, current = run(BINARY, False, home, mode, char)
            assert current == saved, name
            writes += len(saved)
            for i, (a, v, b) in enumerate(zip(old, dots, new, strict=True)):
                if i in (1, 2):
                    assert a == b, (name, i, difference(a, b))
                    same += 1
                else:
                    check_marker(a, v, b, mode, i)
                    markers += 1
    print(f"{same} shared screens, {markers} verified marker screens, {writes} exact saves including undo.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    args = parser.parse_args()
    compare(args.red.resolve(), args.cases or CASES)
