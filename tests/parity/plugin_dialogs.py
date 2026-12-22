"""Compare a Lua prompt's rendered selection, result payload and cancellation."""

import argparse
import json
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from git_dashboard import settle
from terminal_views import difference, grid, styled_cells
from welcome import BINARY, first_launch

ESC = "\x1b"
ENTER = "\r"
LEFT = ESC + "[D"
RIGHT = ESC + "[C"
HELP = ESC + "OP"
PASTE = ESC + "[200~y\r\n" + ESC + "[201~"
CASES = {
    "series": ["hello", ENTER, "y", "next", ENTER],
    "confirm-default": [ENTER],
    "confirm-yes": ["y"],
    "confirm-no": ["N"],
    "confirm-cancel": [ESC],
    "confirm-control": ["\x03"],
    "confirm-paste": [PASTE, ENTER],
    "confirm-move": ["h", "l", "k", "j", LEFT, RIGHT, LEFT, ENTER],
    "confirm-tab": ["\x1b[Z", "\t", "\x1b[Z", ENTER],
    "confirm-help": [HELP, ESC, ENTER],
    "confirm-long": [(36, 12), "h", ENTER],
    "confirm-wrapped": [(38, 10), "\x1b[B", "\x1b[A", HELP, ESC, ENTER],
    "confirm-options": [LEFT, ENTER],
    "confirm-many": [(58, 12), "\x1b[B", "\x1b[B", "\x1b[A", ENTER],
    "confirm-themed": ["h", "l", "y"],
    "confirm-wait": [ENTER],
    "confirm-wait-yes": ["y"],
    "input-empty": [ENTER],
    "input-space": ["   ", ENTER],
    "input-replace": ["n", "e", "w", ENTER],
    "input-submit": [ENTER],
    "input-cancel": [ESC],
    "input-control": ["\x03"],
    "input-paste": ["\x1b[200~  first 🌊\r\nignored\x1b[201~", ENTER],
    "input-edit": [LEFT, "\x7f", "\x01", "A", "\x05", "\x1b[3~", ENTER],
    "input-word": ["one two", "\x17", "next", LEFT, "\x15", ENTER],
    "input-move": ["\x01", RIGHT, "\x06", "\x02", "\x04", "\x05", ENTER],
    "input-clear": ["\x7f", "fresh", ENTER],
    "input-delete": ["\x1b[3~", "fresh", ENTER],
    "input-tab": ["\t", "next", ENTER],
    "input-skip": ["x", "\x16", "y", "z", ENTER],
    "input-forward": [RIGHT, "\x1b[3~", ENTER],
    "input-first": ["\x01", "\x7f", "x", ENTER],
    "input-control-word": ["\x17", "x", ENTER],
    "input-alt": ["word two", "\x1b\x7f", "x", ENTER],
    "input-long": [(42, 14), "\x05", "x" * 48, LEFT, ENTER],
    "input-wide-scroll": [(22, 12), "https://example.test/日本/長い/雪.git", LEFT, "\x01", "\x05", ENTER],
    "input-unicode": ["é界👩‍💻", LEFT, "\x7f", "波", ENTER],
    "input-help": [HELP, ESC, "word", ENTER],
    "input-wait": ["x", ENTER],
    "input-wait-cancel": [ESC],
    "input-light": [LEFT, RIGHT, "x", ENTER],
}

PLUGIN = """
local red = require("red")
local kind = CASE
local title = "Review action"
local message = "Apply the proposed change?"
local initial = "winter.txt"
local handle
if kind == "input-empty" then initial = "" end
if kind == "confirm-wrapped" then
    message = "Rename this file?\\n" .. string.rep("nested/", 18) .. "重要.txt"
elseif kind == "confirm-long" then
    message = "Check the text carefully before making a choice about this operation."
end
local function record(action, value)
    red.storage.set("answer", { action=action, value=value, handle=handle })
    red.ui.message("Reply recorded")
end
red.command {name="DialogTrial", run=function()
    if kind == "series" then
        local ids = red.array()
        local function final(text)
            record("series", {text=text, ids=ids})
        end
        local function approved(item)
            assert(item.id == "accept")
            ids[3] = red.ui.open_input(title, initial, {submitted=final})
        end
        local function begin(text)
            assert(text == "hello")
            ids[2] = red.ui.open_confirm(title, message, {selected=approved})
        end
        ids[1] = red.ui.open_input(title, initial, {submitted=begin})
    elseif kind == "confirm-wait" or kind == "confirm-wait-yes" then
        record("waited", red.ui.confirm {title=title, message=message})
    elseif kind == "input-wait" or kind == "input-wait-cancel" then
        record("waited", red.ui.input {title=title, initial=initial})
    elseif kind:sub(1, 7) == "confirm" then
        local callbacks = {
            selected = function(item) record("selected", item) end,
            cancelled = function() record("cancelled") end,
        }
        if kind == "confirm-options" or kind == "confirm-many" then
            local rows = red.array()
            for i=1,(kind == "confirm-many" and 14 or 2) do
                rows[i] = {{text="Row " .. i, style={bold=true, italic=false}}, {text="  body"}}
            end
            handle = red.ui.open_confirm(title, message, callbacks, {accept_label="Proceed", cancel_label="Back", rows=rows})
        else
            handle = red.ui.open_confirm(title, message, callbacks)
        end
    else
        handle = red.ui.open_input(title, initial, {
            submitted = function(text) record("submitted", text) end,
            cancelled = function() record("cancelled") end,
        })
    end
end}
"""


def run(exe, reference, case):
    def setup(root, _):
        cfg = root / ("config/red" if reference else "config/red-k1")
        cfg.mkdir(parents=True)
        path = cfg / "question.lua"
        path.write_text(PLUGIN.replace("CASE", json.dumps(case)))
        (cfg / "config.toml").write_text(f"[plugins]\nquestion={json.dumps(str(path))}\n")

    frames = []
    options = ["theme=red-light.json"] if case in ("input-light", "confirm-themed") else []
    with first_launch(exe, reference, options=options, expect_welcome=False, prepare=setup) as (ed, cfg):
        ed.sees("untouched")
        settle(ed, 0.28)
        for step in [":DialogTrial\r", *CASES[case]]:
            if isinstance(step, tuple):
                ed.resize(*step)
            else:
                ed.send(step, frame=False)
                if step.startswith(":"):
                    ed.sees("Review action")
            settle(ed, 0.18)
            frames.append((*grid(ed), styled_cells(ed)))
        ed.sees("Reply recorded")
        if reference:
            storage = json.loads((cfg / "preferences.json").read_bytes())["plugin_storage"]
            answer = storage["question:answer"]
        else:
            answer = json.loads((cfg.parents[1] / "state/red-k1/plugin-question.answer.json").read_bytes())
    return frames, answer


def compare(red, cases):
    total = failed = 0
    for case in cases:
        old, expected = run(red, True, case)
        new, actual = run(BINARY, False, case)
        if expected != actual:
            print("reply", case, expected, actual)
            failed += 1
        for i, (a, b) in enumerate(zip(old, new, strict=True)):
            total += 1
            if diff := difference(a, b):
                print(case, i, diff)
                failed += 1
    print(f"Checked {total} styled dialog screens and {len(cases)} replies, {failed} differences.")
    return failed == 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    args = parser.parse_args()
    if not compare(args.red.resolve(), args.cases or CASES):
        raise SystemExit(1)
