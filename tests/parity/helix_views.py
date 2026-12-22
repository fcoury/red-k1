"""Compare Helix prompts, ranges, window keys and notices with Rust Red."""

import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from terminal_views import STYLE, capture, difference, grid, saved_grid
from welcome import BINARY, first_launch

TEXT = "foo 👋 foo\nsecond\nlast\n"
ESC = "\x1b"
WIN = "\x17"


def pointer(x, y, button=0, *, release=False):
    end = "m" if release else "M"
    return f"\x1b[<{button};{x};{y}{end}"


def click(x, y, *, alt=False):
    button = 8 if alt else 0
    return pointer(x, y, button) + pointer(x, y, button, release=True)


MULTIPLE = ["%", "sfoo\r", "cbar", ESC, "u", "U", ";", "v", "l", ESC]
HISTORY = ["/", "fo", "o", "\r", "/", "f", "\t", ESC, "/s\r", "/", "\t", "\t", ESC,
           "s", ESC, "K", ESC, "?", "a", ESC]
PATHS = {
    "path": "docs/about.txt\n",
    "escaped": "docs/with\\ space.txt\n",
    "many": "docs/about.txt\nfile.txt\n",
    "open": "docs/about.txt\n",
    "alternate": "docs/about.txt\n",
    "recent": "docs/about.txt\n",
    "views": "docs/about.txt\n",
    "home": "~/docs/about.txt\n",
    "untitled": "new.txt\n",
    "unicode": "docs/猫.txt\n",
    "selected": "  docs/with space.txt  \n",
    "empty": "     \n",
}
NOTICES = [":w!\r", ESC, "u", ESC, ":bogus\r", ESC, ":w!\r", ESC]
MIXED = {
    "mixed-home": "ab\vcd\u2028ef\rgh\r\n\t世界ok\u0085qr\nlast",
    "mixed-lines": "p\u2028abcdef\r\tq\v\u2029z\u0085last\r\nend\n",
    "mixed-copy": "a\u2028bc\r\nz\n12\r34\nXYZ\npqr",
    "mixed-insert": "a\u2028bc\rde\r\nf\u0085gh\n",
    "mixed-edit": "one\rtwo\r\nthree\u2028four\nlast\n",
}
FEEDBACK = {
    "vim-notices": NOTICES,
    "helix-notices": [*NOTICES, "Q", "Q", ESC, "G", (80, 20), ESC],
    "empty-filter": ["%", "s", "z", "z", "\r", "K", "z", "\r", ESC, "S", "z", "\r"],
    "no-ranges": ["%", "sfoo\r", "K", "x", "\r", "\x1bK", "foo", "\r", "l", "u", ESC],
    "invalid-query": ["%", "s", "[", "\r", "l", "/", "(", "\r", ESC, "/?", "\r", ESC],
    "empty-search": ["j", "/zz", "\r", "n", "N", "?", "zz", "\r", "n", "N", "u", "U"],
    "filter-clear": ["%", "sfoo", "\x15", "\r", ESC, "%", "sfoo", "\x15", ESC],
    "counted": ["G", "j", "2G", "v", "l", "G", "2G", "99G", ESC, "gg", "G", ESC],
    "drop": ["\x1b,", "j", "gg", "%", "sfoo\r", "\x1b,", "\x1b,", "v", "l", "\x1b,", ESC],
    "unbound": ["Y", ESC, "G", ESC, "\x1b[24~", "l", "v", "Y", ESC, "\x1b,", ESC],
}
CASES = {
    "mixed-home": ["4l", "gh", "gl", "2gg", "gs", "gl", "gj", "gk", "ge", "gg"],
    "mixed-lines": ["2gg", "x", "X", "x", "3x", "gg", "3l", "x", "gj", "gk", "gh", "x"],
    "mixed-copy": ["ll", "2C", "y", "\x1b;", "3\x1bC", "y"],
    "mixed-insert": ["2l", "i", "\x1b[F", "\x1b[H", "\x1b[B", "\x1b[A", ESC, "gg", "2l", "A!", ESC, "u"],
    "mixed-edit": ["2l", "o!", ESC, "u", "gg", "J", "u", "gl", "i", "\x0b", ESC, "u"],
    "history": HISTORY,
    "pages": ["".join(f"/qa{i:02d}\r" for i in range(35)), "/", "\t" * 30, "\t", "\t" * 4,
              "\t", "\x1b[Z", "1", ESC, "/qa2", "\t", ESC],
    "history-light": HISTORY,
    "registers": ['"', "a", "y", "l", '"', "b", "y", '"', ESC, "i", "\x12", "b", ESC,
                  "u", "/foo\r", '"', "a", "p", "u"],
    "multiple": MULTIPLE,
    "light": MULTIPLE,
    "selection": ["v", "l", "l", "j", "k", ";", "v", "h", "h", "l", "g", "g", "i", "z", ESC],
    **FEEDBACK,
    "pending": [" ", ESC, "g", ESC, "z", ESC, "]", ESC, "i", "F", ESC],
    "leader": [" w", ESC, " wv", WIN + "w", WIN + "q", " B", ESC, " o", ESC, " z", ESC],
    "vertical": [
        WIN + "\x16", WIN + "\x1b[D", WIN + "\x1b[C", WIN + "\x08", WIN + "\x0c",
        WIN + "h", WIN + "l", WIN + WIN, WIN + "eh", WIN + "el", WIN + "\x11",
    ],
    "horizontal": [
        WIN + "\x13", WIN + "\x1b[A", WIN + "\x1b[B", WIN + "\x0b", WIN + "\x0a",
        WIN + "k", WIN + "j", WIN + "ek", WIN + "ej", WIN + "\x0f",
    ],
    "new": [
        WIN + "ns", WIN + "n\x16", WIN + "n\x13", WIN + "\x0f",
        WIN + "s", WIN + "q", WIN + "v", WIN + "o",
    ],
    "swap": [
        WIN + "nv", "iZ", ESC, WIN + "H", WIN + "L", WIN + "H", WIN + "H",
        WIN + "t", WIN + "J", WIN + "K", WIN + "v", WIN + "h", WIN + "L",
        WIN + "K", WIN + "w", WIN + "t", WIN + "o", WIN + "K",
    ],
    "path": [WIN + "f", WIN + "\x14", WIN + "H", WIN + "w", WIN + "o"],
    "escaped": ["5l", WIN + "F", WIN + "q"],
    "many": ["%", "s[^\\n]+\r", WIN + "F", WIN + "w", WIN + "w", WIN + "o"],
    "open": ["gf", "\x0f", "\t"],
    "alternate": ["gf", "ga", "ga", "gm", "\x0f", "\t"],
    "recent": ["iX", ESC, ":e docs/about.txt\r", "gm", WIN + "v", "ga", "gn", WIN + "h", "ga"],
    "views": ["gf", "l", "gp", "gn", "\x0f", "\t", "ga", "\x0f", "\t"],
    "home": [" wF", " ww", " wo"],
    "untitled": [WIN + "f", WIN + "w", WIN + "o"],
    "unicode": [WIN + "F", WIN + "q"],
    "selected": ["x", WIN + "f", WIN + "o"],
    "empty": [WIN + "F", WIN + "f"],
    "shared": ["%", "sfoo\r", WIN + "v", "j", WIN + "w", "cbar", ESC,
               WIN + "w", "u", WIN + "w", "U", WIN + "o"],
    "split": [WIN + "n", "v", WIN + "h", WIN + "e", "l", WIN + "t", WIN + "o"],
    "mouse": [
        pointer(6, 1), pointer(6, 1, release=True),
        pointer(13, 1, 8), pointer(13, 1, 8, release=True),
        pointer(7, 2), pointer(10, 2, 32), pointer(10, 2, release=True), "y",
        pointer(11, 1), pointer(5, 1, 32), pointer(5, 1, release=True), "v", click(8, 2), ESC,
    ],
    "extra-carets": [
        click(10, 1), click(5, 2, alt=True), click(8, 3, alt=True),
        "i", "Z", ESC, "u", "U", ",", click(25, 1), "h",
    ],
    "release": [
        click(7, 1, alt=True), pointer(8, 2) + pointer(11, 2, release=True),
        "cQ", ESC, "u", "i", click(8, 3), "♥", ESC, "u",
        click(6, 1), pointer(8, 3, 8), pointer(5, 3, 40), pointer(5, 3, 8, release=True),
    ],
    "query": [":", "w", ESC, "/", "foo", "\r", "n", "v", "l", ESC],
    "filter": ["s", "fo", ESC, "S", ESC, "?", ESC, "K", ESC],
    "eof": [(24, 17), "4l", "j", "j", "k", "k", "v", "j", ESC],
    "wrap": [(24, 17), "4l", "j", "j", "k", "k", "v", "j", ESC],
}


def painted(ed, prompts=False):
    # The session client's cursor detector knows the default block colors.
    # Check the actual source cells too. The primary caret can be adjusted
    # for contrast, and every secondary range has a caret of its own.
    colors = []
    for row in range(1, ed.rows + 1 if prompts else ed.rows - 1):
        if row == ed.rows - 1 and "" in ed.lines.get(row, ""):
            continue
        cells = []
        for flags, fg, bg, text in STYLE.findall(ed.ansi_rows[row]):
            cells.extend([(flags, fg, bg)] * len(text.decode()))
        # Include the cell after the last glyph for ranges that select LF.
        end = len(cells) if row >= ed.rows - 1 else max(5, len(ed.lines.get(row, "")) + 1)
        colors.extend((row, i, style) for i, style in enumerate(cells[:end]))
    assert colors
    return *grid(ed), colors


def prepare_paths(root, _env):
    docs = root / "docs"
    docs.mkdir()
    (docs / "about.txt").write_text("About the project\n")
    (docs / "with space.txt").write_text("escaped space\n")
    (docs / "猫.txt").write_text("Unicode path\n")
    (root / "file.txt").write_text("second target\n")


def trial(exe, reference, case):
    text = "abcdefghijklmnopqrstuvwxyz" * 6 + "\n" if case in ("wrap", "eof") else TEXT
    text = MIXED.get(case, text)
    options = ["key_hints.delay_ms=0"]
    if case != "vim-notices":
        options.append("editing_model=helix")
    if case == "wrap":
        options.append("wrap=true")
    if case in ("light", "history-light"):
        options.append("theme=red-light.json")
    prepare = prepare_paths if case in PATHS else None
    with first_launch(exe, reference, options=options, content=PATHS.get(case, text), prepare=prepare) as (ed, cfg):
        if case in FEEDBACK:
            source = cfg.parents[1] / "demo.txt"
            return capture(ed, FEEDBACK[case], lambda editor: saved_grid(editor, source))
        prompts = case in ("history", "history-light", "registers", "pages")
        return capture(ed, CASES[case], lambda editor: painted(editor, prompts))


def saved_bytes(exe, reference):
    with first_launch(exe, reference, options=["editing_model=helix"], content=TEXT) as (ed, directory):
        path = directory.parents[1] / "demo.txt"
        versions = []

        def record(ed):
            current = path.read_bytes()
            if not versions or versions[-1] != current:
                versions.append(current)
            return grid(ed)

        # Unit tests check directed ranges. Save from both panes too,
        # so a matching selection count cannot hide a wrong replacement.
        steps = ["%", "sfoo\r", WIN + "v", "j", WIN + "w", "cbar", ESC, ":w\r",
                 WIN + "w", "u", ":w\r", "U", ":w\r", WIN + "o", "u", ":w\r"]
        capture(ed, steps, record)
        return versions


def compare(red, cases):
    failed = total = 0
    for case in cases:
        old = trial(red, True, case)
        new = trial(BINARY, False, case)
        for key, a, b in zip(CASES[case], old, new, strict=True):
            total += 1
            if diff := difference(a, b):
                print(f"{case} {key!r} {diff}")
                failed += 1
    if "shared" in cases:
        original = TEXT.encode()
        edited = original.replace(b"foo", b"bar")
        expected = [original, edited, original, edited, original]
        assert saved_bytes(red, True) == expected
        assert saved_bytes(BINARY, False) == expected
        print("Both editors wrote matching bytes through four saves from two panes.")
    print(f"{total - failed}/{total} editor screens, cursors and styled cells matched.")
    return failed == 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    args = parser.parse_args()
    if not compare(args.red.resolve(), args.cases or CASES):
        raise SystemExit(1)
