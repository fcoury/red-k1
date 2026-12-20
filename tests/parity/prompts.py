"""Compare command/search drafts and saved input history across both editors."""

import argparse
import json
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from welcome import BINARY, first_launch

ESC = "\x1b"
UP = ESC + "[A"
DOWN = ESC + "[B"
LEFT = ESC + "[D"
BACKTAB = ESC + "[Z"
CASES = [
    (":set x", LEFT, UP, UP, DOWN, DOWN, "λ"),
    ("?t", UP, UP, DOWN, DOWN),
    ("/t", "\x10", "\x10", "\x0e", "\x0e"),
    (":set ", "\t", "\t", "\t", "\t", "\t"),
    (":set no", "\t", "\t", BACKTAB),
    (":set ", BACKTAB, BACKTAB, "\t"),
    (":Copilot ", BACKTAB, BACKTAB, "\t"),
    (":set ru", "\t"),
    (":set norn", "\t"),
    (":bu", "\t", "\t", "\t"),
    (":wr", "\t"),
    (":bufdo synt", "\t"),
    (":bufd! sy ru", "\t"),
    (":2,4bufdo syn RU", "\t"),
    (":syntax .rs", "\t"),
    (":syntax ", "\t", "\t", "\t", BACKTAB),
    (":syntax yam", "\t"),
    (":syntax py", "\t"),
    (":ft ", "\t"),
    (":edit ..", "\t"),
    (":edit .", "\t"),
    (":syntax py3", "\t"),
    (":languages re", "\t"),
    (":Copilot en", "\t"),
    (":Copilot sign", "\t", "\t"),
    (":w dem", "\t"),
    (":edit fixtures/my", "\t", "\t", "\t"),
    (":edit fixtures/my f", "\t"),
    (":edit ~", "\t"),
    (":buffer-tail", LEFT * 5, "\t"),
    (":raw hi_λ!!   ", "\x17", "\x17", ESC + "[3~"),
    (":set abc", "\x02", "λ", "\x05", "!"),
    (":set ", ESC + "[200~rnu\n:!touch leaked\n" + ESC + "[201~"),
]


def run(exe, reference):
    records = []
    with first_launch(exe, reference) as (editor, cfg):
        root = cfg.parent.parent
        files = root / "fixtures"
        (files / "my folder").mkdir(parents=True)
        for file in ("my file.txt", "my note"):
            (files / file).write_text("keep")
        editor.send("q")
        for keys in (":set nornu\r", ":set rnu\r", "/touch\r", "/two\r"):
            editor.send(keys)
        for case in CASES:
            for token in case:
                editor.send(token, frame=False)
                # Both programs can delay lone escape sequences, or send
                # no new row when an input has no visible effect.
                until = time.monotonic() + 0.075
                while time.monotonic() < until:
                    editor.pump()
                text = editor.lines[editor.rows].lstrip()
                records.append((token, text))
            editor.send(ESC)
            editor.wait(lambda: not editor.lines[editor.rows].lstrip().startswith((":", "/", "?")))
        prefs = json.loads((cfg / "preferences.json").read_text())
        assert not (root / "leaked").exists()
        assert (files / "my file.txt").read_text() == "keep"
        return records, prefs["command_history"], prefs["search_history"]


def compare(red):
    expected, commands, searches = run(red, True)
    actual, new_commands, new_searches = run(BINARY, False)
    differences = 0
    for i, (left, right) in enumerate(zip(expected, actual, strict=True)):
        if left != right:
            print(f"Draft {i} differed. Red {left!r}, K1 {right!r}")
            differences += 1
    assert commands == new_commands
    assert searches == new_searches
    print(f"{len(actual)-differences}/{len(actual)} prompt drafts matched. Command and search history matched.")
    if differences:
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    args = parser.parse_args()
    compare(args.red.resolve())
