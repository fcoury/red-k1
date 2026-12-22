"""Compare syntax-directed Vim movements, objects and swaps with live edits."""

import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from vim_objects import ESC, compare

BACK = "\x0f"
FORWARD = "\t"
HEADER = "// header\nfn first() {}\nfn second() {}\nfn third() {}\n"
BODY = "fn first() {\n    alpha();\n    beta();\n}\nfn second() {}\n"
CLASSES = "struct First {}\nfn ready() { alpha(); beta(); }\nstruct Second {}\n"
NESTED = "// before\nfn outer() {\n    fn inner() { target(); }\n    finish();\n}\nfn last() {}\n"
CALLS = "fn main() {\n    list(one, sub(a, b), another(z));\n    tick();\n}\n"
FIELDS = "struct First {\n    x: i32,\n    y: String,\n}\nstruct Second {}\n"
PARAMS = "fn call(alpha: i32, beta: i32, gamma: i32) {}\n"
SWAP = "fn first() {\n    one();\n}\nfn second() { two(); }\nfn third() {}\n"
IMPL = "impl Box {\n    fn one() { inner(); }\n    fn two() {}\n}\nfn outside() {}\n"
COM = "fn f() { // comentário 🌊\n    /* second */ let x = 2;\n}\n"
CASES = {
    "jump-forward": (HEADER, ["]f", "]f", "[f", "x"]),
    "jump-count": (HEADER, ["2]f", BACK, BACK, FORWARD, "x"]),
    "jump-count-back": (HEADER, ["G", "2[f", BACK, "x"]),
    "jump-end": (HEADER, ["G", "]f", "x"]),
    "jump-start": (HEADER, ["[f", "x"]),
    "jump-middle": (HEADER, ["j", "5l", "[f", "x"]),
    "jump-call": (CLASSES, ["]m", "]m", "[m", "x"]),
    "jump-nested": (CALLS, ["]m", "]m", "]m", "[m", "x"]),
    "jump-second": (NESTED, ["]f", "]f", "]f", "[f", "x"]),
    "jump-class": (CLASSES, ["]c", "[c", "x"]),
    "jump-missing-call": ("fn only() {}\n", ["]m", "x"]),
    "jump-missing-class": ("fn only() {}\n", ["[c", "x"]),
    "jump-empty": ("fn only() {}\n", ["[f", "]f", "x"]),
    "jump-disabled": (HEADER, [":syntax off\r", "]f", "x"]),
    "jump-forced": (HEADER, [":syntax rust\r", "]f", "x"]),
    "jump-untyped": (HEADER, ["]f", "]m", "[c", "x"]),
    "jump-mapped": (HEADER, ["\x1b[17~", "x"]),
    "jump-after-edit": (HEADER, ["j", "dd", "]f", "x", "u", "u", "]f", "x"]),
    "jump-after-undo": (HEADER, ["]f", "dd", "u", "]f", "x"]),
    "jump-visual": (HEADER, ["v", "]f", "d"]),
    "jump-visual-lines": (HEADER, ["V", "2]f", "d"]),
    "jump-visual-back": (HEADER, ["G", "v", "[f", "x"]),
    "jump-visual-calls": (CALLS, ["v", "2]m", "d"]),
    "jump-visual-class": (CLASSES, ["v", "]c", "d"]),
    "operator-prefix": (HEADER, ["2d]f"], "fn second() {}\nfn third() {}\n"),
    "operator-count": (HEADER, ["d2]f"], "fn second() {}\nfn third() {}\n"),
    "operator-back": (HEADER, ["G", "d[f"]),
    "operator-call": (CALLS, ["j", "d2]m"]),
    "operator-class": (CLASSES, ["d]c"]),
    "operator-case": (HEADER, ["gU]f"]),
    "operator-change": (HEADER, ["c]f", "body", ESC]),
    "operator-yank": (HEADER, ["y]f", "G", "p"]),
    "operator-boundary": (HEADER, ["G", "d]f", "x"]),
    "function-inner": (BODY, ["dif"], "fn first() {\n    \n}\nfn second() {}\n"),
    "function-around": (BODY, ["daf"], "fn second() {}\n"),
    "function-change": (BODY, ["cif", "return", ESC]),
    "function-upper": (BODY, ["gUif"]),
    "function-yank": (BODY, ["yaf", "]f", "P"]),
    "function-visual": (BODY, ["v", "a", "f", "d"]),
    "function-visual-inner": (BODY, ["v", "if", "x"]),
    "function-visual-yank": (BODY, ["vaf", "y", "]f", "P"]),
    "function-header": (NESTED, ["daf"]),
    "function-nested": (NESTED, ["2j", "14l", "dif"]),
    "function-lookahead": (NESTED, ["dif"]),
    "function-last": (BODY, ["G", "daf"]),
    "function-empty": (HEADER, ["j", "dif", "x"]),
    "function-leading": (NESTED, ["2j", "daf"]),
    "call-inner": (CALLS, ["dim"]),
    "call-around": (CALLS, ["dam"]),
    "call-visual": (CALLS, ["v", "am", "x"]),
    "call-nested": (CALLS, ["j", "15l", "dim"]),
    "call-close": (CALLS, ["j", "$", "dam"]),
    "class-inner": (FIELDS, ["dic"]),
    "class-around": (FIELDS, ["dac"]),
    "class-visual": (FIELDS, ["v", "ac", "d"]),
    "class-nested": (IMPL, ["j", "12l", "dic"]),
    "comment-inner": (COM, ["dik"]),
    "comment-block": (COM, ["j", "dik"]),
    "comment-around": (COM, ["dak"]),
    "comment-change": (COM, ["cik", "changed", ESC]),
    "comment-visual": (COM, ["j", "vik", "d"]),
    "comment-no-space": ("//no gap\nfn one() {}\n", ["dik"]),
    "comment-missing": (BODY, ["dik", "x"]),
    "swap-param": (PARAMS, ["8l", " ]a"], "fn call(beta: i32, alpha: i32, gamma: i32) {}\n"),
    "swap-param-back": (PARAMS, ["20l", " [a"]),
    "swap-param-repeat": (PARAMS, ["8l", " ]a", ".", "u", "u", " ]a"]),
    "swap-param-macro": (PARAMS, ["8l", "qa", " ]a", "q", "@a", "u", "u", "@a"]),
    "swap-param-unicode": ("fn x(é: i32, longer: i32) {}\n", ["5l", " ]a"]),
    "swap-param-nested": (CALLS, ["j", "18l", " ]a"]),
    "swap-param-limit": ("fn one(x: u8) {}\nfn two(y: u8) {}\n", ["7l", " ]a", "x"]),
    "swap-fn": (SWAP, [" ]m"]),
    "swap-fn-back": (SWAP, ["G", " [m"]),
    "swap-fn-jump": (SWAP, [" ]m", BACK]),
    "swap-fn-inner": (IMPL, ["j", "5l", " ]m"]),
    "swap-fn-limit": (IMPL, ["2j", "5l", " ]m", "x"]),
    "forced-reset": (HEADER, [":syntax off\r", "]f", ":syntax rust\r", "]f", "x"]),
    "function-repeat": (SWAP, ["daf", ".", "u", "u", "daf"]),
    "jump-split": (HEADER, ["j", "\x17v", "2]f", "\x17w", "[f", "x"]),
    "jump-more-than-available": (HEADER, ["5]f", BACK, "x"]),
    "jump-first-on-line": (CALLS, ["j", "4l", "]m", "[m", "x"]),
    "class-change": (FIELDS, ["cac", "other", ESC]),
    "call-change": (CALLS, ["j", "5l", "cim", "name", ESC]),
    "empty-guard": ("fn empty() {}\nfn full() { one(); }\n", ["dif", "x"]),
    "untyped": ("plain text\n", ["daf", "dim", "dic", "dik", "x"]),
    "end-file-call": ("fn main() {\n    foo(left, right);\n}", ["j", "dim"]),
    "custom-group": (CLASSES, ["]f", "x"]),
    "custom-inner": (CLASSES, ["dif"], "struct  {}\nfn ready() { alpha(); beta(); }\nstruct Second {}\n"),
    "custom-around": (CLASSES, ["daf"]),
    "custom-no-builtins": (CLASSES, ["]m", "x"]),
    "language-json": ('{"f": ["one", "two", "three"]}\n', ["8l", " ]a"]),
    "language-lua": ("local function double(n)\n    return n + n\nend\n", ["dif"]),
    "language-bash": ("one() {\n  echo a\n}\ntwo() {\n  echo b\n}\n", ["]f", "x"]),
    "language-toml": ("items = [1, 2, 3]\n", ["9l", " ]a"]),
    "swap-fn-not-found": (SWAP, [" [m", "x"]),
}


def prepare_objects(root, _env):
    for user in ("red", "red-k1"):
        config = root / "config" / user
        config.mkdir(parents=True, exist_ok=True)
        (config / "objects.scm").write_text(
            "(struct_item) @function.outer\n"
            "(struct_item name: (type_identifier) @function.inner)\n"
        )


def launch(name):
    path = "file.txt" if name in ("jump-forced", "jump-untyped", "untyped") else "sample.rs"
    if name.startswith("language-"):
        kind = name.removeprefix("language-")
        path = "sample." + ("sh" if kind == "bash" else kind)
    options = ['keys.normal.F6="MoveToNextFunction"'] if name == "jump-mapped" else []
    if name.startswith("custom-"):
        options = ['languages.rust.grammar.builtin="rust"', 'languages.rust.grammar.textobjects=["objects.scm"]']
        return dict(filename=path, overrides=options, prepare=prepare_objects)
    return dict(filename=path, overrides=options)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    args = parser.parse_args()
    compare(args.red.resolve(), args.cases or CASES, CASES, launch=launch, unchanged={"language-json"})
