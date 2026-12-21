"""Compare concealed and revealed Markdown, including actual cursor coordinates."""

import argparse
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from welcome import BINARY, first_launch

DOC = "# Title\n\n**bold** and *em* and _soft_ __loud__ ~~strike~~ ==mark==.\nSee [label](other.md) and ![alt](missing.png) for `code *ok*`.\nLiteral \\*text\\* and **[bold](x)** and <kbd>Ctrl</kbd>.\nA == marked == and ===x=== and ==real==.\n[a]: hidden.md\n\n> [!NOTE]\n> Pay attention.\n\na | B | C\n--- | :---: | ---:\none | two | three\nlonger | 2 | 42\n\nFinish\n"
STEPS = [
    "q", "2j", "l", "l", "i", "\x1b", "j", "4l", "l", "l", "v", "\x1b",
    ":markdown-extended-marks\r", ":markdown-conceal\r", ":markdown-conceal\r",
    "gg0", "11j", "j", ":markdown-tables\r", "gg0", ":markdown-tables\r", "G"
]


def run(exe, reference, tables):
    with first_launch(exe, reference, name="guide.md", content=DOC) as (ed, cfg):
        results = []
        for key in (STEPS if tables else STEPS[:16]):
            ed.send(key, frame=False)
            until = time.monotonic() + .15
            while time.monotonic() < until:
                ed.pump()
            stop = 18 if tables else 11
            results.append((
                tuple(ed.lines.get(k) for k in range(1, stop)),
                ed.cursor, ed.lines[ed.rows],
            ))
        assert not (cfg / "config.toml").exists()
        return results


def compare(red, tables):
    old = run(red, True, tables)
    new = run(BINARY, False, tables)
    failures = 0
    for i, (a, b) in enumerate(zip(old, new, strict=True)):
        if a == b:
            continue
        failures += 1
        print(f"Step {i} {STEPS[i]!r}, Red {a[1:]!r} vs K1 {b[1:]!r}")
        for n, (left, right) in enumerate(zip(a[0], b[0], strict=True), 1):
            if left != right:
                print(f"Line {n}, Red {left!r}, K1 {right!r}")
                break
    print(f"{len(old)-failures}/{len(old)} Markdown display states matched.")
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("--tables", action="store_true")
    args = parser.parse_args()
    compare(args.red.resolve(), args.tables)
