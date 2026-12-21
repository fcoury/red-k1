"""Follow Git hunks and compare cursor history, signs, index contents and exact saves."""

import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from git_dashboard import BASE, ESC, SOURCE, git, prepare, settle
from terminal_views import difference, grid, styled_cells
from welcome import BINARY, first_launch

MULTI = "fn main() {\n    fresh();\n" + "    bar();\n" * 9 + "    fresh();\n}\n"
CASES = {
    "multiple": ["]h", "]h", "]h", "[h", "[h", "\x0f", "\t"],
    "boundary": ["[h", ESC, "]h", "]h", ESC, "\x0f", "\t"],
    "delete": ["2l", "]h", "x", ":w!\r", "u", ":w!\r"],
    "clean": ["]h", "[h", ESC],
    "commands": [":GitHunkNext\r", ":GitHunkPrevious\r", ":GitHunkNext\r"],
    "disabled": ["]h", "[h", ESC, " hs", " hu"],
    "keys": ["j", " hs", " hu"],
    "dirty": ["j", "iUNSAVED", ESC, " hs", " hu"],
    "stage": ["j", ":GitHunkStage\r", ":GitHunkUnstage\r"],
    "empty": ["j", "]h", "[h", ESC],
    "idle": ["poll"],
}


def snapshot(ed, root):
    # Normalize only the generated eight-character directory suffix.
    rows, cursor, native = grid(ed)
    cells = styled_cells(ed)
    if root.name in rows[-1]:
        assert rows[-1].startswith(f'✓ "{root}/sample.rs"'), rows[-1]
        rows[-1] = rows[-1].replace(root.name, "#" * len(root.name))
        cells = [
            (y, x, rows[-1][x], *style) if y == ed.rows and x < len(rows[-1]) else (y, x, ch, *style)
            for y, x, ch, *style in cells
        ]
    return rows, cursor, native, cells


def run(exe, reference, case):
    text = MULTI if case == "multiple" else SOURCE

    def setup(root, env):
        prepare(root, env, case if case in ("empty", "clean") else "one")
        if case == "multiple":
            source = root / "sample.rs"
            source.write_text(text.replace("fresh", "old"))
            git(root, env, "add", source.name)
            git(root, env, "commit", "-qm", "Two changes")
            source.write_text(text)

    frames, index, saved = [], [], []
    with first_launch(
        exe,
        reference,
        options=["key_hints.enabled=false"],
        content=text,
        name="sample.rs",
        prepare=setup,
        enable_git=case != "disabled",
    ) as (ed, cfg):
        root = cfg.parents[1]
        path = root / "sample.rs"
        ed.send("q")
        ed.wait(lambda: "Take the guided tour" not in ed.screen)
        for step in ["", *CASES[case]]:
            if step == "poll":
                ed.wait(lambda: ed.lines.get(2, "").startswith("~"), timeout=10)
            elif step:
                ed.send(step, frame=False)
            if step == ":w!\r":
                ed.saved(path)
                saved.append(path.read_bytes())
                ed.wait(lambda: ed.lines.get(2, "").startswith("~"))
            elif case in ("keys", "stage") and step != "j" and step:
                marker = "┃" if step in (" hs", ":GitHunkStage\r") else "~"
                ed.wait(lambda: ed.lines.get(2, "").startswith(marker))
            elif step == " hs" and case == "dirty":
                ed.sees("Git rejected the selected patch")
            settle(ed, 0.4 if not step or str(step).startswith(":") else 0.24)
            index.append(git(root, ed.env, "ls-files", "--stage", "-z"))
            if case in ("keys", "stage"):
                staged = step in (" hs", ":GitHunkStage\r")
                assert git(root, ed.env, "show", ":sample.rs") == (SOURCE if staged else BASE).encode()
            else:
                assert index[-1] == index[0], (case, step)
            assert path.read_bytes() == (saved[-1] if saved else text.encode())
            frames.append(snapshot(ed, root))
        if case == "multiple":
            assert [f[1][1] for f in frames] == [1, 2, 12, 12, 2, 2, 12, 2]
        if case == "delete":
            assert saved == [SOURCE.replace("    fresh", "   fresh").encode(), SOURCE.encode()]
        if case == "dirty":
            assert "UNSAVED" in ed.screen
    return frames, index, saved


def compare(red, cases):
    total = passed = writes = 0
    for name in cases:
        before, original, saved = run(red, True, name)
        after, index, actual = run(BINARY, False, name)
        assert original == index and saved == actual, name
        writes += len(saved)
        for i, (old, new) in enumerate(zip(before, after, strict=True)):
            total += 1
            diff = difference(old, new)
            if diff:
                print(f"{name} {i} {diff}")
            else:
                passed += 1
    print(f"{passed}/{total} styled Git hunk frames, {total} indexes and {writes} saves matched.")
    return passed == total


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    args = parser.parse_args()
    if not compare(args.red.resolve(), args.cases or CASES):
        raise SystemExit(1)
