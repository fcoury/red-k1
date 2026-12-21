"""Exercise C field completion and argument help against an installed clangd."""

import argparse
import json
from pathlib import Path
import shutil
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from terminal_views import STYLE, difference, menu_grid
from welcome import BINARY, first_launch

SOURCE = """struct Box { int height; int radius; };
int radius_of(struct Box value) {
    return value;
}
"""
SAVED = SOURCE.replace("return value;", "return value.radius;").encode()


def server_options(clangd, sync):
    flags = ["--background-index=false", "--clang-tidy=false", "--header-insertion=never"]
    if sync:
        flags.append("--sync")
    return [
        "lsp.enabled=true",
        f"lsp.servers.c.command={json.dumps(clangd)}",
        f"lsp.servers.c.args={json.dumps(flags)}",
        'lsp.servers.c.language_id="c"',
        'lsp.servers.c.file_extensions=["c"]',
        "completion.buffer_words=false",
    ]


def run(exe, reference, clangd, *, sync=False):
    options = server_options(clangd, sync)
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


CALL = """int add(int left, int right) { return left + right; }
int total(void) {
    return add;
}
"""
RESULT = CALL.replace("return add;", "return add(11, 31);").encode()


def arguments(exe, reference, clangd, sync, helix):
    options = server_options(clangd, sync) + ["key_hints.enabled=false", "completion.auto_trigger=false"]
    if helix:
        options.append("editing_model=helix")
    with first_launch(exe, reference, name="demo.c", content=CALL, options=options) as (ed, folder):
        root = folder.parents[1]
        ed.send("q")
        ed.wait(lambda: "■" in ed.lines.get(3, ""), timeout=12)
        frames = []
        jump, redo = ("2j14l", "U") if helix else ("2j$", "\x12")
        for key, parameter in [
            (jump, None), ("i", None), ("(", b"int left"), ("11", b"int left"),
            (",", b"int right"), (" 31", b"int right"), (")", None),
            ("\x1b", None), ("u", None), (redo, None),
        ]:
            ed.send(key, frame=False)
            if parameter:
                ed.wait(lambda: any(
                    b"1;" in flags and run == parameter for line in ed.ansi_rows.values()
                    for flags, _, _, run in STYLE.findall(line)
                ), timeout=8)
            else:
                ed.wait(lambda: " Signature " not in ed.screen, timeout=8)
            # Reparse diagnostics and signature help travel independently.
            until = time.monotonic() + 0.4
            while time.monotonic() < until:
                ed.pump()
            if key == "u":
                assert "return add;" in ed.lines[3] and "■" in ed.lines[3]
            if key in (")", redo):
                assert "return add(11, 31);" in ed.lines[3] and "■" not in ed.lines[3]
            frames.append((key, menu_grid(ed)))
        assert (root / "demo.c").read_bytes() == CALL.encode()
        ed.send(":w! written.c\r", frame=False)
        target = root / "written.c"
        ed.wait(lambda: target.exists() and target.read_bytes() == RESULT)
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
    for helix in (False, True):
        expected.extend(arguments(args.red.resolve(), True, cmd, args.sync, helix))
        actual.extend(arguments(BINARY, False, cmd, args.sync, helix))
    failed = 0
    for (key, old), (_, new) in zip(expected, actual, strict=True):
        diff = difference(old, new)
        if diff:
            failed += 1
            print(f"{key!r} {diff}")
    print(f"{len(actual) - failed}/{len(actual)} clangd frames matched. Both saved the expected bytes.")
    if failed:
        raise SystemExit(1)
