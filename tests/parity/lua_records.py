"""Check the host messages produced by Lua's four editor event recorders."""

import argparse
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lua_host import BINARY, difference, frame, settle, with_plugin

SOURCE = "A🌊ébc\nneedle 雪 here\nlast\n"
RUN = ":Record\r"
CASES = {
    "cursor": [RUN],
    "mode": [RUN],
    "highlight": [RUN],
    "clear": [RUN],
    "missing-fields": [RUN],
    "wrong-types": [RUN],
    "negative": [RUN],
    "scalar": [RUN],
    "live-cursor": ["l", "l", "j"],
    "live-mode": ["i", "\x1b"],
    "live-search": ["/needle\r", ":noh\r"],
    "live-reverse": ["G", "?雪\r", ":noh\r"],
    "live-helix": ["l", "j", "i", "\x1b"],
}
CALLS = {
    "cursor": 'cursor_moved({from={x=4,y=2},to={x=7,y=5},cause="Jump",mode="Normal"})',
    "mode": 'mode_changed({from="Insert",to="Normal",cause="Escape"})',
    "highlight": 'search_highlighted({source="word",term="café 🌊",direction="backward"})',
    "clear": 'search_cleared({term="雪"})',
    "missing-fields": 'cursor_moved({to={x=2},mode="Visual"})',
    "wrong-types": 'mode_changed({from=false,to=1,cause={}})',
    "negative": 'cursor_moved({from={x=-1,y=2.5},to={x="1",y=17},cause="Test"})',
    "scalar": 'search_highlighted(false)',
}


def script(name):
    prefix = 'local red = require("red")\n'
    if name in CALLS:
        return prefix + 'red.command { name="Record", run=function(ctx) ctx.editor.record_' + CALLS[name] + ' end }\n'
    events = {
        "live-cursor": ["cursor:moved"],
        "live-mode": ["mode:changed"],
        "live-search": ["search:highlighted", "search:cleared"],
        "live-reverse": ["search:highlighted", "search:cleared"],
        "live-helix": ["cursor:moved", "mode:changed"],
    }
    return prefix + "\n".join(
        f'red.on("{event}",function(ctx,info) ctx.editor.record_{event.replace(":", "_")}(info) end)'
        for event in events[name]
    )


def run(exe, reference, home, name):
    options = ["editing_model=helix"] if name == "live-helix" else []
    results = []
    with with_plugin(exe, reference, home, script(name), options=options, content=SOURCE) as (ed, _):
        for step in CASES[name]:
            ed.send(step, frame=False)
            settle(ed, 0.24)
            results.append(frame(ed))
    return results


def offline(exe, name, root):
    plugin = root / "record.lua"
    plugin.write_text(script(name))
    result = subprocess.run(
        [exe, "plugin", "try", plugin, "Record", "--json"], text=True, capture_output=True,
        cwd=root, env={"HOME": str(root), "XDG_CONFIG_HOME": str(root), "PATH": "/usr/bin:/bin"}, timeout=10,
    )
    assert result.returncode and "requires a live service" in result.stderr, result
    return result.returncode, result.stdout, result.stderr


def compare(red, cases):
    checks = failures = rejected = 0
    for name in cases:
        with tempfile.TemporaryDirectory(dir="/tmp", prefix="rk-record-") as tmp:
            if name in CALLS:
                assert offline(red, name, Path(tmp)) == offline(BINARY, name, Path(tmp)), name
                rejected += 1
            root = Path(tmp).resolve() / "editor"
            expected = run(red, True, root, name)
            root.rename(root.with_name("rust"))
            actual = run(BINARY, False, root, name)
            for i, (a, b) in enumerate(zip(expected, actual, strict=True)):
                checks += 1
                if reason := difference(a, b):
                    print(name, i, reason)
                    failures += 1
    print(f"{checks-failures}/{checks} Lua event recorder screens and {rejected} offline rejections matched.")
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    args = parser.parse_args()
    compare(args.red.resolve(), args.cases or CASES)
