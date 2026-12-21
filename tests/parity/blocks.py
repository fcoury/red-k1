"""Block presentation, skipping hidden input and toggling features per pane."""

import argparse
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from welcome import BINARY, first_launch

DOC = "---\ntitle: K1 note\ntags: [editor, rust]\ndate: 2026-12-20\n---\n\n# Title\n\nA formula $x^2 + \\alpha_i$.\n\n$$\n\\frac{a+b}{c} = \\sqrt{x}\n$$\n\n```mermaid\nflowchart LR\n    A[Start] --> B[Read] --> C[Done]\n```\n\nEnd\n"
STEPS = ["q","G",":markdown-math\r",":markdown-frontmatter\r",":markdown-mermaid\r","gg0",":markdown-frontmatter\r",":markdown-mermaid\r","G","k","k","k","j",(51,28)]


DIAGRAMS = "Start\n\n```mermaid\nflowchart LR\nA[Alpha] --> B[Beta] --> C[Delta]\n```\n\n```mermaid\nflowchart TD\nA[Start] --> B[End]\n```\n\n```mermaid\ngraph LR\nA --> B --> C\n```\n\n```mermaid\ngraph TD\nA[Start] --> B{Pass?}\nB -->|Yes| C[Done]\nB -->|No| D[Fail]\n```\n\n```mermaid\nsequenceDiagram\nAlice->>Bob: Hello\nBob-->>Alice: World\n```\n\n```mermaid\nstateDiagram-v2\n[*] --> Still\nStill --> [*]\n```\n\n```mermaid\npie\n title Pets\n \"Dogs\" : 40\n \"Cats\" : 60\n```\n\n```mermaid\nclassDiagram\n class Customer\n class Order\n Customer --> Order\n```\n\n```mermaid\nnot a diagram at all\n```\n\nEnd\n"


def diagrams(exe, reference):
    with first_launch(exe, reference, name="guide.md", content=DIAGRAMS) as (ed, _):
        ed.send("q")
        result = []
        for cols, rows in ((96, 26), (100, 107), (32, 110)):
            if ed.cols != cols:
                ed.resize(cols, rows)
            deadline = time.monotonic() + .30
            while time.monotonic() < deadline:
                ed.pump()
            result.append((ed.screen.splitlines(), ed.cursor, ed.native_cursor))
        return result


def run(exe, reference):
    with first_launch(exe, reference, name="blocks.md", content=DOC) as (ed, cfg):
        states = []
        for key in STEPS:
            if isinstance(key, tuple):
                ed.resize(*key)
            else:
                ed.send(key, frame=False)
            until = time.monotonic() + 0.17
            while time.monotonic() < until:
                ed.pump()
            states.append((ed.screen.splitlines(), ed.cursor, ed.native_cursor))
        assert not (cfg / "config.toml").exists()
        return states


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    args = parser.parse_args()
    old = run(args.red.resolve(), True) + diagrams(args.red.resolve(), True)
    new = run(BINARY, False) + diagrams(BINARY, False)
    labels = [*STEPS, "normal diagrams", "wide diagrams", "narrow diagrams"]
    gaps = 0
    for i, (a, b) in enumerate(zip(old, new, strict=True)):
        if a == b:
            continue
        gaps += 1
        print(f"Step {i} {labels[i]!r} Red cursor {a[1:]}, K1 {b[1:]}")
        for y, (s, t) in enumerate(zip(a[0], b[0]), start=1):
            if s != t:
                print(f"Row {y}, Red {s!r}, K1 {t!r}")
                break
    print(f"{len(old)-gaps}/{len(old)} complete Markdown block screens matched.")
    if gaps:
        raise SystemExit(1)
