"""Compare search navigation, the palette grid and keyboard help through live owners."""

import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from terminal_views import capture, difference, grid, styled_cells
from welcome import BINARY, first_launch

TEXT = "fn main() {\n    helper();\n    helper();\n}\n"
STEPS = [
    "/helper\r", ":noh\r", "n", ":nohlsearch\r", "N",
    ":command-palette\r", "wrap", (60, 20), (37, 16), (144, 42),
    "\x1b", " ?", "\x1b[6~", "\x1b[6~", "zzzzzzz", "\x1b",
    (96, 26), ":keyboard-shortcuts\r", "/undo", "\x1b", "\x1b",
]

ESC = "\x1b"
FIND = " ?"
FILTER = [FIND, "wrap", ESC, FIND, "u", "\x0e", "n", "d", "o", ESC]
CASES = {
    "search": ([], STEPS),
    "wrap-message": ([], ["/helper\r", "n", "n", "N", "n", ":noh\r"]),
    "prompt": ([], [":", "set", " wrap", "\x1b[D", ESC, "/", "xyz", ESC, "?xyz", ESC]),
    "prompt-light": (["theme=red-light.json"], [":set ", ESC, "/a", ESC]),
    "prompt-helix": (["editing_model=helix"], [":set ", ESC, "/a", ESC]),
    "top": (['picker.input_position="top"'], [FIND, "theme", ESC, FIND, "undo", ESC, FIND, "search", ESC]),
    "normal": ([], FILTER),
    "light": (["theme=red-light.json"], FILTER),
    "helix": (["editing_model=helix"], [FIND, "undo", ESC, ":commands\r", "wrap", ESC, FIND, "copy between", ESC]),
    "mapped": (['keys.normal."Ctrl-p"="Undo"'], [FIND, "Ctrl-p", ESC, FIND, "undo", ESC]),
    "helix-mapped": (["editing_model=helix", 'keys.normal."Ctrl-p"="Undo"'], [FIND, "undo", ESC, FIND, "Space w", ESC]),
    "narrow": ([], [(40, 12), FIND, "wrap", ESC, FIND, "no-such-command", ESC]),
    "tiny": ([], [(20, 8), FIND, "wrap", ESC]),
    "wide": ([], [(146, 42), FIND, "g W", ESC, FIND, "git", "\x0e", ESC]),
    "wrap-toggle": ([], [":nowrap\r", " ?wrap", "\r", " ?wrap", "\r"]),
    "colon": ([], [FIND, ":w", "\x0e", "x", ESC, ":keyboard-shortcuts\r", "/undo", ESC, ESC]),
    "split": ([], [":vsplit\r", FIND, "quit", ESC, "\x17w", FIND, "undo", ESC]),
    "nord": (["theme=nord.json"], [FIND, "wrap", "\x0e", ESC]),
    "ayu": (["theme=ayu-light.json"], [FIND, "editor", "\x0e", ESC]),
}


def compare(exe, reference, steps, options, *, plain=False):
    name, content = ("items.txt", "first\nsecond\nlast\n") if plain else ("main.rs", TEXT)
    with first_launch(exe, reference, name=name, content=content, options=options) as (ed, _):
        frames = capture(ed, steps, lambda editor: (*grid(editor), styled_cells(editor)))
        if plain:
            assert "Toggle line wrapping" in "\n".join(frames[0][0])
            assert "Toggle line wrapping" not in "\n".join(frames[1][0])
        return frames


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    parser.add_argument("--themes", nargs="*", help="Compare named themes or all bundled themes")
    args = parser.parse_args()
    if args.themes is not None:
        folder = Path(__file__).resolve().parents[2] / "runtime/themes"
        for theme in args.themes or sorted(path.stem for path in folder.glob("*.json")):
            assert (folder / f"{theme}.json").is_file(), theme
            name = "theme/" + theme
            CASES[name] = ([f"theme={theme}.json", "key_hints.enabled=false"], [FIND + "wrap", ESC])
            args.cases.append(name)
    failed = total = 0
    for name in args.cases or CASES:
        options, steps = CASES[name]
        plain = name.startswith("theme/")
        expected = compare(args.red.resolve(), True, steps, options, plain=plain)
        actual = compare(BINARY, False, steps, options, plain=plain)
        for key, old, new in zip(steps, expected, actual, strict=True):
            total += 1
            diff = difference(old, new)
            if diff:
                failed += 1
                print(f"{name} {key!r} {diff}")
    print(f"{total-failed}/{total} styled search, command palette and shortcut grids matched.")
    if failed:
        raise SystemExit(1)
