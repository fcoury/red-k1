"""Complete a C field with real clangd, undo, redo and write a separate file."""

import argparse
import json
from pathlib import Path
import shutil
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from terminal_views import difference, menu_grid
from welcome import BINARY, first_launch

SOURCE = """struct Box { int height; int radius; };
int radius_of(struct Box value) {
    return value;
}
"""
SAVED = SOURCE.replace("return value;", "return value.radius;").encode()


def run(exe, reference, clangd, *, sync=False):
    flags = ["--background-index=false", "--clang-tidy=false", "--header-insertion=never"]
    if sync:
        flags.append("--sync")
    options = [
        "lsp.enabled=true",
        f"lsp.servers.c.command={json.dumps(clangd)}",
        f"lsp.servers.c.args={json.dumps(flags)}",
        'lsp.servers.c.language_id="c"',
        'lsp.servers.c.file_extensions=["c"]',
        "completion.buffer_words=false",
    ]
    with first_launch(exe, reference, name="demo.c", content=SOURCE, options=options) as (ed, _):
        root = Path(ed.env["HOME"])
        ed.send("q")
        ed.wait(lambda: "■" in ed.lines.get(3, ""), timeout=12)
        frames = []
        for key, text, error, menu in [
            ("2j$", "value;", True, False),
            ("i.", "value.;", True, True),
            ("r", "value.r;", True, True),
            ("a", "value.ra;", True, True),
            ("\t", "value.radius;", False, False),
            ("\x1b", "value.radius;", False, False),
            ("u", "value.ra;", True, False),
            ("\x12", "value.radius;", False, False),
        ]:
            ed.send(key, frame=False)
            mode = "NORMAL" if key in ("2j$", "\x1b", "u", "\x12") else "INSERT"

            def ready():
                row = ed.lines.get(3, "")
                return (text in row and ("■" in row) == error
                        and mode in ed.lines.get(25, "")
                        and ("◆ radius" in ed.screen) == menu
                        and (key != "2j$" or "3:17" in ed.lines[25]))

            ed.wait(ready, timeout=8)
            # Text, diagnostics and the popup arrive independently. Allow the
            # diagnostic for this revision to replace the previous message.
            until = time.monotonic() + 0.35
            while time.monotonic() < until:
                ed.pump()
            assert ready(), (key, ed.screen)
            frames.append((key, menu_grid(ed)))
        assert (root / "demo.c").read_bytes() == SOURCE.encode()
        ed.send(":w! written.c\r", frame=False)
        target = root / "written.c"
        ed.wait(lambda: target.exists() and target.read_bytes() == SAVED)
        return frames


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("--clangd", default="clangd")
    parser.add_argument("--sync", action="store_true", help="run clangd on its main thread")
    args = parser.parse_args()
    cmd = shutil.which(args.clangd)
    if not cmd:
        parser.error("Please provide the path to an installed clangd")
    expected = run(args.red.resolve(), True, cmd, sync=args.sync)
    actual = run(BINARY, False, cmd, sync=args.sync)
    failed = 0
    for (key, old), (_, new) in zip(expected, actual, strict=True):
        diff = difference(old, new)
        if diff:
            failed += 1
            print(f"{key!r} {diff}")
    print(f"{len(actual) - failed}/{len(actual)} clangd frames matched. Both saved the expected bytes.")
    if failed:
        raise SystemExit(1)
