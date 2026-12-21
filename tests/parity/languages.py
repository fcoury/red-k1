"""Reload changed language definitions over a dirty project without an LSP."""

import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from welcome import BINARY, first_launch

RULE = """[languages.buildspec]
extensions = ["build"]
filenames = ["Buildfile"]
comment = "# %s"
indent_width = 2

[languages.buildspec.grammar]
builtin = "rust"
"""


def run(exe, reference):
    with first_launch(exe, reference, name="Buildfile", content="fn main() {}\n") as (ed, config):
        ed.send("q")
        ed.send(":languages\r")
        ed.sees("usage: languages reload")
        ed.send(":languages reload\r")
        ed.sees("reloaded 0 configured languages")
        ed.send("A // draft")
        ed.sees("// draft")
        ed.send("\x1b")
        ed.sees("NORMAL")
        settings = config / "config.toml"
        settings.write_text(RULE)
        ed.send(":languages reload\r")
        ed.sees("reloaded 1 configured language")
        ed.sees("buildspec")
        ed.sees("fn main() {} // draft")
        ed.send("0gcc")
        ed.sees("# fn main() {} // draft")
        ed.send("u")
        ed.wait(lambda: "# fn" not in ed.screen)
        ed.send(">>")
        ed.sees("   fn main() {} // draft")
        ed.send("u")
        ed.sees("fn main() {} // draft")
        settings.write_text(RULE.replace("indent_width = 2", "indent_width = 0"))
        ed.send(":languages reload\r")
        ed.sees("Language reload failed")
        ed.sees("buildspec")
        ed.send("gcc")
        ed.sees("# fn main() {} // draft")
        ed.send("u")
        settings.write_text(RULE.replace("buildspec", "updated") + "\n[languages.alt]\nextensions=['alt']\n")
        ed.send(":languages reload\r")
        ed.sees("reloaded 2 configured languages")
        ed.sees("updated")
        ed.sees("fn main() {} // draft")
        ed.send("u")
        ed.wait(lambda: "// draft" not in ed.screen)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    args = parser.parse_args()
    run(args.red.resolve(), True)
    print("Reference passed.", flush=True)
    run(BINARY, False)
    print("Both sessions matched language reload, rejection, replacement, comment style and undo.")
