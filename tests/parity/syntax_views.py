"""Compare source colors, font styles and cursor cells after a real edit."""

import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from helix_views import ESC, painted
from terminal_views import capture, difference
from welcome import BINARY, first_launch

RUST = r'''fn main() {
    let value = 42;
    let ready = true;
    let greeting = "hey 👋";
    let escaped = "quote \"\n";
    // a line comment
    println!("{}", greeting);
    client.run(value);
}

#[derive(Debug)]
pub struct Client<'a> {
    name: &'a str,
}

impl<'a> Client<'a> {
    fn run(&self, count: usize) -> Option<u8> {
        if count > 0 { Some(42) } else { None }
    }
}
'''
TOML = '''# Reproduce key, value and punctuation overlaps.
[project]
name = "orchid 🌺"
enabled = true
count = 12_340
scale = 2.50
release = 2026-11-21T07:32:00Z
owner.email = "address@example.invalid"
paths = ["one", "two"]
item = { label = "line", active = false }
'quoted key' = 'text'

[[target]]
script = """
first
last"""
'''
TOML_EDITS = ["j", "j", "j", "j", "$", "a7", ESC, "u", "2j", "2j", "j", "3j", "G", "gg"]
COMMIT = """feat(git): review changes

# --- Red commit context (not part of the commit message) ---
# Commands:
# On branch fëat/delivery
# Your branch is ahead of 'origin/main' by 1 commit.
# Changes to be committed:
#  modified:  src/文.rs
#  renamed:   Café.txt -> café.md
#  new file:  tests/abc
#  deleted: old name
# M  local.py
# ??  untracked.go
# Staged diff:
"""
PATCH = """diff --git a/a.txt b/a.txt
index 123abc..abc123 100644
--- a/a.txt
+++ b/a.txt
@@ -1,2 +1,2 @@ title
  original
-removed
+inserted
++ plus
-- minus
+++not a header
---not a header
@single
"""
GIT_EDITS = ["j", "j", "0x", "u", "G", "gg", "3j", "$", "A!", ESC, "u"]
C_SOURCE = """// Local symbols
int sum(int left, int right) {
    return left + right;
}
static const char *name = "demo";
"""
C_STEPS = ["l", "j", "w", "j", "2w", "ciwtotal", ESC, "u", "G", "gg"]
LUA = r'''-- A module that emits an event.
local red = require("red")
local LIMIT <const> = 3
local values = { limit = 42, name = "line\nvalue", valid = true }
function values:run(a, b, ...)
    if self.valid and b ~= nil then
        for i = 1, LIMIT do print(i, a) end
    elseif not a then
        return false
    end
    return self.name .. " 🌊"
end
red.command { name = "Go", run = function(ctx)
    ctx.ui.message(values:run("é", 1))
end }
'''
BASH = r'''#!/usr/bin/env bash
# Match commands, flags, branches and expansions.
greet() {
  if test -n "$1"; then
    echo "Hello, ${1} 🌺"
  elif false; then
    printf '%s' "oops"
  else
    echo "$(date)" | cat -n
  fi
}
for name in one two; do greet "$name"; done
'''
BASH_EDITS = ["j", "2j", "2j", "2j", "2k", "k", "A!", ESC, "u", "G", "gg"]
JSON = r'''{
  "title": "ice 🌊 and é",
  "key\n\u0020": "quote \" and \\",
  "id": -22.31e+7,
  "valid": true, "empty": null, "disabled": false,
  "nested": [{"target": 5}, 0, 17, ""]
}
'''
JSON_EDITS = ["j", "w", "j", "2l", "j", "02w", "$", "i4", ESC, "u", "j", "j", "gg"]
LUA_EDITS = ["j", "w", "j", "0x", "u", "j", "w", "3j", "$", "4j", "gg"]
CASES = {
    # Removing the first letter of elif changes how the error-recovering
    # Bash grammar interprets the following else and fi. Check both replays.
    "bash-incomplete": ("half.sh", "if foo\nthen\n  if bar\n  then echo yes\n  fi\nelif test\nelse\n  echo no\nfi\n",
                        ["5j", "x", "u", "\x12", "u"]),
    **{"bash" + variant: ("script.sh", BASH, BASH_EDITS) for variant in ("", "-light", "-nord")},
    **{"json" + variant: ("sample.json", JSON, JSON_EDITS) for variant in ("", "-light", "-nord")},
    **{"jsonc" + variant: ("sample.jsonc", "// note\n" + JSON, ["l", *JSON_EDITS])
       for variant in ("", "-light", "-nord")},
    "json-broken": ("broken.json", '{"unterminated": "text\n', ["l", "w", "$", "a\"}", ESC, "u"]),
    **{"lua" + variant: ("sample.lua", LUA, LUA_EDITS) for variant in ("", "-light", "-nord")},
    "lua-error": ("broken.lua", "local red=require('red')\nlocal thing =\n", ["j", "$", "A1", ESC, "u"]),
    "c": ("sample.c", C_SOURCE, C_STEPS),
    "c-light": ("sample.c", C_SOURCE, C_STEPS),
    "cpp": ("sample.cpp", C_SOURCE, C_STEPS),
    "header": ("sample.h", C_SOURCE, C_STEPS),
    **{f"no-provider-{ext}": (f"sample.{ext}", C_SOURCE, ["l", "j", "w", "x", "u"])
       for ext in ("go", "swift", "java", "kt", "cs", "php", "rb", "zig", "ml", "hs",
                   "css", "scala", "dart", "sql", "proto", "hpp", "xml", "tf", "pl", "graphql")},
    **{"commit" + variant: ("COMMIT_EDITMSG", COMMIT, GIT_EDITS) for variant in ("", "-light", "-nord")},
    **{"patch" + variant: ("changes.diff", PATCH, GIT_EDITS) for variant in ("", "-light", "-nord")},
    "embedded-patch": ("COMMIT_EDITMSG", COMMIT + "".join("# " + line for line in PATCH.splitlines(True)), GIT_EDITS),
    "toml": ("test.toml", TOML, TOML_EDITS),
    "toml-light": ("test.toml", TOML, TOML_EDITS),
    "toml-nord": ("test.toml", TOML, TOML_EDITS),
    "ignore": (".ignore", "*.exclude\n# comment\n!Rescue.me\npackages/**/build/\n[0-9]*\n", [
        "l", "j", "j", "j", "w", "0", "x", "u", "gg",
    ]),
    "gitignore": (".gitignore", "/target\n# keep this\n!.small\nout/*.log\n", ["w", "j", "j", "j", "$"]),
    "counted": ("jumps.txt", "".join(f"row {i} content\n" for i in range(1, 91)),
                ["50G", "2l", "61G", "88G", "90G", "gg", "14G", "G", "gg"]),
    "large": ("large.rs", "fn sample(x: i32) -> Option<i32> { Some(x + 1) } // comment\n" * 6000,
              ["j", "3141G", "w", "ciwrenamed", ESC, "u", "G", "gg"]),
    "pairs": ("paired.txt", "(a [b] c)\n[head\n{tail}\n]\n", [
        "l", "h", "3l", "2l", "0", "i", ESC, "j", "j", "j", "k", "x", "u",
    ]),
    "quoted": ("quoted.txt", "(left\n\"ignore )\" // )\n/* more ) */\nright)\n", [
        "l", "h", "j", "k", "3j", "$", "x", "u",
    ]),
    "lifetime": ("lifetime.rs", "fn f<'a>(\n    thing: &'a str,\n    value: char,\n) {}\n", [
        "8l", "j", "2j", "0", "3l", "l", "h", "gg", "8l",
    ]),
    "custom": ("pairs.txt", "«hello 👋»\n(two)\n", ["l", "h", "j", "0", "k", "$"]),
    "prefix": ("main.rs", "fn main() {\n    let a = 0;\n}\n", [
        "i", "a", "b", "c", ESC, "j", "k", "u", "\x12",
    ]),
    "burst": ("main.rs", "fn main() {\n    let a = 0;\n}\n", [
        "iabc", "\x7f", "\x7f", "\x7f", ESC, "iinserted", ESC, "u",
    ]),
    "paste": ("main.rs", "fn main() {\n    let a = 0;\n}\n", [
        "i\x1b[200~abc\x1b[201~", ESC, "j", "k", "u",
    ]),
    "tokens": ("example.rs", "fn demo() {\n    let alpha = 1234;\n    let truth = fals;\n}\n", [
        "w", "li界", "a", ESC, "j", "02w", "lix", ESC, "w", "w", "i9", ESC, "u", "j", "$", "ie", ESC, "u",
    ]),
    "last-rust": ("tail.rs", "fn one() {}\nfn tail() {}", ["l", "j", "l", "A\r", ESC, "u", "gg"]),
    "last-only": ("one.rs", "fn one() { call(); }", ["l", "w", "$", "A\r", ESC, "u"]),
    "last-brace": ("tail.rs", "fn first() {\n    a();\n}\nfn last() {}\n", ["G", "dd", "gg", "u"]),
    "last-json": ("demo.json", '{\n  "foo": true,\n  "ok": 17}', ["j", "j", "$", "A\r", ESC, "u"]),
    "last-bash": ("demo.sh", "if true; then\n  echo hello\nfi", ["j", "j", "gg"]),
    "last-lua": ("demo.lua", "function f()\n  return 42\nend", ["j", "j", "gg"]),
    "basic": ("main.rs", "fn main() {\n    let value = 42;\n}\n", ["j", "k", "w", "ciwstart", ESC, "u"]),
    "rust": ("names.rs", RUST, ["j", "k", "3j", "2j", "4j", "4j", "4j", "gg"]),
    "light": ("names.rs", RUST, ["j", "k", "3j", "2j", "4j", "4j", "4j", "gg"]),
}


def trial(exe, reference, case):
    name, content, steps = CASES[case]
    options = ["theme=red-light.json"] if case == "light" or case.endswith("-light") else []
    if case.endswith("-nord"):
        options.append("theme=nord.json")
    if case in ("prefix", "burst", "paste", "tokens"):
        # An automatic completion popup can obscure the source colors.
        options.append("completion.auto_trigger=false")
    if case == "custom":
        options.append('matchit.pairs=[["«","»"]]')
    with first_launch(exe, reference, name=name, content=content, options=options) as (ed, _):
        return capture(ed, steps, painted)


def compare(red, cases):
    total = errors = 0
    for case in cases:
        expected = trial(red, True, case)
        actual = trial(BINARY, False, case)
        for key, old, new in zip(CASES[case][2], expected, actual, strict=True):
            total += 1
            if diff := difference(old, new):
                errors += 1
                print(f"{case} {key!r} {diff}")
    print(f"{total-errors}/{total} source grids, cursors and styles matched.")
    return not errors


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    args = parser.parse_args()
    if not compare(args.red.resolve(), args.cases or CASES):
        raise SystemExit(1)
