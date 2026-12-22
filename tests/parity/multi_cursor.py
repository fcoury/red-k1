"""Replay Vim multi-cursor changes and navigation against the Rust editor."""

import argparse
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from editor import compare_cases

TWO = "foo foo"
OCCURRENCES = "foo foo foo foo"
LINES = "abcdef\nabcdef\nabcdef\nabcdef"
DOWN = "<C-Down>"
UP = "<C-Up>"
NEXT = "<C-n>"


def cases():
    rows = []

    def add(label, text, *sequences):
        for i, sequence in enumerate(sequences):
            keys = re.findall(r"<[^>]+>|.", sequence)
            assert "".join(keys) == sequence
            rows.append(dict(id=f"multi-{label}-{i}", initial=text, keys=keys))

    pair = NEXT * 2
    add("word", "foo foo foo_bar foo", pair + "cbar<Esc>u<C-r>", NEXT * 3 + "ci<Esc>u")
    add("visual", "foobar foo foobar", "vll" + NEXT + "cX<Esc>u", "llvhh" + NEXT + "iX<Esc>u")
    add("accent", "a á a", "v" + NEXT + "cX<Esc>u")
    add("seed", "foo foo", "vll" + NEXT + "<Esc>gvcX<Esc>u")
    add("multiline", "foo\nfoo", "vj" + NEXT + "<Esc>")
    add("wrap", "foo foo", NEXT * 4 + "cx<Esc>u")
    add(
        "navigate",
        OCCURRENCES,
        pair + "NNn<Esc>",
        pair + "NqQQ",
        pair + "qcx<Esc>u",
        pair + "q" + NEXT + "y",
        NEXT + "nNn<Esc>",
        pair + "Q" + NEXT + "cX<Esc>u",
    )
    add("anchor", "foo foo", pair + "$<Tab><Tab><Esc>")
    add(
        "edits",
        "foo foo",
        *(
            pair + keys
            for keys in (
                "iX<Esc>u",
                "aX<Esc>u",
                "cX<BS>Y<Esc>u",
                "du",
                "xu",
                "diX<Esc>uu",
                "dpuu",
                "y",
                "ypu",
                "yPu",
                "c入<Esc>u",
                "y<Esc>p",
                "xA!<Esc>u",
            )
        ),
    )
    add("adjacent", "aaaa", "vl" + NEXT + "diX<Esc>uu")
    add("unicode", "café café café", pair + "du", pair + "y", pair + "c雪<Esc>u")
    add("combining", "áb áb", pair + "a<BS>雪<Esc>u", "v" + NEXT + "cX<Esc>u")
    add("vertical", "abcdef\nab\n\nabcdef", "4l" + DOWN + "iX<Esc>u")
    add("direction", LINES, "jll" + DOWN + UP * 2 + "<Esc>", "Gll" + UP * 2 + "iβ<Esc>u")
    add("blank", "a\n\nb", DOWN * 2 + "iX<Esc>u")
    add("tabs", "\tabc\n    abc\n\tabc", "l" + DOWN * 2 + "iX<Esc>u")
    add("boundary", "foo", UP, DOWN)
    add("promote", "foo bar\nfoo baz", DOWN + NEXT + "cX<Esc>u")
    add("overlap", OCCURRENCES, pair + "$du", pair + "$cX<Esc>u")
    add(
        "extend",
        LINES,
        *(
            "ll" + DOWN + keys + "cX<Esc>u"
            for keys in (
                "<S-Right>",
                "<S-Left>",
                "<Tab>",
                "<Tab>e",
                "<Tab>0",
                "<Tab>$",
                "<Tab>lohh",
                "<Tab>h",
                "<Tab>l",
                "<Tab>b",
                "<Tab>w",
                "<Tab>l<Tab>",
            )
        ),
    )
    add("collapse", LINES, "ll" + DOWN + "<Tab>e<Tab>iX<Esc>u")
    add("graphemes", "a👨‍👩‍👧b\na👨‍👩‍👧b", "l" + DOWN + "<S-Right>cX<Esc>u")
    add("word-step", "foo bar\nfoo baz", DOWN + "<Tab>wcX<Esc>u")
    add("punctuation", "a..c ;.d", "l" + pair + "cX<Esc>u")
    add("space", "a  c d", "l" + pair + "cX<Esc>u")
    add("punctuation_regex", "a+_ ++ a+", "l" + NEXT * 3 + "du")
    add("escaped", "a(b[ca(b[c", "vl" + NEXT + "cX<Esc>u")
    add("unicode_run", "α_α α α2 β α", "w" + pair + "cX<Esc>u")
    add("whole", "cat scatter cat_ cat CAT cat", "w" + NEXT * 2 + "d", NEXT * 3 + "y")
    add("miss", "  \n\nhi\n", "j" + NEXT + "xiX<Esc>u", DOWN * 2 + UP + "iX<Esc>u")
    add("adjacent_stop", "....", "lv" + NEXT * 2 + "xiu<Esc>u", "lvl" + NEXT + "d")
    add("end_caption", "aaabbb\naab\nxyz\nx", "3l" + DOWN + "x", "3l" + DOWN + "iX<Esc>u")
    add("emptyrow", "a\nb\n", DOWN * 2 + "iX<Esc>u", "G" + DOWN + "iX<Esc>u")
    add("reverse_add", LINES, "j3l" + DOWN + UP + UP + DOWN + "iX<Esc>u")
    add("wide_gap", "a🌊bb\nzz🌊zz\n1234\n", "ll" + DOWN + "iX<Esc>u")
    add("linewise", "AA\nfoo foo\ntail", "yyj" + pair + "pu", "yyj" + pair + "Pu", "yyj" + pair + "xy")
    add("lines_tail", "AA\nfoo foo", "yyj" + pair + "pu", "yyj" + pair + "Pu")
    add(
        "selected_paste",
        "Z\nfoo foo",
        "ylj" + pair + "pu",
        "ylj" + pair + "Pu",
        "ylj" + pair + "xp",
        "ylj" + pair + "xP",
        "ylj" + pair + "pcy<Esc>uu",
    )
    add("block_paste", "A\nBB\nfoo foo foo", "<C-v>jly3G0" + NEXT * 3 + "p", "<C-v>jly3G0" + NEXT * 3 + "xP")
    add("insert_after_delete", "foo\nfoo\nkeep", pair + "diX<Esc>uu", pair + "xiX<Esc>uu")
    add("adjacent_edit", "..x", pair + "diX<Esc>uu", pair + "xiX<Esc>uu")
    add("paste_text", TWO, pair + "dPuu", pair + "dp", pair + "xP", pair + "yiZ<Esc>u")
    add(
        "selected_motion",
        TWO,
        *(
            pair + move + "iX<Esc>u"
            for move in ("0", "$", "o", "ol", "hh", "ll", "w", "e", "<Tab>", "<Tab><Tab>", "<S-Left>")
        ),
    )
    add("overlap_edit", "foo foo xyz", pair + "0d", pair + "0cQ<Esc>", pair + "0yP")
    add(
        "cross",
        "foo bar\nfoo bar\nfoo bar",
        pair + "jiX<Esc>u",
        pair + "<Esc>iX<Esc>u",
        pair + "<C-w>vxiX<Esc>u",
        pair + "<C-w>siX<Esc>u",
    )
    add("secondary", "aαb\ncλd", "l" + DOWN + "iX<BS>Z<Esc>u", "l" + DOWN + "i<BS>Y<Esc>u")
    add(
        "movement",
        "a bc\ndefg\nlast",
        *(
            DOWN + "i" + action + "Z<Esc>u"
            for action in ("<Enter>", "<Tab>", "<Delete>", "<Right>", "<Left>", "<Down>")
        ),
    )
    add("end_after", TWO, pair + "aZ<Esc>iK<Esc>uu", pair + "iX<Esc>cM<Esc>uu")
    add("selection_to_cursor", OCCURRENCES, pair + "QnNqQ<Esc>", pair + "Qq" + NEXT + "d")
    add("eof", "hello\nabcdef\n", DOWN * 2 + "iX<Esc>u", DOWN * 2 + UP + "iX<Esc>u")
    add(
        "restart",
        "word\n  abc\nxyz",
        *(
            DOWN + "i" + event + "Z<Esc>u"
            for event in ("<Enter><Right>", "<Tab><Right>", "<BS>", "<C-x>", "<C-l>", "<C-c>", "<Enter><BS>")
        ),
    )
    long_row = "a " * 121 + "\n"
    add("wrapped_end", long_row + "second\n", "G" + DOWN + "iX<Esc>u")
    add("sparse", "target\n" + "other words\n" * 502 + "target", NEXT + "NcX<Esc>u", pair + "cX<Esc>u")
    add("touching", "aaaaa\n", "lvl" + NEXT + "cX<Esc>u", "lv" + NEXT + "NdiX<Esc>uu")
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("oracle", type=Path)
    parser.add_argument("--report", type=Path)
    parser.add_argument("groups", nargs="*")
    args = parser.parse_args()
    rows = [item for item in cases() if not args.groups or item["id"].split("-")[1] in args.groups]
    if not rows:
        parser.error("No matching histories")
    compare_cases(args.oracle.resolve(), args.report, rows)
