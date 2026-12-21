"""Compare diagnostic signs, inline notes and status counts in both owners."""

import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from terminal_views import STYLE, capture, difference, grid
from welcome import BINARY, first_launch

FIXTURE = Path(__file__).resolve().parents[1] / "service_fixture.py"
SOURCE = "fn main() {\n    foo(42);\n\t雪();\n    bar();\n    more();\n    " + "abcdefghij" * 6 + ";\n}\n"
MESSAGES = [
    (0, 2, "a warning before an error"),
    (0, 1, "  missing name\ncheck scope "),
    (1, 2, "unused argument"),
    (1, 2, "second warning"),
    (2, 3, "information 雪 👋 here"),
    (3, 4, "hint"),
    (4, None, "unknown severity"),
    (5, 1, "long call"),
]
CASES = [
    ([], ["l", "j", "j", "j", "j", "j", (46, 17), (27, 12), (96, 26), "gg"]),
    (["show_diagnostics=false"], ["l", "j"]),
    (["diagnostics.gutter_signs=false"], ["l", "j"]),
    (['diagnostics.icon_style="ascii"'], ["l", "j"]),
    (['diagnostics.icon_style="unicode"'], ["l", "j"]),
    (['diagnostics.icon_style="none"'], ["l", "j"]),
    (['theme="red-light.json"'], ["l", "j"]),
    (['statusline.icons.style="ascii"'], ["l", (40, 19)]),
    (['statusline.icons.style="unicode"'], ["l", "j"]),
    (['statusline.icons.style="none"'], ["l", "j"]),
    (["relative_line_numbers=true"], ["l", "3j", "k"]),
    (["wrap=false"], ["l", (42, 18), "5j", "$", "0"]),
    (["breakindent=false"], ["5j", (40, 18), "g$"]),
    (["wrap=true"], ["5j", (40, 19), (21, 13)]),
]


def prepare(root, env):
    entries = []
    for line, severity, message in MESSAGES:
        start = {"line": line, "character": 0}
        end = {"line": line, "character": 1}
        entry = {"range": {"start": start, "end": end}, "message": message}
        if severity is not None:
            entry["severity"] = severity
        entries.append(entry)
    (root / "notes.json").write_text(json.dumps(entries))


def painted(ed):
    styles = []
    for row in range(1, ed.rows - 1):
        line = ed.lines.get(row, "")
        if "■" not in line:
            continue
        for flags, fg, bg, run in STYLE.findall(ed.ansi_rows[row]):
            text = run.decode()
            if "■" in text or (line.startswith(text) and text.strip()):
                styles.append((row, text.rstrip(), flags, fg, bg))
    return (*grid(ed), styles)


def run(exe, reference, options, steps):
    args = [str(FIXTURE), "events", "notes.json"]
    opts = [
        "lsp.enabled=true",
        f"lsp.servers.rust.command={json.dumps(sys.executable)}",
        f"lsp.servers.rust.args={json.dumps(args)}",
        *options,
    ]
    with first_launch(exe, reference, name="main.rs", content=SOURCE, options=opts, prepare=prepare) as (ed, _):
        log = Path(ed.env["HOME"]) / "events"
        ed.wait(lambda: log.exists() and "textDocument/didOpen" in log.read_text())
        return capture(ed, steps, painted)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    args = parser.parse_args()
    passed = total = 0
    for options, steps in CASES:
        expected = run(args.red.resolve(), True, options, steps)
        actual = run(BINARY, False, options, steps)
        for step, old, new in zip(steps, expected, actual, strict=True):
            total += 1
            diff = difference(old, new)
            if diff:
                print(f"{options} {step!r} {diff}")
            else:
                passed += 1
    print(f"{passed}/{total} diagnostic screens matched.")
    if passed < total:
        raise SystemExit(1)
