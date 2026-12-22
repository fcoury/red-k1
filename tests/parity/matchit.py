"""Check Vim structural matching, including edits across multi-byte delimiters."""

import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from vim_objects import ESC, compare

F6, F7, F8 = "\x1b[17~", "\x1b[18~", "\x1b[19~"
NESTED = "if (a == (b * c) / d)\nnext\n"
BLOCKS = "top {\n  if (x) {\n    value[2]\n  }\n}\n"
TAGS = '<section><div id="a"><div>hello</div></div></section>\n'
COMMENTS = "alpha /* beta */ gamma\n"
DIRECTIVES = "#if FOO\nbody\n#elif BAR\nother\n#else\nextra\n#endif\nfinal\n"
SHELL = "if foo\nthen\n  if bar\n  then echo yes\n  fi\nelif test\nelse\n  echo no\nfi\n"
RUST = "impl Game {\n    fn update(&mut self, d: &mut DrawHandle<'_>) {\n        let values = [1, 2];\n    }\n}\n"
LINES = "".join(f"   line {i:03d}\n" for i in range(1, 101))
CUSTOM = "begin one\nbegin inner\nend\notherwise\nend\nlast\n"
CASES = {
    "next": (NESTED, ["%", "%", "g%", "x"]),
    "nested": (NESTED, ["9l", "%", "g%", "rZ"]),
    "bracket-first": ("start (thing) [abc] end\n", ["%", "x"]),
    "nested-multiline": (BLOCKS, ["%", "%", "x"]),
    "jump": (BLOCKS, ["%", "\x0f", "\t", "x"]),
    "back-jump": (BLOCKS, ["g%", "\x0f", "\t", "x"]),
    "previous": (BLOCKS, ["2j", "[%", "[%", "x"]),
    "next-unmatched": (BLOCKS, ["2j", "]%", "]%", "x"]),
    "unmatched-history": (BLOCKS, ["2j", "[%", "\x0f", "]%", "x"]),
    "unmatched-mixed": ("{ ( [ ] } x )\n", ["fx", "[%", "]%", "x"]),
    "unmatched-boundary": (NESTED, ["[%", "]%", "x"]),
    "no-match": ("alpha beta\n(abc)\n", ["%", "g%", "d%", "x"]),
    "unclosed": ("alpha ( beta [foo]\n", ["%", "d%", "x"]),
    "comment": (COMMENTS, ["6l", "%", "g%", "x"]),
    "comment-second": (COMMENTS, ["7l", "%", "l", "%", "x"]),
    "comment-delete": (COMMENTS, ["6l", "d%"], "alpha  gamma\n"),
    "comment-reverse": (COMMENTS, ["14l", "d%"], "alpha / gamma\n"),
    "comment-change": (COMMENTS, ["c%", "new", ESC], "new gamma\n"),
    "comment-yank": (COMMENTS, ["6l", "y%", "$", "p"]),
    "comment-visual": (COMMENTS, ["6l", "v", "%", "d"]),
    "comment-inside": ("/* (x) */ more\n", ["2l", "%", "x"]),
    "escaped": (r'"a \" (x)" [here]' + "\n", ["%", "x"]),
    "quote-lines": ("'abc\n(x) def' {xyz}\n", ["j", "%", "x"]),
    "line-comment": ("(abc // )\n) end\n", ["%", "x"]),
    "comment-in-string": ('"/* x */" (y)\n', ["%", "x"]),
    "rust-life": (RUST, ["j", "$", "%", "%", "g%", "x"]),
    "rust-override": (RUST, [":syntax rust\r", "j", "$", "%", "%", "x"]),
    "rust-label": ("'outer: loop {\n    let x = '}';\n    break 'outer;\n}\n", ["%", "%", "x"]),
    "directive": (DIRECTIVES, ["%", "%", "g%", "g%", "x"]),
    "directive-end": (DIRECTIVES, ["7G", "%", "%", "x"]),
    "directive-nested": ("#ifdef ROOT\n#if A\n#else\n#endif\n  #else\n#endif\n", ["%", "g%", "x"]),
    "directive-delete": (DIRECTIVES, ["2l", "d%"], "other\n#else\nextra\n#endif\nfinal\n"),
    "directive-reverse": (DIRECTIVES, ["7G", "d%"], "#if FOO\nbody\n#elif BAR\nother\nfinal\n"),
    "directive-change": (DIRECTIVES, ["c%", "new", ESC]),
    "directive-yank": (DIRECTIVES, ["y%", "G", "p"]),
    "directive-visual": (DIRECTIVES, ["v", "%", "d"]),
    "tag-nested": (TAGS, ["9l", "%", "%", "x"]),
    "tag-attribute": (TAGS, ["16l", "g%", "x"]),
    "tag-delete": (TAGS, ["9l", "d%"], "<section></section>\n"),
    "tag-visual": (TAGS, ["v", "%", "x"]),
    "tag-skip": ("<img src='pic' /> <a-b:c_1>ok</a-b:c_1>\n", ["%", "x"]),
    "tag-case": ("<Foo> test </foo>\n", ["%", "x"]),
    "tag-quoted": ('"<box>🌊</box>"\n', ["%", "x"]),
    "tag-inner": ("<x>🌊界 <y>body</y> </x>\n", ["9l", "[%", "]%", "x"]),
    "tag-disabled": (TAGS, ["%", "x"]),
    "shell-if": (SHELL, ["%", "%", "%", "%", "g%", "x"]),
    "shell-disabled": (SHELL, ["%", "x"]),
    "shell-group": (SHELL, ["3j", "[%", "]%", "x"]),
    "shell-quoted": ('if test\necho "else"\nelse\nfi\n', ["%", "x"]),
    "shell-delete": (SHELL, ["d%"], " test\nelse\n  echo no\nfi\n"),
    "custom-pairs": ("hi «abc «ok»» more\n", ["%", "g%", "x"]),
    "custom-multiple": ("hi <<α <<β>> ok>> end\n", ["3l", "d%"], "hi  end\n"),
    "custom-group": (CUSTOM, ["%", "%", "g%", "x"]),
    "custom-invalid": (CUSTOM, ["%", "x"]),
    "around-inner": (BLOCKS, ["2j", "6l", F6, "x"]),
    "around-tags": (TAGS, ["26l", F6, "x"], TAGS.replace("hello</div>", "hello</div")),
    "around-visual": (TAGS, ["26l", "v", F6, "d"], TAGS.replace("<div>hello</div>", "")),
    "around-visual-nested": (BLOCKS, ["2j", "6l", "v", F6, "x"]),
    "around-crossing": ("(🌊🌊[x)abc]", ["fx", "v", F6, "x"], "abc]"),
    "around-empty": ("something else\n", [F6, "x"]),
    "around-directive": (DIRECTIVES, ["j", F6, "x"], DIRECTIVES.replace("#elif", "#eli")),
    "mapped": (DIRECTIVES, [F7, F7, F8, "x"]),
    "operator-count": (BLOCKS, ["2d%"], BLOCKS.split("\n", 1)[1]),
    "operator-after-count": (BLOCKS, ["d2%"], BLOCKS.split("\n", 1)[1]),
    "operator-combined": (LINES, ["2d25%"], LINES[len(LINES) // 2:]),
    "operator-end": (LINES, ["G", "d80%"]),
    "operator-upper": (DIRECTIVES, ["gU%"]),
    "operator-yank-count": (LINES, ["75y%", "G", "p"]),
    "operator-prefixed": (COMMENTS, ["1d%"]),
    "operator-change": (LINES, ["12j", "c25%", "new", ESC]),
    "counted-multiline": (LINES, ["50%", "2g%", "101%", "1%", "x"]),
    "counted-visual": (LINES, ["v", "25%", "d"]),
    "nested-visual": (BLOCKS, ["2j", "v", "[%", "d"]),
    "nested-visual-back": (BLOCKS, ["v", "g%", "d"]),
    "line-visual": (BLOCKS, ["2j", "V", "]%", "x"]),
    "unmatched-multibyte": ("α(界)\n{[(🌊)]}\n", ["j", "3l", "]%", "]%", "[%", "x"]),
    "tags-cross": ("<p><q>éλ</p></q>\n", ["%", "%", "3l", "%", "x"]),
    "custom-repeat": ("hi <<α>> <<β>> end\n", ["3l", "y%", "w", "p"]),
    "custom-skip": ('"«quoted»" // «ignore»\n«here»\n', ["%", "j", "%", "x"]),
    "custom-configured": ("no (pair) «match» end\n", ["%", "x"]),
    "custom-match-start": ("first\nbegin one\nend\n", ["j", "%", "x"]),
    "custom-multiline": ("first\nbegin one\nend\n", ["j", "%", "x"]),
    "custom-hash": ("begin abc\n#end\nend\n", ["%", "x"]),
    "custom-unicode": ("甲α🌊β乙\n", ["%", "x"]),
    "custom-quoted": ('"begin"  begin real end\n', ["%", "x"]),
    "custom-compete": ("begin {fake} end\n", ["%", "x"]),
    "custom-overlap": ("x <<<ok>>> end\n", ["l", "%", "x"]),
    "custom-same-open": ("xx <<ok>> z\n", ["3l", "%", "x"]),
    "comment-replace": (COMMENTS, ["6l", "g%", "r!"]),
    "comment-reverse-visual": (COMMENTS, ["15l", "v", "g%", "d"]),
    "comment-nested": ("/* outer /* inner */ tail */ done\n", ["%", "%", "x"]),
    "counted": ("a\n  b\n  c\n  d\n  e\n  f\n", ["50%", "100%", "1%", "x"]),
}


def launch(name):
    filename = "file.txt"
    options = []
    if name.startswith("shell-"):
        filename = "file.sh"
    if name in (
        "rust-life", "rust-label", "custom-group", "custom-invalid", "custom-match-start", "custom-multiline",
        "custom-hash", "custom-quoted", "custom-compete",
    ):
        filename = "file.rs"
    if name.endswith("-disabled"):
        options.append("matchit.enabled=false")
    if name.startswith("around-") or name == "mapped":
        options.extend([
            'keys.normal.F6="MatchitSelectAround"', 'keys.visual.F6="MatchitSelectAround"',
            'keys.normal.F7="MatchitForward"', 'keys.normal.F8="MatchitBackward"',
        ])
    if name == "custom-unicode":
        options.append('matchit.pairs=[["甲","乙"],["α","β"]]')
    elif name.startswith("custom-"):
        options.append('matchit.pairs=[["«","»"],["<<",">>"]]')
    if name == "custom-match-start":
        options.append('matchit.languages.rust.groups=[["^begin", "end"]]')
    elif name == "custom-multiline":
        options.append('matchit.languages.rust.groups=[["(?m)^begin", "end"]]')
    elif name in ("custom-group", "custom-invalid", "custom-hash", "custom-quoted", "custom-compete"):
        skip = '["(", "x"],' if name == "custom-invalid" else ""
        options.append(f'matchit.languages.rust.groups=[{skip}["begin", "otherwise", "end"]]')
    return dict(filename=filename, overrides=options)


def check_cursor(name, step, rust, k1):
    # Same stale Vim goal as codersauce/red#535. The status, following
    # edit and undo agree. Check both cells instead of masking the caret.
    cases = {
        ("around-tags", 1): (1, 30, 40, "h", ">"),
        ("around-directive", 1): (3, 4, 8, "#", "f"),
        ("around-visual", 2): (1, 30, 40, "h", ">"),
        ("around-crossing", 2): (1, 8, 9, "x", ")"),
    }
    if (name, step) not in cases:
        return False
    row, old, target, before, after = cases[name, step]
    assert rust[0] == k1[0] and rust[2] == k1[2] is None
    assert rust[0][row - 1][old] == before and k1[0][row - 1][target] == after
    assert k1[0][-2].endswith(f"{row}:{target-3}")
    if name in ("around-visual", "around-crossing"):
        assert rust[1] == k1[1] is None
        cursor = b"", b"16;16;20", b"241;156;158"
    else:
        assert rust[1] == (old + 1, row) and k1[1] == (target + 1, row)
        cursor = b"", b"16;16;20", b"229;72;77"
    changes = {}
    for a, b in zip(rust[3], k1[3], strict=True):
        assert a[:3] == b[:3]
        if a != b:
            changes[a[:2]] = a[3:], b[3:]
    assert set(changes) == {(row, old), (row, target)}
    assert changes[row, old][0] == changes[row, target][1] == cursor
    if name == "around-crossing":
        # The matching parenthesis carries an underline under the stale caret.
        assert changes[row, old][1] == (b"", b"217;217;223", b"95;95;103")
        assert changes[row, target][0] == (b"4;", b"16;16;18", b"123;123;129")
    else:
        assert changes[row, old][1] == changes[row, target][0]
    return True


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    args = parser.parse_args()
    compare(args.red.resolve(), args.cases or CASES, CASES, launch=launch, correction=check_cursor)
