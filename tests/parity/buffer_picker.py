"""Compare the bundled Buffers picker through two real, isolated session owners."""

import argparse
import json
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from git_dashboard import settle
from terminal_views import difference, grid, styled_cells
from welcome import BINARY, first_launch

SPACE, CTRL, COMMAND = " b", "\n", ":BufferPicker\r"
ESC, ENTER, NEXT, PREV = "\x1b", "\r", "\x0e", "\x10"
F1, F4, ALT_P = ESC + "OP", ESC + "OS", ESC + "p"
SAVE = ":w\r"
SRC = 'fn main() {\n    let text = "雪";\n    println!("{text}");\n}\n'
LIB = 'pub fn library() {\n    let value = 4;\n    let _ = value;\n}\n'
NOTES = "Notebook\nπ🌊 and e\u0301\nthird line\n"
OPEN = [":e docs/notes.txt\r", "j2l", ":e src/lib.rs\r"]
WALK = [SPACE, NEXT, PREV, "ma", ENTER]
CASES = {
    "one": [SPACE, ESC],
    "ctrl": [CTRL, ESC],
    "ex": [COMMAND, ESC],
    "list": [":buffers\r", ESC],
    "basic": WALK,
    "helix": WALK,
    "alternate": [SPACE, ENTER, SPACE, ENTER],
    "command": [COMMAND, "notes", ENTER, COMMAND, ESC],
    "filter": [SPACE, "src", NEXT, "\x7f", "\x15", "zz", "\x7f", ESC],
    "preview": [SPACE, F4, NEXT, ALT_P, PREV, F4, ESC, SPACE, ESC],
    "help": [SPACE, F1, ESC, ESC],
    "vertical": [SPACE, "notes", "\x16", "\x17w", "\x17o"],
    "horizontal": [SPACE, "notes", "\x13", "\x17w", "\x17o"],
    "modified": ["A!?", ESC, SPACE, PREV, ENTER, "u"],
    "unnamed": [":enew\r", SPACE, ESC],
    "narrow": [(45, 15), *WALK],
    "short": [(87, 10), *WALK],
    "light": WALK,
    "top": WALK,
    "utf8": [":e docs/波.txt\r", SPACE, "波", ENTER],
    "history": [SPACE, "ma", ENTER, SPACE, "\x08", "\x0c", ESC],
    "revisit": [":e src/main.rs\r", SPACE, NEXT, ESC],
    "duplicates": [":e other/main.rs\r", SPACE, "main", NEXT, ENTER],
    "parent": [":e other/main.rs\r", SPACE, "othm", ENTER],
    "previous-query": [SPACE, "ma", ENTER, SPACE, "new", ESC + "[104;5u", "\x0c", ESC],
    "empty-backspace": [SPACE, "\x7f", NEXT, ESC + "\x7f", ESC],
    "cancel": [SPACE, "mai", "\x03", SPACE, ESC],
    "repeated": [SPACE, ESC, CTRL, NEXT, ENTER, SPACE, ENTER, SPACE, ESC],
    "helix-v": [SPACE, "notes", "\x16", "\x17w", "\x17o"],
    "helix-h": [SPACE, "notes", "\x13", "\x17w", "\x17o"],
    "helix-preview": [SPACE, F4, NEXT, F4, PREV, ESC],
    "ascii": WALK,
    "unicode-icons": WALK,
    "no-icons": WALK,
    "plain-icons": WALK,
    "tiny": [(20, 9), SPACE, NEXT, "no", ESC],
    "resize": [SPACE, (70, 20), NEXT, (142, 34), "ma", ESC],
    "dirty-preview": ["A!!!", ESC, ":e docs/notes.txt\r", SPACE, ENTER, "u"],
    "unnamed-split": [":enew\r", SPACE, PREV, "\x16", ESC],
    "unnamed-both": [":enew\r", "imodified", ESC, ":enew\r", SPACE, "Name", ENTER],
    "no-match-split": [SPACE, "zzzz", "\x16", ESC],
    "no-match-wide": [(222, 22), SPACE, "zzz", "\x13", ESC, COMMAND, ESC],
    "unnamed-short": [":enew\r", "im", "odified", "\x7f", ESC, SPACE, ESC],
    "unnamed-plain": [":enew\r", "iabcxyz", ESC, SPACE, ESC],
    "unnamed-off": [":enew\r", "imodified", ESC, SPACE, ESC],
    "named-miss": ["A modified", ESC, SPACE, ESC],
    "empty-label": [":enew\r", SPACE, "ame", ENTER],
    "no-match-enter": [SPACE, "zzzz", ENTER, "\x15", ESC],
    "hidden-preview": [SPACE, NEXT, F4, "ma", ENTER, SPACE, F4, ESC],
    "vertical-save": [SPACE, "notes", "\x16", "rQ", SAVE, "u", SAVE, "\x17o"],
    "horizontal-save": [SPACE, "notes", "\x13", "rQ", SAVE, "u", SAVE, "\x17o"],
    "choose-save": [SPACE, "notes", ENTER, "rQ", SAVE, "u", SAVE, "\x0f", "\t"],
    "live-split": [":vs docs/notes.txt\r", "G", "\x17w", SPACE, "notes", "\x16", "rQ", SAVE, "u", SAVE],
    "burst": [SPACE + "ma", ESC],
    "rapid-ctrl": [CTRL + "ma", ESC],
    "rapid-colon": [COMMAND + "ma", ESC],
    "rapid-escape": [SPACE + ESC, CTRL + ESC, COMMAND + ESC],
    "alternate-deleted": [":bd\r", SPACE, ENTER],
    "undo": ["A!", ESC, SPACE, ENTER, SPACE, ENTER, "u"],
    "jump": [SPACE, "notes", ENTER, "\x0f", "\t", SPACE, ESC],
    "startup": [SPACE, ENTER, SPACE, NEXT, ENTER, ":ls\r"],
    "startup-recent": [":bn\r", ":bn\r", SPACE, ENTER, SPACE, ESC],
    "startup-split": [SPACE, "notes", "\x16", SPACE, NEXT, ENTER, "\x17w"],
    "startup-nav": [SPACE, "entry", "\x04", "\x04", "\x15", "031", ENTER, SPACE, ESC],
    "startup-dirty": ["A!", ESC, SPACE, NEXT, NEXT, ENTER, SPACE, ENTER, "u"],
    "startup-limit": [SPACE, "entry-495", "\x15", "entry-496", ESC, ":bn\r", SPACE, ESC],
    "startup-empty": [":ls\r", ":b #\r", SPACE, ESC, "  ", SPACE, ENTER],
    "startup-helix": [SPACE, NEXT, ENTER, SPACE, ENTER, "\x0f"],
    "startup-delete": [":bn\r", ":bd\r", SPACE, ENTER, SPACE, ESC],
}


def run(exe, reference, name, home):
    paths = ["src/main.rs", "docs/notes.txt", "src/lib.rs", "other/main.rs"] if name.startswith("startup") else None
    if name in ("startup-nav", "startup-limit"):
        count = 65 if name == "startup-nav" else 498
        paths.extend(f"more/entry-{i:03}.txt" for i in range(count))

    def prepare(folder, env):
        cfg = folder / ("config/red" if reference else "config/red-k1")
        cfg.mkdir(parents=True)
        settings = ""
        if name in ("ascii", "unicode-icons", "no-icons"):
            style = {"ascii": "ascii", "unicode-icons": "unicode", "no-icons": "none"}[name]
            settings = f'[picker.icons]\nstyle = "{style}"\n'
        if name == "plain-icons":
            settings = "[picker.icons]\ncolor = false\n"
        (cfg / "config.toml").write_text(settings)
        for path, content in {"src/lib.rs": LIB, "docs/notes.txt": NOTES, "docs/波.txt": "波\n🌼\n",
                              "other/main.rs": "fn other() {}\n"}.items():
            file = folder / "repo" / path
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(content)
        for index, path in enumerate(paths or []):
            if path.startswith("more/"):
                file = folder / "repo" / path
                file.parent.mkdir(exist_ok=True)
                file.write_text(f"entry #{index}\n")

    options = ["key_hints.enabled=false"]
    if name.startswith("helix") or name == "startup-helix":
        options.append("editing_model=helix")
    if name == "unnamed-off":
        options.append("completion.auto_trigger=false")
    if name == "top":
        options.append("picker.input_position=top")
    if name == "light":
        options.append("theme=red-light.json")
    frames, writes = [], []
    with first_launch(exe, reference, home=home, workspace="repo", name="repo/src/main.rs", content=SRC,
                      prepare=prepare, expect_welcome=False, options=options, startup_args=paths) as (ed, cfg):
        ed.sees("fn main")
        ed.resize(110, 28)
        settle(ed, 0.24)
        if paths is None and name not in {"one", "ctrl", "ex", "list"}:
            for key in OPEN:
                ed.send(key, frame=False)
                settle(ed, 0.14)
            ed.sees("pub fn library")
        for step in CASES[name]:
            if isinstance(step, tuple):
                ed.resize(*step)
            else:
                ed.send(step, frame=False)
            # A live Lua worker can answer on a later frame, particularly
            # when returning the full 500-row list to a busy session.
            if name == "no-match-wide" and step == COMMAND:
                ed.sees("is unavailable")
            elif step in (SPACE, CTRL, COMMAND):
                ed.sees("Buffers")
            settle(ed, 0.25 if step == ENTER else 0.17)
            if step == SAVE:
                notes = home / "repo/docs/notes.txt"
                ed.saved(notes)
                writes.append(notes.read_bytes())
            frames.append((*grid(ed), styled_cells(ed)))
        if SAVE in CASES[name]:
            assert writes[0] != NOTES.encode() and writes[-1] == NOTES.encode(), writes
        history = cfg / "preferences.json"
        records = json.loads(history.read_text()).get("picker_history", {}) if history.exists() else {}
        return frames, records, writes


def compare(red, cases, show):
    failed = states = total = saves = 0
    for name in cases:
        with tempfile.TemporaryDirectory(dir="/tmp", prefix="rk-buffers-") as tmp:
            home = Path(tmp).resolve() / "project"
            before, history, writes = run(red, True, name, home)
            home.rename(home.with_name("reference"))
            after, saved, actual = run(BINARY, False, name, home)
            saves += len(writes)
            for i, (a, b) in enumerate(zip(before, after, strict=True)):
                total += 1
                if diff := difference(a, b):
                    print(name, i, repr(CASES[name][i]), diff)
                    failed += 1
                if show:
                    for side, frame in (("Rust", a), ("K1", b)):
                        print(name, i, side, frame[1:3])
                        print("\n".join(f"{y:2} {s}" for y, s in enumerate(frame[0], 1) if s.strip()))
            assert actual == writes, (name, writes, actual)
            if history != saved:
                states += 1
                print(name, "preferences", history, saved)
    print(f"{total-failed}/{total} styled Buffers screens, {len(cases)-states}/{len(cases)} history checks and {saves} saves matched.")
    if failed or states:
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    parser.add_argument("--show", action="store_true")
    args = parser.parse_args()
    compare(args.red.resolve(), args.cases or CASES, args.show)
