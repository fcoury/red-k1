"""Compare a real macro, the resulting undo entry and its disk preview."""

import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from welcome import BINARY, first_launch


def run(exe, reference):
    with first_launch(exe, reference) as (editor, _):
        editor.send("q")
        editor.send(":register 0 iλ<lt>ok<CR>雪<Esc>\r")
        editor.send(":register 0 <Bogus>\r")
        editor.sees("unsupported macro key notation <Bogus>")
        editor.send(":registers\r")
        editor.sees("0: iλ<lt>ok<CR>雪<Esc>")
        registers = editor.lines[editor.rows].strip()
        editor.send("@0")
        editor.sees("λ<ok")
        editor.sees("雪untouched")
        editor.send(":undotree\r")
        editor.sees("* vim edit User")
        editor.send("\x1b")
        editor.wait(lambda: "Undo tree" not in editor.screen)
        editor.send(":diffdisk\r")
        editor.sees("File changed on disk")
        editor.sees("Keep edits")
        diff = []
        for line in editor.screen.splitlines():
            value = line.strip().strip("│").strip()
            if value.startswith(("---", "+++", "@@", "-", "+")):
                diff.append(value)
        editor.send("\r")
        editor.sees("Local edits kept")
        editor.send("u")
        editor.sees("untouched")
        assert "λ<ok" not in editor.screen
        return registers, diff


def compare(red):
    old = run(red, True)
    new = run(BINARY, False)
    assert old == new, (old, new)
    assert old[1] == [
        "--- file on disk", "+++ editor buffer", "@@ -1 +1,2 @@",
        "-untouched", "+λ<ok", "+雪untouched",
    ]
    print("Macro notation, invalid replacement, undo entry, six diff rows, safe default and undo matched.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    args = parser.parse_args()
    compare(args.red.resolve())
