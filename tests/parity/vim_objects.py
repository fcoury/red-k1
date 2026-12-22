"""Compare Vim text objects and cursor goals with edits, exact files and undo."""

import argparse
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from git_dashboard import settle
from terminal_views import difference, saved_grid
from welcome import first_launch, BINARY

TEXT = "a🌊écde\n  second line\n\tlast\n"
ESC, END = "\x1b", "\x1b[F"
WORDS = "before\n  second line  \n\n next.name_2(value);\nfinal line\n"
TOKENS = "a🌊écde\nhello,world!  next\n  βeta  雪.終\ntabs\t\there\nlast\n"
GOALS = "ab\nlonger line\n\nx\n\tother\n🌊\nécho\nlast\n"
CASES = {
    "visual-change": ("alpha beta", ["v", "w", "c", "REPLACED", ESC], "REPLACEDeta"),
    "visual-change-lines": ("one\ntwo\nthree", ["V", "j", "c", "X", ESC], "X\nthree"),
    "family-word": ("👨‍👩‍👧‍👦 abc def", ["l", "w", "w", "b", "dw"], "👨‍👩‍👧‍👦 def"),
    "word-delete": ("alpha beta gamma", ["w", "diw"], "alpha  gamma"),
    "word-around": ("alpha beta gamma", ["w", "daw"], "alpha gamma"),
    "word-change": ("alpha beta gamma", ["w", "ciwBETA", ESC], "alpha BETA gamma"),
    "macro-bang": ('println!("hi");', ["diw"], '!("hi");'),
    "macro-visual": ('println!("hi");', ["viw", "x"], '!("hi");'),
    "indent": (TEXT, ["j", "diw"]),
    "indent-change": (TEXT, ["j", "ciwX", ESC]),
    "indent-select": (TEXT, ["j", "viw", "d"]),
    "indent-wide": (TEXT, ["j", "viW", "x"]),
    "indent-around": (TEXT, ["j", "daw"]),
    "indent-count": (WORDS, ["j", "d2iw"]),
    "around": (WORDS, ["j", "w", "daw"]),
    "trailing": (WORDS, ["j", "$", "diw"]),
    "middle": (WORDS, ["j", "w", "d2iw"]),
    "third": (WORDS, ["j", "w", "3diw"]),
    "cross": (WORDS, ["j", "2w", "d2aw"]),
    "punctuation": (TOKENS, ["j", "5l", "diw"]),
    "punctuation-count": (TOKENS, ["j", "d2iw"]),
    "punctuation-big": (TOKENS, ["j", "diW"]),
    "punctuation-around": (TOKENS, ["j", "5l", "daW"]),
    "ideogram": (TOKENS, ["2j", "2w", "diw"]),
    "accent": (TOKENS, ["2l", "viw", "x"]),
    "wave": (TOKENS, ["l", "diw"]),
    "tabs": (TOKENS, ["3j", "4l", "diw"]),
    "nonbreaking": ("left\u00a0right\nkeep\n", ["4l", "diw"]),
    "end": (TEXT, ["$", "j", "x"]),
    "end-key": (TEXT, [END, "j", "x"]),
    "end-visual": (TEXT, ["v", "$", "j", "d"]),
    "end-line": (TEXT, ["V", "$", "j", ESC, "x"]),
    "end-count": (GOALS, ["$", "3j", "j", "x"]),
    "end-empty": (GOALS, ["$", "2j", "j", "k", "k", "x"]),
    "end-wide": (GOALS, ["$", "5j", "j", "x"]),
    "end-wide-direct": (GOALS, ["6G", "$", "x"]),
    "end-wide-vertical": (GOALS, ["$", "5j", "x"]),
    "end-wide-multi": ("abc\nab🌊\nz\n", ["$", "j", "x"]),
    "end-tab-direct": ("a\t\nz\n", ["$", "x"]),
    "end-tab-vertical": ("abc\na\t\nz\n", ["$", "j", "x"]),
    "end-reset": (GOALS, ["$", "h", "j", "x"]),
    "end-top": (TEXT, ["$", "G", "k", "x"]),
    "end-up": (TEXT, ["G", "$", "k", "x"]),
    "end-undo": (GOALS, ["$", "j", "x", "u", "k", "j", "x"]),
    "end-escape": (GOALS, ["$", ESC, "j", "x"]),
    "end-exit-visual": (GOALS, ["v", "$", ESC, "j", "x"]),
    "end-enter-visual": (GOALS, ["$", "v", "j", "d"]),
    "end-up-in-visual": (TEXT, ["j", "v", "$", "k", "d"]),
    "end-down-in-visual": (TEXT, ["j", "v", "$", "j", "d"]),
    "wide-escape": (TEXT, ["j", "v", "2l", "k", ESC, "x"]),
    "wide-escape-next": (TEXT, ["j", "v", "2l", "k", ESC, "j", "x"]),
    "swap": (TEXT, ["l", "v", "2l", "o", "j", "d"]),
    "swap-upper": (TEXT, ["l", "v", "2l", "O", "j", "d"]),
    "swap-back": (TEXT, ["j", "v", "k", "o", "l", "d"]),
    "swap-lines": (TEXT, ["l", "V", "j", "o", "j", "d"]),
}


def run(exe, reference, home, name, case, changed=True, helix=False, *, filename="file.txt",
        overrides=(), prepare=None, welcome=True):
    source, steps, *expected = case
    options = ["key_hints.enabled=false", "completion.auto_trigger=false", "formatting.on_save=false"]
    if helix:
        options.append("editing_model=helix")
    options.extend(overrides)
    views, writes = [], []
    with first_launch(
        exe, reference, name=filename, home=home, options=options, content=source, prepare=prepare, expect_welcome=welcome,
    ) as (ed, _):
        path = home / filename
        if welcome:
            ed.send("q")
        ed.sees("NOR" if helix else "NORMAL")
        for key in [*steps, ":w!\r", "u", ":w!\r"]:
            ed.send(key, frame=False)
            if key.startswith(":w"):
                ed.saved(path)
                writes.append(path.read_bytes())
            settle(ed, 0.13)
            views.append(saved_grid(ed, path))
        assert writes[1] == source.encode(), (name, writes)
        if expected:
            assert writes[0] == expected[0].encode(), (name, writes)
        if reference:
            assert (writes[0] != writes[1]) == changed, (name, writes)
    return views, writes


def compare(red, names, cases=CASES, unchanged=(), helix=(), launch=None, correction=None,
            correction_label="Vim cursor corrections (#535)", expected_edits=None):
    total = saved = mismatches = different = corrected = separate = 0
    for name in names:
        with tempfile.TemporaryDirectory(dir="/tmp", prefix="rk-word-") as tmp:
            home = Path(tmp).resolve() / "work"
            options = launch(name) if launch else {}
            original, wanted = run(
                red, True, home, name, cases[name], name not in unchanged, name in helix, **options,
            )
            home.rename(home.with_name("red"))
            actual, results = run(BINARY, False, home, name, cases[name], helix=name in helix, **options)
            for i, (a, b) in enumerate(zip(original, actual, strict=True)):
                if correction and correction(name, i, a, b):
                    corrected += 1
                    continue
                total += 1
                if diff := difference(a, b):
                    mismatches += 1
                    print(name, i, diff)
            saved += len(wanted)
            if expected_edits and name in expected_edits:
                original_edit, fixed_edit = expected_edits[name]
                assert results[0] == fixed_edit, (name, results[0], fixed_edit)
                if wanted[0] != fixed_edit:
                    assert wanted[0] == original_edit, (name, wanted[0], original_edit)
                    # run() independently checked each undo against the input.
                    assert wanted[1] == results[1]
                    separate += 1
                    saved -= 1
                    continue
            if wanted != results:
                print(name, "saves", wanted, results)
                different += sum(a != b for a, b in zip(wanted, results, strict=True))
    if separate:
        print(f"Verified {separate} intentionally different saves against both byte strings.")
    if corrected:
        print(f"Verified {corrected} separate {correction_label}.")
    print(f"{total-mismatches}/{total} editing grids and {saved-different}/{saved} exact saves matched.")
    if mismatches or different:
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    args = parser.parse_args()
    compare(args.red.resolve(), args.cases or CASES)
