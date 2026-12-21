"""Check file links, headings, target pane reuse and jump ownership over v5."""

import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from welcome import BINARY, first_launch


SOURCE = """[first](#part)
[second](guide%20%23a.md#next)
[back][alias]
[missing](not-there.md)

## Part

[alias]: #part-1

## Part
"""


def run(exe, reference):
    with first_launch(exe, reference, name="links.md", content=SOURCE) as (ed, cfg):
        folder = cfg.parent.parent
        target = folder / "guide #a.md"
        target.write_text("# Elsewhere\n\n## Next\n\ntext\n")
        ed.send("q")
        ed.send("gx")
        ed.sees("6:1")
        ed.send("\x0f")
        ed.sees("1:1")
        ed.send("j\x17x")
        ed.sees("Elsewhere")
        ed.sees("2:1 [1/2]")
        ed.send("\x17w")
        ed.sees("3:1 [2/2]")
        ed.send("iDRAFT ")
        ed.sees("DRAFT ## Next")
        ed.send("\x1b")
        ed.sees("NORMAL")
        ed.send("\x17w")
        ed.sees("2:1 [1/2]")
        ed.send("jgx")
        ed.sees("3:1 [1/2]")
        ed.send("\x17w")
        ed.sees("10:1 [2/2]")
        ed.send("\x0f")
        ed.sees("DRAFT")
        ed.send("\x17w")
        ed.sees("3:1 [1/2]")
        ed.send("j\x17x")
        ed.sees("Cannot open linked file")
        ed.sees("4:1 [1/2]")
        assert not (folder / "not-there.md").exists()
        assert target.read_text() == "# Elsewhere\n\n## Next\n\ntext\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    args = parser.parse_args()
    run(args.red.resolve(), True)
    run(BINARY, False)
    print("Markdown anchors, references, reuse of the target split, unsaved edits and failed navigation matched.")
