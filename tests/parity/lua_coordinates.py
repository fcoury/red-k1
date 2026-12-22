"""Compare Lua string widths, buffer indices and live cursor reports."""

import argparse
import json
import re
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lua_host import BINARY, with_plugin, difference, frame, settle

TEXT = "A\tπe\u0301海🌊z\n👩\u200d💻z👨\u200d👩\u200d👧\u200d👦!\n\t\tabc\nplain text\n\n"
WORDS = [
    "", "plain", "new\nline", "a\tb", "\r\n", "\x01\r\x7f\x1b", "naïve", "e\u0301", "\u0301", "\u200d",
    "海", "aπ海🌊z", "👩\u200d💻", "👨\u200d👩\u200d👧\u200d👦", "🇧🇷", "🌊🇯🇵", "👋🏾", "♥️", "♥", "✅",
    "a1️⃣b", "⚙️", "⋯", "λ", "か\u3099", "नमस्ते", "سلام", "café", "⛳︎", "✈️🌎", "שלום", "𝄞", "🍵\t🍵",
]
CASES = {
    "widths": [],
    "columns": [],
    "crlf": [],
    "sequences": [],
    "callback": [],
    "cursor": ["l", "l", "l", "l", "l", "l", "j0", "l", "l", "j0", "2l"],
    "helix": ["l", "l", "l", "l", "l", "l", "jgh", "l", "l", "jgh", "2l"],
    "variable-tabs": ["2l", "2j0", "l", "l", "l"],
}


def lua_quote(text):
    quoted = json.dumps(text, ensure_ascii=False)
    return re.sub(r"\\u00([0-9a-f]{2})", lambda m: f"\\{int(m[1], 16):03}", quoted)


def plugin(requests, callback):
    if callback:
        return """
local red = require("red")
red.command {
    name = "ObserveMetrics",
    run = function(ctx)
        ctx.editor.text_width("👩‍💻", function(width)
            ctx.editor.char_index_to_display_column(6, 0, function(column)
                ctx.editor.display_column_to_char_index(4, 0, function(index)
                    ctx.storage.set("metrics1", red.array({width, column, index}))
                    ctx.ui.message("observed 3 metrics #1")
                end)
            end)
        end)
    end
}
"""
    return """
local red = require("red")
local sequence = 0
red.command {
    name = "ObserveMetrics",
    run = function(ctx)
        sequence = sequence + 1
        local output = red.array()
        local function record(value, err)
            if value == nil then output[#output + 1] = { error = err and err.message or "nil" }
            else output[#output + 1] = value end
        end
""" + "".join(f"        record(ctx.editor.{request})\n" for request in requests) + """
        ctx.storage.set("metrics" .. sequence, output)
        ctx.ui.message("observed " .. #output .. " metrics #" .. sequence)
    end
}
"""


def probes(name):
    if name == "widths":
        return [f"text_width({lua_quote(word)})" for word in WORDS]
    if name == "sequences":
        values = [
            "لا", "لَّٰا", "א\u200dל", "\u17d2\u1780", "\u2d31\u2d7f\u2d3c", "🇧🇷🇧", "🇧🇷🇺🇸", "\u200b",
            "👩🏻\u200d🚀", "🧑🏾\u200d❤️\u200d🧑🏻", "🏳️\u200d🌈", "a\x00b", "x\x80y", "a\u00adb", "✅\ufe0e",
            "🌊\u200d🌊\t🌊", "ل\u200dا\tلا", "لا\r\nلا", "§لا§", "「世界」", "1️⃣", "가", "𝄞️", "a\u0301\u0300",
        ]
        return [f"text_width({lua_quote(word)})" for word in values]
    if name == "callback":
        return ["text_width", "char_index_to_display_column", "display_column_to_char_index"]
    if name in ("columns", "crlf"):
        return [f"{method}({x}, {y})"
                for y in (0, 1, 2, 3, 4, 5, 6, 9, -1)
                for x in (0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 12, 77, -1)
                for method in ("char_index_to_display_column", "display_column_to_char_index")]
    return ["cursor()", "display_column()"]


def run(exe, reference, home, name, requests):
    options = ["editing_model=helix"] if name == "helix" else []
    settings = 'vartabstop = "3,5,2"\n' if name == "variable-tabs" else ""
    results = []
    content = TEXT.replace("\n", "\r\n") if name == "crlf" else TEXT
    with with_plugin(exe, reference, home, plugin(requests, name == "callback"), options=options,
                     content=content, settings=settings) as (ed, read):
        for sequence, step in enumerate(["", *CASES[name]], 1):
            if step:
                ed.send(step, frame=False)
                settle(ed, 0.09)
            ed.send(":ObserveMetrics\r", frame=False)
            message = f"observed {len(requests)} metrics #{sequence}"
            ed.wait(lambda: message in ed.screen, timeout=12)
            settle(ed, 0.05)
            payload = read(f"metrics{sequence}")
            assert len(payload) == len(requests)
            results.append((payload, frame(ed)))
    return results


def compare(red, names, show):
    replies = failed = screens = grids = 0
    for name in names:
        requests = probes(name)
        with tempfile.TemporaryDirectory(dir="/tmp", prefix="rk-metrics-") as tmp:
            home = Path(tmp).resolve() / "project"
            before = run(red, True, home, name, requests)
            home.rename(home.with_name("rust"))
            after = run(BINARY, False, home, name, requests)
            for i, ((old, a), (new, b)) in enumerate(zip(before, after, strict=True)):
                screens += 1
                if diff := difference(a, b):
                    print(name, i, diff)
                    grids += 1
                for call, expected, actual in zip(requests, old, new, strict=True):
                    replies += 1
                    if expected != actual:
                        failed += 1
                    if show or (expected != actual and failed <= 12):
                        print(name, i, repr(call), expected, actual)
    print(f"{replies-failed}/{replies} Lua coordinate replies, {screens-grids}/{screens} styled screens matched.")
    if failed or grids:
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    parser.add_argument("--show", action="store_true")
    args = parser.parse_args()
    compare(args.red.resolve(), args.cases or CASES, args.show)
