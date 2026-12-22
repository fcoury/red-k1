"""Replay the message history and job browser with synthetic local notices."""

import argparse
from datetime import datetime, timedelta
from pathlib import Path
import re
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lua_host import BINARY, difference, frame, settle, with_plugin

OPEN, JOBS, ESC, ENTER = ":messages\r", ":jobs\r", "\x1b", "\r"
FIRST, SECOND, MANY = ":BuildIssue\r", ":LintIssue\r", ":ManyIssues\r"
LARGE = ":LongIssue\r"
UP, DOWN = ESC + "[A", ESC + "[B"
PAGE, BACK = ESC + "[6~", ESC + "[5~"
OK = ":!printf hello\r"
BAD = ":!printf trouble; exit 5\r"
COPY = [OPEN, "y", ESC, ":enew\r", "p", ":w! copied.txt\r"]
PUBLISH = r'''
local red = require("red")
local function issue(key, summary, details)
    red.ui.publish_issue(key, summary, details)
end
red.command{name="BuildIssue",run=function()
    issue("build","Build failed","Use :build for details")
end}
red.command{name="LintIssue",run=function()
    issue("lint","Lint failed","Line one\nLine two")
end}
red.command{name="ReplaceIssue",run=function()
    issue("build","Changed summary","Changed remedy")
end}
red.command{name="ClearIssue",run=function() red.ui.resolve_issue("build") end}
local count = 0
red.command{name="FillHistory",run=function()
    for i=1,256 do
        count = count + 1
        issue("key"..count, "Issue "..count, "Repair "..count)
    end
    red.ui.message("Done "..count)
end}
red.command{name="ChangeFirst",run=function()
    issue("key1", "Edited first problem", "New remedy")
end}
red.command{name="LongIssue",run=function()
    local rows = {}
    for i=1,36 do rows[i]="line "..i.." – café 砂" end
    issue("long","Many lines",table.concat(rows,"\n"))
end}
red.command{name="ManyIssues",run=function()
    for i=1,18 do issue("key"..i,"Row "..i,"Information "..i) end
end}
red.command{name="UnicodeIssue",run=function()
    issue("unicode","雪 é 🎉","alpha\tbeta\n\nCheck all 雪 files")
end}
red.command{name="Quiet",run=function() red.ui.message("Information") end}
red.command{name="Warn",run=function() red.ui.warn("Transient warning") end}
'''


def mouse(button, x, y):
    return f"{ESC}[<{button};{x};{y}M"


CASES = {
    "help": [FIRST, OPEN, ESC+"OP", "j", ENTER, ESC],
    "help-filter": [FIRST, OPEN, ESC+"OP", "jjjj", ENTER, "q"],
    "help-browse": [FIRST, SECOND, OPEN, ESC+"OP", ENTER, ESC],
    "help-details": [LARGE, OPEN, ESC+"OP", "jj", ENTER, ESC],
    "help-search": [FIRST, OPEN, "/", "fail", ESC+"OP", ESC, ESC, ESC],
    "help-narrow": [(44, 13), OPEN, ESC+"OP", ESC, ESC],
    "help-click": [FIRST, OPEN, mouse(0, 88, 23), ESC, ESC],
    "help-jobs": [JOBS, ESC+"OP", ESC, "q"],
    "notice-click": [FIRST, mouse(0, 85, 26), "d", ESC],
    "notice-background": [FIRST, "iabc", mouse(0, 11, 26), "j", ESC, ESC, "u"],
    "notice-visual": [FIRST, "v", "ll", mouse(0, 35, 26), ESC, ESC],
    "notice-dismissed": [FIRST, OPEN, "d", ESC, mouse(0, 35, 26), ESC],
    "cancel": [":!sleep 8\r", "\x03", "d", "q"],
    "mark-running": [":!sleep 8\r", "d", "\x03", ESC, JOBS, ESC],
    "empty": [OPEN, "j", "k", "d", "y", ESC, JOBS, "D", "q"],
    "filters": [OPEN, "f", "f", "f", "f", ESC],
    "search": [OPEN, "/", "word", " test", ESC + "\x7f", "\x7f", ENTER, "/", ESC, ESC],
    "ordinary": [":UnknownThing\r", OPEN, ESC, ":Quiet\r", OPEN, "q", ":Warn\r", OPEN, ESC],
    "short": [(44, 12), OPEN, "/", "unknown", ESC, ENTER, "q"],
    "tiny": [(18, 7), OPEN, "/", "query", ESC, ESC],
    "wide": [(158, 42), OPEN, "f", "/", "abc", ENTER, "q"],
    "narrow": [(64, 14), FIRST, OPEN, "f", "y", ESC],
    "capacity": [*([":FillHistory\r"] * 4), FIRST, OPEN, "/", "Repair 1", ESC, "d", "q",
                 FIRST, OPEN, "/", "Build", ENTER, ESC],
    "coalesce-full": [*([":FillHistory\r"] * 4), ":ChangeFirst\r", OPEN, "/", "New remedy", ENTER, ESC],
    "fixed": [FIRST, OPEN, "j", "k", "d", "q", OPEN, ESC],
    "restart": [FIRST, OPEN, ENTER, "q", FIRST, OPEN, ESC],
    "replace": [FIRST, SECOND, FIRST, OPEN, "j", "k", ESC, ":ReplaceIssue\r", OPEN, "j", ESC],
    "resolve": [FIRST, SECOND, ":ClearIssue\r", OPEN, ESC, FIRST, OPEN, "j", ESC],
    "dismiss": [FIRST, SECOND, OPEN, "j", ENTER, "d", "q", OPEN, ESC],
    "warnings": [FIRST, SECOND, OPEN, "f", "f", DOWN, "d", "f", "f", ESC],
    "query": [FIRST, SECOND, OPEN, "/", "Line one", ENTER, "/", ESC, "j", "/", "fail", ESC, ESC],
    "word": [FIRST, OPEN, "/", "missed", "\x17", "Build", ESC+"\x7f", "failed", ENTER, ESC],
    "job-word": [BAD, "/absent", "\x17", "trouble", ENTER, "q"],
    "paste": [FIRST, SECOND, OPEN, "/", ESC+"[200~Use\n:build"+ESC+"[201~", ESC, "q"],
    "preserve": [FIRST, SECOND, OPEN, DOWN, "/", "observe", "d", "\x7f", ENTER, "k", ESC],
    "ends": [MANY, OPEN, "G", "g", ESC+"[F", ESC+"[H", "/", "g", "G", ESC, ESC],
    "list": [MANY, OPEN, "10j", "jjjjjjjjjjjjjj", "j", "k", UP, DOWN, "f", ESC],
    "mouse": [FIRST, SECOND, OPEN, mouse(0, 10, 4), mouse(64, 8, 4), mouse(65, 9, 3),
              mouse(0, 77, 5), mouse(0, 10, 2), ESC],
    "wheel": [LARGE, OPEN, mouse(65, 48, 9), mouse(65, 48, 9), mouse(64, 50, 4), ESC],
    "details": [LARGE, OPEN, PAGE, BACK, "\x04", "\x04", "j", "\x15", ESC],
    "unicode": [":UnicodeIssue\r", OPEN, "/", "雪", ENTER, "/", ESC, "d", "q"],
    "resize": [FIRST, SECOND, OPEN, "j", (75, 13), (76, 18), (85, 19), (145, 38), (42, 12), ESC],
    "light": [FIRST, SECOND, OPEN, DOWN, "f", "/", "app", ESC, ESC],
    "helix": [FIRST, SECOND, OPEN, DOWN, "d", "q"],
    "copy": [FIRST, *COPY],
    "copy-lines": [SECOND, *COPY],
    "copy-unicode": [":UnicodeIssue\r", *COPY],
    "jobs": [OK, "d", "D", "q", JOBS, ESC],
    "failed": [BAD, "f", "f", "f", "f", "d", "D", ESC],
    "job-search": [OK, "/", "hello", ENTER, "j", "y", ESC, OPEN, ESC, JOBS, "q"],
}
CLOCK = re.compile(r"(?<![0-9])(?:\d{4}-\d\d-\d\d )?\d\d:\d\d:\d\d(?![0-9])")


def snapshot(ed, start):
    rows, cursor, native, cells = frame(ed)
    end = datetime.now()
    # Each editor uses its own local receipt time. Validate the full date
    # and the list's time of day, then mask only those digits, keeping styles.
    def stamp(match):
        value = match[0]
        if len(value) == 8:
            parsed = datetime.strptime(value, "%H:%M:%S").time()
            times = [datetime.combine(day.date(), parsed) for day in (start, end)]
        else:
            times = [datetime.strptime(value, "%Y-%m-%d %H:%M:%S")]
        assert any(start - timedelta(seconds=1) <= t <= end + timedelta(seconds=1) for t in times), value
        return re.sub(r"\d", "#", value)

    positions = set()
    # Only the leading spinner frame depends on animation time.
    if re.match(r"^[⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏] Shell running: ", rows[-1]):
        rows[-1] = "⠋" + rows[-1][1:]
        positions.add((ed.rows, 0))
    for y, text in enumerate(rows, 1):
        for m in CLOCK.finditer(text):
            positions.update((y, i) for i in range(*m.span()))
        rows[y-1] = CLOCK.sub(stamp, text)
    styles = [(y, x, rows[y-1][x] if (y, x) in positions else ch, *style) for y, x, ch, *style in cells]
    return rows, cursor, native, styles


def run(exe, reference, home, case):
    start = datetime.now()
    options = {"helix": ["editing_model=helix"], "light": ["theme=red-light.json"]}.get(case, [])
    frames = []
    with with_plugin(exe, reference, home, PUBLISH, options=options) as (ed, _):
        for index, step in enumerate(CASES[case]):
            if isinstance(step, tuple):
                ed.resize(*step)
            else:
                ed.send(step, frame=False)
            if step == ":FillHistory\r":
                ed.wait(lambda: f"Done {(index + 1) * 256}" in ed.screen, timeout=20)
            if step == "\x03":
                ed.sees("Shell cancelled")
            if step == OK or step == BAD:
                ed.sees("Shell finished" if step == OK else "Shell failed")
            settle(ed, 0.12)
            frames.append(snapshot(ed, start))
        path = home / "work/copied.txt"
        data = path.read_bytes() if path.exists() else None
        return frames, data


def compare(red, cases, show):
    failures = total = saves = 0
    for name in cases:
        with tempfile.TemporaryDirectory(prefix="msg", dir="/tmp") as tmp:
            home = Path(tmp).resolve() / "home"
            expected, saved = run(red, True, home, name)
            home.rename(home.with_name("original"))
            actual, written = run(BINARY, False, home, name)
            if name.startswith("copy"):
                print(name, "saved", repr(saved), repr(written))
                if not saved or saved != written:
                    failures += 1
                else:
                    saves += 1
            for i, (a, b) in enumerate(zip(expected, actual, strict=True)):
                total += 1
                if diff := difference(a, b):
                    failures += 1
                    print(name, i, repr(CASES[name][i]), diff)
                    if show:
                        for y, (old, new) in enumerate(zip(a[0], b[0]), 1):
                            if old != new:
                                print(y, repr(old), repr(new))
    print(f"{total} history screens, {saves} register saves, {failures} differences.")
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    parser.add_argument("--show", action="store_true")
    args = parser.parse_args()
    compare(args.red.resolve(), args.cases or CASES, args.show)
