"""Compare inline drafts without submitting anything to a provider."""

import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from terminal_views import STYLE, capture, difference
from welcome import BINARY, first_launch

ESC = "\x1b"
CTRL_W = "\x17"
TEXT = "first\nsecond\nthird\n"
CASES = [
    ("draft-scroll", "file.txt", "first\nsecond\n", [
        "j irewrite later", ESC, "s", "ggOnew line", ESC, " H", "q", " H\r", ESC, "d", "k", "gg", "u",
    ]),
    ("draft", "demo.txt", TEXT, [
        "j i", "\r", "update value", ESC, "\t", "\r", ESC + "[D", "s", "\x03",
        "e", ESC, ESC + "[Z", "\r", " H", "\r", ESC, "d", " H", "q",
    ]),
    ("width", "demo.txt", TEXT, [
        "j i", (42, 16), "ab cd", "      " + "words " * 8, ESC, "\t", "\r", "\x03",
        "d", (70, 18), " i", ESC,
    ]),
    ("unicode", "demo.txt", TEXT, [
        " i", "a👩‍💻é 雪", ESC + "[D", "\x7f", "\x01", "Q", "\x05", "!", ESC, "d",
    ]),
    ("select", "demo.txt", TEXT, ["vll i", ESC, ESC, "Vj i", ESC, ESC]),
    ("function", "example.rs", "fn foo() {\n    let x = 3;\n}\n\n", ["j i", "\r", ESC]),
    ("split", "demo.txt", TEXT, [
        CTRL_W + "v", "j i", ESC, (134, 33), " i", ESC, CTRL_W + "o", " i", ESC,
    ]),
    ("bottom", "demo.txt", "row\n" * 52, [(72, 15), "G i", "near bottom", ESC, "d"]),
    ("reflow", "demo.txt", TEXT, [
        (46, 14), "j i", "first opinion shared with someone and a last word here", ESC, "s",
        (32, 12), (24, 10), "gg", " H", "\r", ESC, "d",
    ]),
    ("pointer", "demo.txt", TEXT, [
        "j i", "opened", ESC, "s", ESC + "[<0;16;3M" + ESC + "[<0;16;3m", ESC, "d",
    ]),
    ("forget", "demo.txt", TEXT, [" i", "keep me", ESC, "s", " H", "D", "y", "q"]),
    ("multiline", "demo.txt", TEXT, ["vj i", "two rows", ESC, "s", ESC, "j"]),
    ("edit", "demo.txt", TEXT, [
        " i", ESC + "[200~alpha\nbravo" + ESC + "[201~",
        ESC + "[<0;6;3M" + ESC + "[<0;6;3m", "?",
        ESC + "[<0;81;1M" + ESC + "[<0;81;1m", ESC + "[<0;5;5M" + ESC + "[<0;5;5m", ESC, "d",
    ]),
    ("shortcuts", "demo.txt", TEXT, [
        " i", ESC + "OP", ESC, "hello", ESC, ESC + "OP", ESC, "d",
    ]),
    ("restore", "demo.txt", TEXT, ["j i", "save the second", ESC, "s", "gg", " H", "q", " H", "\r"]),
    ("keys", "demo.txt", TEXT, [
        " i", "a b\tc", "\x17", "\x01", ESC + "[3~", "\x05", "\x7f", "\x15", ESC, "d",
    ]),
]


def prepare(root, env):
    stub = root / "codex"
    stub.write_text("#!/bin/sh\ntouch unexpected\nexit 1\n")
    stub.chmod(0o700)
    env["PATH"] = str(root) + ":/usr/bin:/bin"


def appearance(exe, reference, theme):
    options = ["disable_ai=false", 'agent.command="codex"', f'theme="{theme}.json"']
    with first_launch(exe, reference, options=options, content=TEXT, prepare=prepare) as (ed, cfg):
        def styles(client):
            rows = client.screen.splitlines()
            panel = next((i for i, s in enumerate(rows) if "╭" in s and "╮" in s), None)
            cells = []
            if panel is None:
                # Include the card, connector and source caret after saving.
                for i in range(2, 6):
                    cells.append((i, STYLE.findall(client.ansi_rows[i])))
            else:
                x = rows[panel].index("╭")
                end = rows[panel].index("╮") + 1
                for y in range(panel, len(rows)):
                    run = []
                    for flags, fg, bg, text in STYLE.findall(client.ansi_rows[y + 1]):
                        run.extend([(flags, fg, bg)] * len(text.decode()))
                    assert len(run) >= end
                    cells.append((y + 1, run[x:end]))
                    if "╰" in rows[y]:
                        break
            return cells

        result = capture(ed, ["j i", "abcd", ESC, "\t", "s", "j"], styles)
        assert not (cfg.parent.parent / "unexpected").exists()
        return result


def run(exe, reference, name, text, keys):
    options = ["disable_ai=false", "agent.backend=codex", 'agent.command="codex"']
    with first_launch(exe, reference, options=options, name=name, content=text, prepare=prepare) as (ed, cfg):
        frames = capture(ed, keys)
        root = cfg.parent.parent
        assert not (root / "unexpected").exists()
        return [
            ([line.replace(str(root), "$HOME") for line in lines], cursor, native)
            for lines, cursor, native in frames
        ]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    args = parser.parse_args()
    failed = total = 0
    for case, name, text, keys in CASES:
        if args.cases and case not in args.cases:
            continue
        expected = run(args.red.resolve(), True, name, text, keys)
        actual = run(BINARY, False, name, text, keys)
        for i, (old, new) in enumerate(zip(expected, actual, strict=True)):
            total += 1
            if old != new:
                failed += 1
                print(f"{case} {i} {keys[i]!r} {difference(old, new)}")
    print(f"{total - failed}/{total} inline prompt screens and caret positions matched.")
    if not args.cases or "styles" in args.cases:
        for theme in ("red", "red-light"):
            expected = appearance(args.red.resolve(), True, theme)
            actual = appearance(BINARY, False, theme)
            for i, (old, new) in enumerate(zip(expected, actual, strict=True)):
                if old != new:
                    print(f"{theme} style mismatch at step {i}")
                    failed += 1
                total += 1
        print(f"{total - failed}/{total} checkpoints including dialog and card styles matched.")
    if failed or not total:
        raise SystemExit(1)
