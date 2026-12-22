"""Check the rendered target of Vim navigation with an actual edit, exact save and undo."""

import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from movement import CHARACTERS, CLOSERS, MARKS, PARAGRAPHS, SYMBOLS, UNICODE, WRAPPED
from vim_objects import ESC, compare

CTRL_O = "\x0f"
WORDS = "abc\n\n  def ghi\njkl\n\nmno\n"
LINES = "\n".join(f"row {i:02} words" for i in range(1, 81)) + "\n"
CASES = {
    "paragraph-count": (PARAGRAPHS, ["2}", CTRL_O, "j", "x"]),
    "paragraph-back": (PARAGRAPHS, ["G", "2{", CTRL_O, "k", "k", "x"]),
    "paragraph-visual": (PARAGRAPHS, ["v", "2}", "d"]),
    "paragraph-history": (PARAGRAPHS, ["3}", CTRL_O, CTRL_O, "\t", "j", "j", "rX"]),
    "sentence": (WRAPPED, ["2)", "j", "x"]),
    "sentence-back": (WRAPPED, ["G", "2(", CTRL_O, "x"]),
    "sentence-visual": (WRAPPED, ["v", "2)", "d"]),
    "sentence-delete": (WRAPPED, ["d2)"]),
    "sentence-change": (PARAGRAPHS, ["c2)", "new", ESC]),
    "sentence-closers": (CLOSERS, ["2)", "(", "x"]),
    "sentence-unicode": (UNICODE, [")", "x"]),
    "sentence-accent": (UNICODE, ["2)", "rZ"]),
    "sentence-spaces": ("One. Two!\n\tThree", [")", "rX"]),
    "word-delete": (WORDS, ["2dw"], "  def ghi\njkl\n\nmno\n"),
    "word-blank": (WORDS, ["w", "dw"], "abc\n  def ghi\njkl\n\nmno\n"),
    "word-change": (WORDS, ["w", "cw", "here", ESC], "abc\nhere\n  def ghi\njkl\n\nmno\n"),
    "word-end": ("word\nnext\nlast\n", ["G", "2l", "w", "x"]),
    "word-forward": ("one\n\n\nlast", ["2W", "2b", "x"]),
    "word-visual": (WORDS, ["v", "2w", "d"]),
    "word-indent": ("    \n\n   b\n\n \t\n\nend", ["2dw"]),
    "word-save-crlf": ("abc\r\n\r\n  def\r\n", ["2dw"], "  def\r\n"),
    "pair-yank": ("foo(bar[baz]) + two", ["y%", "$", "p"]),
    "initial-registers": ("one\ntwo\n", [":registers\r", ESC, "x"]),
    "line-registers": ("one\ntwo\nthree\n", ["dd", ":registers\r", ESC]),
    "word-registers": ("one\n\n  two\nthree\n", ["2dw", ":registers\r", ESC]),
    "small-registers": ("Àβ α\n", ["x", ":registers\r", ESC]),
    "tab-registers": ("a\tb\nc\n", ["dd", ":registers\r", ESC]),
    "mark-shifted": (MARKS, ["ma", "j", "mb", "G", "'a", "'b", "x"]),
    "prior-visual": (MARKS, ["G", "gg", "v", "j", ESC, "''", "x"]),
    "unknown-letter": (MARKS, ["'z", "x"]),
    "unknown-position": (MARKS, ["''", "x"]),
    "unknown-exact": (MARKS, ["``", "x"]),
    "bad-set": (MARKS, ["m9", "x"]),
    "bad-mark": (MARKS, ["'1", "x"]),
    "unknown-special": (MARKS, ["'.", "x"]),
    "unknown-find": (MARKS, [";", "x"]),
    "unknown-reverse": (MARKS, [",", "x"]),
    "failed-find": (MARKS, ["fz", ";", "x"]),
    "failed-till": (MARKS, ["tZ", ",", "x"]),
    "cancel-find": (MARKS, ["f", ESC, "x"]),
    "cancel-mark": (MARKS, ["m", ESC, "x"]),
    "failed-follow": (MARKS, ["fo", "fz", ";", "rQ"]),
    "find-accent": ("Z é a é end", ["fe", "x"], "Z  a é end"),
    "find-accent-repeat": ("Z é a é end", ["fe", ";", "x"], "Z é a  end"),
    "delete-accent": ("Z é a é end", ["dfe"], " a é end"),
    "till-accent": ("Z é a é end", ["dte"], "é a é end"),
    "find-family": ("one 👨‍👩‍👧 and more", ["f👨", "x"], "one  and more"),
    "repeat-till-edit": ("za b c ax a d ax a.", ["ta", "c;", "Q", ESC], "Qax a d ax a."),
    "pair-register": ("foo(bar[baz]) + two", ["d%", ":registers\r", ESC]),
    "prior-line": (MARKS, ["G", "gg", "''", "x"]),
    "prior-exact": (MARKS, ["w", "G", "`'", "x"]),
    "prior-twice": (MARKS, ["G", "gg", "''", "w", "''", "x"]),
    "mark-move": (MARKS, ["w", "ma", "G", "`a", "x"]),
    "mark-count": (MARKS, ["2ma", "w", "x"]),
    "viewport-home": (LINES, ["21j", "2H", "x"]),
    "viewport-last": (LINES, ["75j", "3L", "x"]),
}
for name, text, char in (("ascii", CHARACTERS, "x"), ("wide", SYMBOLS, "👋")):
    for op in "ftFT":
        prefix = ["$"] if op.isupper() else []
        CASES[f"{name}-same-{op}"] = (text, [*prefix, op + char, ";", ";", "x"])
        CASES[f"{name}-count-{op}"] = (text, [*prefix, op + char, "2;", ",", "rX"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    args = parser.parse_args()
    compare(args.red.resolve(), args.cases or CASES, CASES)
