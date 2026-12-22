"""Replay Vim changes at a new location, checking the editor after every key."""

import argparse
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from editor import compare_cases


def cases():
    rows = []

    def add(group, initial, *histories):
        for history in histories:
            keys = re.findall(r"<(?:C-.|Esc|Enter|Tab|BS|Left|Right|Down|Up|Delete)>|.", history)
            assert "".join(keys) == history
            rows.append(dict(id=f"dot-{group}-{history}", initial=initial, keys=keys))

    # Keep the initial strings and input order used by Red's editing tests.
    add("direct", "abc\ndef", "xj.")
    add("insert", "one\ntwo", "iX<Esc>j.", "i.foo<Esc>j.", ">>j.", "oX<Esc>j.")
    add("replace", "ab\ncd", "r.j.", "rXj.")
    add("literal", "a.b\nc.d", "df.j.")
    add("objects", "alpha beta\ngamma delta", "dwj.", "diwj.")
    add("counted", "abcdef", "x2.")
    add("failed", "a\n\nbc", "xjxj.")
    add("short", "abcd\nefgh", "3rXj.0.")
    add("redo", "abc\ndef\nghi", "rXj.2u<C-r>j.uj.")
    add("linewise", "one\ntwo\nthree\nfour", "yyjpj.")
    add("block", "a\nb\nc\nd", "<C-v>jIX<Esc>jj.")
    add("join", "one\n  two\nthree\n  four", "Jj.uu")
    add("end", "one two\nthree four", "wCX<Esc>jw.", "wDjw.")

    words = "one two three\nalpha beta gamma\nsecond row here\nfour five six\n"
    for change in ("iX", "IY", "aZ", "A!", "O+", "o-", "s_", "S!", "Cbar", "cw...", "ciw[?]", "cc@", "Rhi"):
        add("input", words, change + "<Esc>j.uu<C-r><C-r>", change + "<Esc>j2.u")
    for change in ("x", "X", "~", "r.", "dd", "dw", "d$", "D", ">>", "J", "gJ", "guw", "gUw", "g~w"):
        add("normal", words, "l" + change + "j.uu<C-r><C-r>", "l" + change + "j2.u")
    for change in ("d", "x", "rX", "U", "u", "~", ">", "cZ<Esc>"):
        for label, selection in (("chars", "vl"), ("back", "lvh"), ("lines", "Vj"), ("rect", "<C-v>jl")):
            add(label, words, selection + change + "3G0.uu<C-r><C-r>")

    add("indent", words, "Vj>j.", "jVk>j.", "Vj2>2j.", "Vj>j2.", "Vj>jj.u.")
    add("paste", words, "ywPj.uu", "yiwpj.uu", "yypj2.u")
    add("insert-count", words, "3i#<Esc>j.u", "2afoo<Esc>j3.u", "2o+<Esc>j.u", "2sX<Esc>j.u")
    add("input-session", words, "i.d<BS>s<Esc>j.u", "ay<Enter>x<Esc>j.u", "i<BS><Esc>j.", "xji<Esc>j.")
    add("further", words, "2xj3.j.uu", "2dwj.j2.u", "xjyu.", "xjyyj.", "xjuj.", "xji<Esc>j.", "xj<C-r>j.")
    add("unicode", "α🌊π éë\n水波β 🏔x\n🍋a🍓\n", "lrλj.u", "lxj.uu", "a!<Esc>j.u", "vl~j0.u")
    add("at-start", "a\n  b\n  c\n", "i<BS><Esc>j.u", "i<BS>x<Esc>j.u", "Ai<Delete><Esc>j.u")
    add("newline", "a\n  b\n    c\n", "oX<Esc>j2.u", "2oX<Esc>j.u", "2OX<Esc>j.u",
        "j2oX<Esc>j.u", "j2OX<Esc>j.u", "o1<Enter>2<Esc>j.u", "Oab<BS><Esc>j.u",
        "A<Enter>x<Esc>j.u", "jA<Enter>x<Esc>j.u", "A<Enter>x<Esc>2j.u",
        "jI<Enter>a<Esc>2j.u", "ja<Enter>z<Esc>j.u")
    add("tab", "word\n  abc\n   def\n", "i<Tab><Esc>j.u", "A<Tab><Esc>j.u", "li<Tab><Esc>j.u",
        "i<Tab><BS><Esc>j.u", "jI<BS><Esc>j.u", "jI<Tab>x<Esc>j.u", "A<Tab>x<BS><Esc>j.u")
    add("last-line", "one\ntwo\nthree", "G2oZ<Esc>gg.u", "GA<Enter>tail<Esc>gg.u", "G2O雪<Esc>gg.u")
    add("empty", "abc\n\ndef\n", "j2oX<Esc>j.u", "j3iX<Esc>j.u", "jA<Delete><Esc>k.u", "3o<Esc>j.u")
    add("count-input", words, "2iabc<BS>d<Esc>j.u", "2a<BS>hi<Esc>j.u", "3i<BS>z<Esc>j.u")
    add("erase", "abc def\nλ👋🪴z\nalpha\n", "li<BS><Esc>j.u", "2li<BS><BS><Esc>j.u",
        "li<Delete><Esc>j.u", "i<Delete><Esc>j.u", "a<BS>X<Esc>j.uu<C-r><C-r>",
        "2li<BS>X<Esc>j.u", "A<BS><Esc>j.u", "A<Delete><Esc>u")
    add("shift-entry", "abc def\naβγδε\n", "ia<Right>z<Esc>j.uu", "Aa<Left>!<Esc>j.u",
        "a<Left>b<Right>d<Esc>j.uu", "iX<Down>Y<Esc>k.u", "li<Right><Esc>j.u", "iX<Right><Esc>j.u",
        "A!<Left><Left><Esc>j.u", "a:abc<Left><BS><Esc>j.u")
    add("column", "  abcd\n   efghij\n0123456789\nmore text\n",
        "2l>>jrxu", "3l<<jrxu", "3lVj>jrxu", "3ljVk>jrxu", "2l<C-v>jl>jrxu",
        "$>>jrxu", "2l>>j.2jrxu", "ll>>jrXuu", "3lv>jrxu", "l>>j2.jrxu",
        "2l>>j3.jrxu", "2lvj>j.2jrxu", "2lvj>j2.2jrxu", "j3lV>j.ku", "lVj>j.jrxu")
    return rows


# These shifts move the edit point to column zero, after the four-cell
# gutter. The earlier Red build sometimes still paints the old goal (#535).
# The editor cursor, session, registers and every other field must agree.
SHIFT_GOALS = {
    "dot-normal-l>>j.uu<C-r><C-r>": {3: 5},
    "dot-normal-l>>j2.u": {3: 5, 6: 5},
    "dot-chars-vl>3G0.uu<C-r><C-r>": {3: 5, 4: 5},
    "dot-rect-<C-v>jl>3G0.uu<C-r><C-r>": {4: 5, 5: 5},
    "dot-column-2l>>jrxu": {4: 6},
    "dot-column-3l<<jrxu": {4: 7},
    "dot-column-3lVj>jrxu": {5: 7},
    "dot-column-3ljVk>jrxu": {6: 7},
    "dot-column-2l<C-v>jl>jrxu": {6: 7},
    "dot-column-$>>jrxu": {3: 13},
    "dot-column-2l>>j.2jrxu": {4: 6},
    "dot-column-ll>>jrXuu": {4: 6},
    "dot-column-3lv>jrxu": {4: 7},
    "dot-column-l>>j2.jrxu": {3: 5, 6: 5},
    "dot-column-2l>>j3.jrxu": {4: 6, 7: 6},
    "dot-column-2lvj>j.2jrxu": {5: 6},
    "dot-column-2lvj>j2.2jrxu": {5: 6, 8: 6, 9: 6},
    "dot-column-j3lV>j.ku": {5: 7},
    "dot-column-lVj>j.jrxu": {4: 5},
}


def check_shift(name, step, key, gaps):
    old = SHIFT_GOALS.get(name, {}).get(step)
    return old is not None and gaps == [{"path": ("caret", 0), "red": old, "k1": 4}]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("oracle", type=Path)
    parser.add_argument("--report", type=Path)
    parser.add_argument("--strict", action="store_true", help="Report all raw differences including #535")
    args = parser.parse_args()
    compare_cases(args.oracle.resolve(), args.report, cases(), correction=None if args.strict else check_shift)
