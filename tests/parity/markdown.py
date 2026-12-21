"""Exercise Markdown commands on live, unsaved source through protocol v5."""

import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from welcome import BINARY, first_launch


SOURCE = "# Welcome\n\nRead [Details](#details) and [the note](next.md#other).\n\n- [ ] Follow up\n- [X] Done\n\n## Details\n\n```rust\nfn main() {}\n# Not a heading\n```\n\nDetails\n-------\n\n> ### Quoted\n\n- # Listed\n\nEnd\n"


def check(exe, reference):
    with first_launch(exe, reference, name="guide.md", content=SOURCE) as (ed, cfg):
        ed.send("q")
        ed.send(" o")
        ed.sees("Markdown outline")
        ed.sees("Quoted")
        ed.sees("Listed")
        ed.send("det")
        ed.sees("Details")
        ed.send("\r")
        ed.sees("8:1")
        ed.send(":MarkdownOutline\r")
        ed.sees("Markdown outline")
        ed.send("\x1b")
        ed.wait(lambda: "Markdown outline" not in ed.screen)
        ed.send("gg4j")
        ed.sees("5:1")
        ed.send("gT")
        ed.sees("[x] Follow up")
        ed.sees("[+]")
        ed.send("u")
        ed.sees("[ ] Follow up")
        ed.send(":yank-code-block\r")
        ed.sees("Cursor is not inside a fenced code block")
        ed.send("5j:yank-code-block\r")
        ed.sees("10:1")
        ed.send("Gp")
        ed.sees("23:1")
        assert ed.screen.count("fn main() {}") == 2, ed.screen
        assert ed.screen.count("# Not a heading") == 2, ed.screen
        ed.send("u")
        ed.sees("22:1")
        ed.send("o## Draft title")
        ed.send("\x1b")
        ed.send(" o")
        ed.sees("Draft title")
        ed.send("draft\r")
        ed.sees("23:1")
        prefs = json.loads((cfg / "preferences.json").read_text())
        return prefs["picker_history"]["markdown-outline"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    args = parser.parse_args()
    expected = check(args.red.resolve(), True)
    actual = check(BINARY, False)
    assert expected == actual, (expected, actual)
    print("Both session owners matched heading jumps, task changes, fenced yank, undo and draft history.")
