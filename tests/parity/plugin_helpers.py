"""Compare Lua text values offline and the same commands in live editor sessions."""

import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from helix_language import settle
from terminal_views import difference, grid, styled_cells
from welcome import BINARY, first_launch

# Cover multibyte and combining characters, a nonbreaking space, dotted
# capital I and final sigma with combining marks on either side.
PLUGIN = """
local red = require("red")
local function report(name, sample)
    red.command {
        name = name,
        result = "string",
        run = function(ctx)
            local text = name .. " [" .. sample() .. "]"
            ctx.ui.message(text)
            return text
        end,
    }
end

report("Trim", function()
    return red.text.trim("\u2003·雪👋·\u00a0") .. "/" .. red.text.trim("\u3000 a\u00a0b\u2028")
end)
report("Spaces", function()
    local tests = {}
    for _, s in ipairs({ "", "\u2003\u00a0\u3000", " \u200b", " \u0301", "\u0085" }) do
        table.insert(tests, tostring(red.text.is_whitespace(s)))
    end
    return table.concat(tests, "/")
end)
report("Lower", function()
    return red.text.lower("İ Σ ΟΣ ΟΣΟ ΑΣ́Α ΆΣ́ ΟΣ'Α É Ç Ÿ ẞ")
end)
report("Indices", function()
    local indexes = {}
    for i = -1, 10 do
        table.insert(indexes, tostring(red.text.byte_to_char("a🌊́β", i)))
    end
    return table.concat(indexes, "/")
end)
"""

EXPECTED = {
    "Trim": "Trim [·雪👋·/a\u00a0b]",
    "Spaces": "Spaces [true/true/false/false/true]",
    "Lower": "Lower [i̇ σ ος οσο ασ́α άς́ οσ'α é ç ÿ ß]",
    "Indices": "Indices [0/0/1/2/2/2/2/3/3/4/4/4]",
}


def offline(exe):
    with tempfile.TemporaryDirectory(prefix="red-lua-text-") as tmp:
        script = Path(tmp) / "helpers.lua"
        script.write_text(PLUGIN)
        results = []
        for name, expected in EXPECTED.items():
            run = subprocess.run(
                [exe, "plugin", "try", script, name, "--json"], cwd=tmp, text=True, capture_output=True,
                env={"HOME": tmp, "XDG_CONFIG_HOME": tmp, "PATH": "/usr/bin:/bin"}, timeout=15,
            )
            assert run.returncode == 0, (run.stdout, run.stderr)
            value = json.loads(run.stdout)["data"]
            assert value["result"] == expected, (name, value["result"])
            results.append((value["result"], value["calls"]))
        return results


def live(exe, reference):
    def install(root, _):
        script = root / "helpers.lua"
        script.write_text(PLUGIN)
        folder = root / ("config/red" if reference else "config/red-k1")
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "config.toml").write_text(f"[plugins]\nhelpers={json.dumps(str(script))}\n")

    with first_launch(exe, reference, prepare=install, expect_welcome=False) as (ed, _):
        ed.sees("untouched")
        settle(ed)
        screens = []
        for name, expected in EXPECTED.items():
            ed.send(f":{name}\r", frame=False)
            ed.sees(expected)
            screens.append((*grid(ed), styled_cells(ed)))
        return screens


def compare(red):
    assert offline(red) == offline(BINARY)
    for name, a, b in zip(EXPECTED, live(red, True), live(BINARY, False), strict=True):
        if diff := difference(a, b):
            raise AssertionError(f"{name} {diff}")
    print(f"{len(EXPECTED)} Lua results, call histories and styled screens matched.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    compare(parser.parse_args().red.resolve())
