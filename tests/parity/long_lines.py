"""Compare wrapped viewport moves, exact edits and undo on long source lines."""

import argparse
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from git_dashboard import BINARY, ESC, first_launch, settle
from terminal_views import difference, grid, styled_cells

SAVE = ":w\r"
END = ["$", "g0", "gj", "gk", "0"]
EDIT = ["x", SAVE, "u", SAVE]
PAGES = ["\x04", "\x04", "\x15"]
NEXT, PREVIOUS = "\x1b[<65;12;6M", "\x1b[<64;12;6M"
CASES = {
    "boundary": ["gj", "gj", "gk", "g$", "g0", "0"],
    "over": ["gj", "gj", "gk", "g$", "g0", "0"],
    "counts": ["3|", "gj", "gk", "7gj", "3gk", "11gj", "10gk"],
    "beyond-screen": ["30gj", "10gk", "25gj", "20gk", *EDIT],
    "large-count": ["100gj", "76gk", "40gj", *EDIT],
    "end": END,
    "columns": ["3020|", "g$", "g0", "gk", "gj", "$"],
    "middle": ["9001|", "gj", "gk", *EDIT],
    "edit": ["$", *EDIT],
    "jump": ["G", "k", "gg", "2G", "$", "j"],
    "jump-edit": ["2G", "$", *EDIT],
    "jump-edit-fast": ["2G$x", SAVE, "u", SAVE],
    "jump-back": ["G", "2k", "G", "k", "k"],
    "jump-target": ["G", "k", "gk", "g$", "j"],
    "last-page": ["32gj", "g0", "gk", "gj", "gj", "$"],
    "many-after": ["30gj", *EDIT],
    "none-after": ["30gj", *EDIT],
    "no-scrolloff": ["30gj", *EDIT],
    "enter": ["G", "0", "k", "j", "k", "$", "j"],
    "resize": ["$", (62, 16), (119, 30), "g0", "0"],
    "split": [":vs\r", "$", "\x17w", "gj", "\x17w"],
    "pages": [*PAGES, "$", "\x15", "\x04", "0"],
    "wheel": [NEXT, NEXT, PREVIOUS, NEXT, NEXT, NEXT],
    "click": ["\x1b[<0;31;9M\x1b[<0;31;9m", *EDIT],
    "nowrap": ["$", "0", "3000|", "l", "$", "0"],
    "tabs": ["gj", "g$", "gj", "gj", "gk"],
    "indent": ["gj", "gj", "g0", "g^", "g$"],
    "unicode": ["gj", "gj", "gk", "g$", "$", "0"],
    "unicode-edit": ["9000|", "gj", *EDIT],
    "combining": ["gj", "g$", "gj", "gk"],
    "tight": [(35, 10), *PAGES, "$", "0"],
    "helix": ["l", "l", "gL", "gh", "j", "k"],
    "helix-end": ["gl", "h", "gh", "j"],
    "helix-wheel": [NEXT, NEXT, PREVIOUS, "l", "j"],
    "helix-wrap": ["j", "j", "3j", "k", "gj", "gk"],
    "helix-wrap-scroll": ["j", NEXT, NEXT, PREVIOUS, "l", "j"],
    "helix-wrap-replace": ["j", NEXT, NEXT, PREVIOUS, "rZ", SAVE, "u", SAVE],
    "helix-wrap-insert": ["j", NEXT, NEXT, PREVIOUS, "iZ", ESC, SAVE, "u", SAVE],
    "helix-wrap-count": ["40j", "18k", "100j", "100k"],
    "helix-wrap-end": ["gl", "k", "j", "gh", "j"],
}


def source(name):
    line = "".join(f"{i:05d}|" for i in range(6000))
    if name in ("boundary", "over"):
        line = line[:16384 + (name == "over")]
    if name == "tabs":
        line = "\t0123\tabcdef" * 2000
    if name == "indent":
        line = "     " + line
    if name.startswith("unicode"):
        line = "🌊α中abc" * 4300
    if name == "combining":
        line = "x👩‍💻e\u0301q" * 1800
    if name.startswith("jump"):
        return "first\n" + line[:-1] + "Z\nafter\nlast\n"
    if name == "many-after":
        return line + "\n" + "tail\n" * 5
    if name == "none-after":
        return line + "\n"
    if name == "last-page":
        return line[:3489] + "\n"
    return line + "\nafter\n"


def run(exe, reference, home, name, steps=None):
    text = source(name)
    options = ["key_hints.enabled=false", "completion.auto_trigger=false", "formatting.on_save=false"]
    if name.startswith("helix"):
        options.append("editing_model=helix")
    if name.startswith("helix-wrap"):
        options.append("wrap=true")
    if name == "nowrap":
        options.append("wrap=false")
    if name == "no-scrolloff":
        options.append("scrolloff=0")
    with first_launch(exe, reference, name="sample.txt", home=home, content=text, options=options) as (ed, cfg):
        ed.send("q")
        ed.wait(lambda: "Take the guided tour" not in ed.screen)
        settle(ed, 0.17)
        frames = [(*grid(ed), styled_cells(ed))]
        files = []
        for key in steps if steps is not None else CASES[name]:
            before = ed.frames
            if isinstance(key, tuple):
                ed.resize(*key)
            else:
                ed.send(key, frame=False)
            if key == SAVE:
                ed.wait(lambda: ed.frames > before and "written" in ed.lines.get(ed.rows, "").lower())
            settle(ed, 0.19)
            # The reference can publish the g prefix before it finishes
            # traversing hundreds of wrapped rows for a counted motion.
            if isinstance(key, str) and key.endswith(("gj", "gk")):
                ed.wait(lambda: not ed.lines.get(ed.rows, "").strip(), timeout=15)
            frames.append((*grid(ed), styled_cells(ed)))
            if key == SAVE:
                files.append((home / "sample.txt").read_bytes())
        if files:
            assert files[0] != text.encode() and files[-1] == text.encode(), name
            if name in ("helix-wrap-replace", "helix-wrap-insert"):
                stop = 93 if name == "helix-wrap-replace" else 92
                assert files[0] == (text[:92] + "Z" + text[stop:]).encode(), name
            if name.startswith("jump-edit"):
                assert files[0] == text.replace("Z", "").encode(), name
        return frames, files


# 2G$ leaves the reference's final Z off screen, yet x removes that byte.
# Approach the same target from below to obtain a complete Rust frame
# for the corrected viewport. Compare the original saves in both runs.
CORRECTIONS = {
    "jump": {5: 1, 6: 2},
    "jump-edit": {2: 1, 5: 4, 6: 5},
    "jump-edit-fast": {3: 4, 4: 5},
}


def check_wheel(before, old, new, returned):
    # Rust #536 moves a second cursor as the wheel scrolls, but rZ and
    # Insert still act on byte 92. The pre-scroll model owns the status.
    assert old[1:3] == ((5, 1), None) and new[1:3] == (None, None)
    assert old[0][:-2] == new[0][:-2]
    assert new[0][-2:] == before[0][-2:] and "1:93" in new[0][-2]
    if returned:
        assert new == before, difference(new, before)
    else:
        # Red scrolls by three source lines, onto the empty EOF row.
        assert all(row == "" for row in new[0][:-2])
    status = len(new[0]) - 1
    assert [c for c in new[3] if c[0] >= status] == [c for c in before[3] if c[0] >= status]
    changed = []
    for ref, port in zip(old[3], new[3], strict=True):
        y, x = ref[:2]
        if y >= status:
            break
        assert ref[:4] == port[:4]
        if ref[4:] != port[4:]:
            changed.append((y, x))
            if not returned:
                assert port[4:] == (b"216;216;222", b"16;16;20")
    assert changed == ([(1, 4), (2, 4)] if returned else [(1, i) for i in range(4, 96)])


def compare(red, cases):
    count = failures = saves = saved_differences = corrected = wheel = 0
    for name in cases:
        with tempfile.TemporaryDirectory(dir="/tmp", prefix="rk-wrap-") as tmp:
            home = Path(tmp).resolve() / "home"
            original, expected = run(red, True, home, name)
            home.rename(home.with_name("rust"))
            correction = CORRECTIONS.get(name, {})
            if correction:
                steps = ["G0kgkg$", *(["j"] if name == "jump" else EDIT)]
                revealed, checked = run(red, True, home, name, steps)
                assert expected == checked and revealed[1][1] == (32, 22)
                assert revealed[1][0][21][31] == "Z"
                home.rename(home.with_name("revealed"))
            port, actual = run(BINARY, False, home, name)
            if expected != actual:
                print(name, "saved bytes differ", [len(s) for s in expected], [len(s) for s in actual])
                saved_differences += sum(x != y for x, y in zip(expected, actual, strict=True))
            saves += len(actual)
            for i, (a, b) in enumerate(zip(original, port, strict=True)):
                if name in ("helix-wrap-scroll", "helix-wrap-replace", "helix-wrap-insert") and i in (2, 3, 4):
                    check_wheel(original[1], a, b, i == 4)
                    wheel += 1
                    continue
                if i in correction:
                    assert a[1] == ((9, 1) if name == "jump" and i == 6 else (96, 24))
                    assert a[0][-2:] == b[0][-2:], (name, i)
                    correct = revealed[correction[i]]
                    assert b == correct, (name, i, difference(correct, b))
                    corrected += 1
                    continue
                count += 1
                if reason := difference(a, b):
                    print(name, i, repr(CASES[name][i - 1] if i else "initial"), reason)
                    failures += 1
    print(f"{count-failures}/{count} long-line screens, {corrected} checked viewport corrections, {wheel} wheel corrections, "
          f"{saves-saved_differences}/{saves} saves matched.")
    if failures or saved_differences:
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    args = parser.parse_args()
    compare(args.red.resolve(), args.cases or CASES)
