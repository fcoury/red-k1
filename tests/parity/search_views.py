"""Check search colors on screen, including the caret over the current hit."""

import argparse
from pathlib import Path
import re
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from welcome import BINARY, first_launch

# Both renderers write true-color SGR sequences when COLORTERM=truecolor.
BACKGROUND = re.compile(rb"\x1b\[[\d;]*48;2;(\d+);(\d+);(\d+)m([^\x1b]+)")
CASES = [
    ("main.rs", "fn main() {\n    helper(); helper();\n    helper();\n}\n",
     ["/helper", "\r", "n", ":noh\r", "n", "N", ":nohlsearch\r", "N", "l", "0"]),
    # One write deliberately queues the clear for an old search just before
    # the next one. It must not remove the highlights from that next search.
    ("race.txt", "start\nhelper helper\nhelper\n",
     ["/helper\rl/helpe\r", "n", "i", "\x1b", "N", "iX", "\x1b", "u", "n"]),
    ("multiline.txt", "start\nhelper\nhelper\nnext\nhelper\nhelper\n",
     ["/helper\\nhelper\r", "n", "N", ":noh\r"]),
    ("wrapping.txt", "start\n" + "x" * 85 + "   helper helper\n",
     ["/helper\r", "n", "N", ":noh\r"]),
    ("mapped.txt", "start\nhelper helper\nhelper\n",
     ["/helper\r", "zn", "n", "zh", "N"]),
    ("persist.txt", "start\nhelper helper\nhelper\n",
     ["/helper\r", "l", "0", "i", "\x1b", "n", ":noh\r", "N"]),
    ("notes.md", "start\n**helper** and helper\n[helper](notes.md)\n",
     ["/helper\r", "n", "n", ":noh\r", "N"]),
]


def colors(editor):
    result = []
    for row in range(1, editor.rows - 1):
        text = editor.lines.get(row, "")
        if "helper" not in text:
            continue
        colors = []
        for r, g, b, run in BACKGROUND.findall(editor.ansi_rows[row]):
            colors.extend([bytes([int(r), int(g), int(b)]).hex()] * len(run.decode()))
        for match in re.finditer("helper", text):
            cells = colors[match.start():match.end()]
            assert len(cells) == 6, (row, text, cells)
            result.append((row, match.start() + 1, cells))
    assert result, editor.screen
    return result


def run(exe, reference, theme, name, content, steps):
    options = [f'theme="{theme}"']
    if name == "race.txt":
        # Isolate the underlying text from the completion popup over the next row.
        options.append("completion.enabled=false")
    if name == "mapped.txt":
        # A nested motion ending in n is not the ordinary repeat-search action.
        options.extend(['keys.normal.z.n="MoveRight"', 'keys.normal.z.h="MoveLeft"'])
    if name == "persist.txt":
        options.append(
            'disabled_plugins=["git","session_restore","barbecue","fidget",'
            '"inlay_hints","indent_guides","cool_search"]'
        )
    if name == "wrapping.txt":
        options.append("wrap=true")
    with first_launch(exe, reference, name=name, content=content, options=options) as (ed, _):
        ed.send("q")
        ed.wait(lambda: "Take the guided tour" not in ed.screen)
        rows = []
        for key in steps:
            ed.send(key, frame=False)
            until = time.monotonic() + 0.15
            while time.monotonic() < until:
                ed.pump()
            rows.append(colors(ed))
        return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    args = parser.parse_args()
    failed = total = 0
    for theme in ["red.json", "red-light.json"]:
        for name, content, steps in CASES:
            expected = run(args.red.resolve(), True, theme, name, content, steps)
            actual = run(BINARY, False, theme, name, content, steps)
            for key, old, new in zip(steps, expected, actual, strict=True):
                total += 1
                if old != new:
                    failed += 1
                    print(f"{theme} {name} {key!r}\n  Red {old}\n  K1  {new}")
    print(f"{total-failed}/{total} search highlight screens matched.")
    if failed:
        raise SystemExit(1)
