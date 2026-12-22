"""Check cursor motions, selections, undo and saved editor state after each key."""

import argparse
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from editor import compare_cases

PARAGRAPHS = "alpha\n\nbeta\n\n\ngamma"
SENTENCES = "One.  Two! Three? End"
CLOSERS = 'One.)"  Two! [Next]? End'
WRAPPED = "One.\nTwo\ncontinued!\n\nNext?\nFinal"
UNICODE = "Olá! 👨‍👩‍👧 e\u0301lan. Fim"
WORDS = "fn(i: usize) -> &Config { foo.bar(baz_1); }\n\nNext: value!  two"
CHARACTERS = "abcxa xx  bxbx cxb\nxend"
SYMBOLS = "α👋β界👋 👋e\u0301dxé界"
MARKS = "one two\n    three four\nfive six\n  seven eight\n"
BRACKETS = "foo(bar[baz]) + (value)\n{\n  if (a) { b } \n}\n"
LINES = "\n".join(f"row {n:02d} example" for n in range(1, 61))


def cases():
    rows = []

    def add(group, text, *keys):
        for sequence in keys:
            events = re.findall(r"<(?:C-.|Esc|Enter|Tab|BS|Left|Right|Down|Up|Delete)>|.", sequence)
            assert "".join(events) == sequence
            rows.append(dict(id=f"motion-{group}-{sequence}", initial=text, keys=events))

    add("big", "foo.bar baz qux", "W", "2W", "WBE", "2W2B", "$gE", "2E", "$2gE")
    add(
        "paragraph",
        PARAGRAPHS,
        "}",
        "2}",
        "3}",
        "j}",
        "G{",
        "G2{",
        "}j{",
        "}}{",
        "3}2{",
        "v}",
        "v2}",
        "V}",
        "v}d",
        "d}",
        "2d}",
        "y}p",
        "Gd{",
        "}v{",
        "}<C-o><C-i>",
    )
    add("spaces", "alpha\n   \nbeta\n\ngamma", "}", "2}", "G{", "2j{", "v}", "d}", "}yv{")
    add("end", "alpha\nbeta", "}", "{", "G{", "G}", "G2{", "d}", "v}")
    for name, text in (
        ("sentence", SENTENCES),
        ("closers", CLOSERS),
        ("multiline", WRAPPED),
        ("unicode", UNICODE),
    ):
        add(name, text, ")", "2)", "3)", "4)", "2)(", "G$(", "v)", "v2)", "v2)(d", "d)u", ")<C-o><C-i>")
    for name, text in (("word", WORDS), ("text", "words\t  \n\nnext foo.bar\n\n"), ("glyph", SYMBOLS)):
        add(
            name,
            text,
            "wwe",
            "3w2b",
            "2W2B",
            "$2ge",
            "$2gE",
            "2e3b",
            "4E",
            "w$B",
            "v2w",
            "v2e",
            "V2b",
            "$ge",
            "weeb",
            "8w8b",
            "GG",
            "g_",
        )
    for name, text in (("find", CHARACTERS), ("wide-find", SYMBOLS)):
        match = "x" if name == "find" else "👋"
        for move in "ftFT":
            start = "" if move.islower() else "$"
            add(
                name,
                text,
                *(
                    start + op + move + match + tail
                    for op, tail in (
                        ("", ""),
                        ("", ";;"),
                        ("2", ";,"),
                        ("", "2;,,"),
                        ("v", ";"),
                        ("v2", "d"),
                        ("d", "u"),
                        ("d2", "u"),
                        ("y", "p"),
                        ("c", "Q<Esc>u"),
                    )
                ),
            )
        add(name, text, "fz;", "lz", "2f<Esc>", "tf;", "F<Enter>", "f<Left>", "T<Esc>", "2t<Right>", "f ", "2f ")
    add(
        "marks",
        MARKS,
        "maG'a",
        "wmaG`a",
        "ma2jmb'a'b",
        "Gmagg'a",
        "maGdd'a",
        "jmaOtitle<Esc>'a",
        "ma2jdd'a",
        "maggdd'a",
        "maG'a<C-o>",
        "Ggg''",
        "Ggg``",
        "maGd'a",
        "mavG'a",
        "Gmaggv'a",
        "'z",
        "2'z",
    )
    add(
        "pairs",
        BRACKETS,
        "%",
        "l%",
        "w%",
        "2w%",
        "%h%",
        "v%",
        "d%u",
        "y%p",
        "j%",
        "G%",
        "%<C-o>",
        "3%",
        "50%",
        "100%",
    )
    for name, text in (
        ("brace", "top {\n  if (x) {\n    value[2]\n  }\n}\n"),
        ("directives", "#if FOO\nbody\n#elif BAR\nother\n#else\nextra\n#endif\nfinal\n"),
        ("comments", "alpha /* beta */ gamma\nmore /* test */ hi"),
        ("markup", "<section><div id=\"hi\">🌊</div></section>\n"),
        ("missing", "abc (only\nfoo()\nno match"),
    ):
        add(
            f"match-{name}", text,
            "%", "g%", "%%g%", "$g%", "2%", "v%x", "vg%d", "v]%d", "V%x",
            "2j[%", "2j]%", "G[%", "g%<C-o>", "%<C-o><C-i>", "2j[%<C-o>",
            "d%u", "c%hi<Esc>u", "y%p", "gU%u", "l%d%u", "d2%", "2d%", "2g%",
        )
    pages = "".join(f"   line {i:03d}\n" for i in range(1, 101))
    add(
        "percentage", pages,
        "1%", "99%", "25%", "50%u", "75%5j", "G80%", "G2g%", "G101%", "gU%u", "2d25%u",
        "2d25%u<C-r>", "25d2%u", "50%ddGu", "50%ddggu", "d80%u", "Gd80%u",
        "Gd20%u", "Gd95%u", "Gd98%u", "Gd99%u", "Gy80%p", "75y%Gpu",
        "v25%du", "v50%du", "V75%du", "V90%du", "25%v75%du", "90%V40%du",
    )
    add(
        "line-put", "  indented\n\tone\nβ two\nlast\n",
        "yyp", "yyP", "yypu", "2yyp", "yyjp", "yy2p", "yyGPu", "jyyGp", "jyyP",
        "ddp", "ddP", "jddp", "yyp.", "yypu<C-r>", "yyGpk", "Yp", "yypx", "yyPp",
    )
    add(
        "tail-put", "  indented\n\ttab\nlast",
        "yyGp", "yyG2p", "jyyGp", "GyyP", "Gddp", "GddP", "Gyygp",
    )
    add(
        "home",
        MARKS,
        "w$",
        "j^",
        "j0",
        "j$",
        "2$",
        "G0",
        "G^",
        "G$",
        "g0",
        "g^",
        "g$",
        "2gg",
        "3G",
        "3Ggg",
        "ggGgg",
        "3j2k",
        "2j2h",
        "j4lkk",
        "jvlk",
        "jv2k",
        "jV2k",
        "Gvgg",
        "Gv2gg",
        "vG",
        "v2G",
        "V2G",
        "3G<C-o>",
        "<Down><Right><Up>",
    )
    add(
        "after-page", LINES, "3<C-d>:<Esc>", "3<C-d>j", "3<C-d>k", "3<C-d>l", "3<C-d>v",
        "3<C-d>i<Esc>", "3<C-d><Esc>", "2<C-d>:<Esc>", "4<C-d>:<Esc>", "3<C-d>2j",
        "3<C-d>3<C-d>l", "G2<C-u>:<Esc>", "G3<C-u>h", "3<C-d>yyp",
        "3<C-d>dd", "3<C-d>yw", "3<C-d>dw", "3<C-d>x", "3<C-d>s", "3<C-d>y<Esc>",
        "3<C-d>gg", "3<C-d>yy", "3<C-d>rZ", "3<C-d>d2j", "3<C-d>J", "3<C-d>o<Esc>",
        "3<C-d>H", "3<C-d>L", "3<C-d>M", "3<C-d>zt", "3<C-d>zz", "3<C-d>zb",
    )
    add(
        "viewport",
        LINES,
        "jjH",
        "M",
        "L",
        "20jM",
        "20j2H",
        "20j2L",
        "G2H",
        "G3L",
        "45Gzz",
        "35Gzt",
        "35Gzb",
        "<C-f><C-b>",
        "<C-d><C-u>",
        "3<C-d>",
        "v<C-f>",
        "v<C-d>",
        "V<C-b>",
        "4jgjgk",
        "55G10j",
        "55Ggg",
    )
    add("jumps", PARAGRAPHS, "2}<C-o><C-o><C-i><C-i>", "G2{<C-o><C-o><C-i>", "3}<C-o><C-o>", "2}''")
    add("sent-jumps", WRAPPED, "2)<C-o><C-o><C-i><C-i>", "G2(<C-o><C-i>", "3)<C-o>", "3)''")
    for name, text in (
        ("gaps", "First\n\n\n  second?\nTail!  "),
        ("spacing", "First. Second.\n  Third?"),
        ("crlf", "One. \r\nTwo\r\n\r\nThird.\r\n"),
        ("edge", "A.\n\n"),
        ("start", "\n\nOne.\n\nTwo"),
    ):
        add(name, text, ")", "3)", "G(", "G3(", "))((", "}<C-o>", "2}", "G{", "G2{", "2}v(")
    for name, text in (("ops", PARAGRAPHS), ("end-ops", "alpha\nbeta"), ("phrase", WRAPPED)):
        add(name, text, "d)u", "d2)u", "2d}u", "d3}u", "Gd{u", "d}u", "d(u", "c)X<Esc>u", "y)p", "Gd(u")
    for name, text in (
        ("empty", "abc\n\ndef\n"),
        ("many", "a\n\n\nb c\n\n\nd\n"),
        ("blanks", "   \n\n   b\n\n \t\n\nend"),
        ("crlf-word", "a\r\n\r\n  b c\r\n"),
        ("longword", "a   \n\n"),
        ("spaces-only", "a \n \n   \nfoo\n"),
    ):
        add(
            name,
            text,
            "w",
            "2w",
            "wwe",
            "www",
            "2W",
            "3W",
            "Gbb",
            "G2B",
            "$w",
            "$3w",
            "wbe",
            "wew",
            "vw",
            "v2w",
            "yw",
            "dw",
            "2dw",
            "d2w",
            "cwX<Esc>u",
            "wdw",
            "wcwX<Esc>",
            "w2dwu",
            "wvey",
        )
    add(
        "mark-input",
        MARKS,
        "G''",
        "Ggg''",
        "Ggg''w''",
        "wG`'",
        "Gma2'a",
        "2'za",
        "2'zw",
        "2maw",
        "vma",
        "v'a",
        "v`a",
        "Vma",
        "V'a",
        "mawG'a",
        "maG`a",
        "Gmmgg'm",
        "Gmagg'a",
        "Gmagg2'a",
        "jmad'a",
        "ma2jd'a",
        "maggd`a",
        "wmaG`a",
        "G'1",
        "G'[",
        "G']",
        "G'^",
        "G'.",
    )
    for offset in (5, 16, 19, 20, 21, 24, 37, 55):
        add("relative", LINES, *(f"{offset}j" + key for key in ("H", "2H", "M", "L", "2L", "3L", "4H")))
    for offset in range(50, 60):
        add("last-page", LINES, f"{offset}j", f"{offset}jkj", f"{offset}j5kj", f"{offset}j2k2j", f"{offset}jL")
    for offset in range(12, 22):
        add("first-page", LINES, f"22j{offset}k", f"25j{offset}k", f"22j{offset}kjk")
    add(
        "combined-find",
        "Z e\u0301 a e\u0301 end 👨‍👩‍👧!",
        "fe",
        "fe;",
        "2fe",
        "fe,",
        "te",
        "fe;2;",
        "f👨",
        "f👩",
        "f\u0301",
        "$Fe",
        "$2Fe",
        "$Te",
        "$F👧",
        "dfeu",
        "dteu",
        "vfed",
    )
    add("miss", "o o o", "fofz;", "fofz,", "tx;", "Fo;", "f<Enter>", "t<Left>", "f<Esc>", "foFz;")
    add(
        "repeat-find",
        "za b c ax a d ax a.",
        "fa;,;",
        "ta;,;",
        "ta;,,",
        "$Ta;,,",
        "fta;",
        "fxtx;",
        "fa2;,,",
        "dta.",
        "dfa.",
        "yfa;p",
        "vfad",
        "dfau;",
        "tac;Q<Esc>u",
    )
    return rows


def crlf_target(name, step, key, gaps):
    # #549. On the one-letter line Red reports column 1 (the CR)
    # until w runs. K1 must stay on column 0 even through the count.
    keys = {"motion-crlf-word-$w": "$", "motion-crlf-word-$3w": "$3"}.get(name, "")
    if step > len(keys):
        return False
    assert key == keys[step - 1]
    assert {d["path"]: (d["red"], d["k1"]) for d in gaps} == {
        ("state", "x"): (1, 0),
        ("session", "buffers", 0, "cursor_x"): (1, 0),
        ("session", "window_layout", "root", "cx"): (1, 0),
    }, (name, step, gaps)
    return True


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("oracle", type=Path)
    parser.add_argument("groups", nargs="*")
    parser.add_argument("--report", type=Path)
    parser.add_argument("--strict", action="store_true", help="Also require the raw CRLF positions from Red #549.")
    args = parser.parse_args()
    selected = [
        row
        for row in cases()
        if not args.groups or any(row["id"].startswith(f"motion-{g}-") for g in args.groups)
    ]
    if not selected:
        parser.error("no matching groups")
    compare_cases(args.oracle.resolve(), args.report, selected, correction=None if args.strict else crlf_target)
