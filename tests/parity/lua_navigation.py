"""Drive plugin navigation from the public Lua SDK through a local owner."""

import argparse
import json
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lua_host import with_plugin, BINARY, frame, difference, settle

FILES = {
    "main.txt": "start\norigin\n",
    "topics/notes.txt": "notebook\nπ🌊 and e\u0301\nthird line\n",
    "src/shared.txt": "source\n",
    "docs/shared.txt": "documentation\n",
    "src/sample.rs": "fn sample() {\n    let x = 3;\n}\n",
}
LAUNCH = list(FILES)[:-1]
COMMANDS = {
    "PickFiles": "ctx.ui.files()",
    "PickThenClose": "ctx.ui.files() ctx.ui.close_dialog()",
    "Show": "ctx.ui.show_dialog()",
    "Close": "ctx.ui.close_dialog()",
    "ByName": 'ctx.buffers.open_name("notes.txt")',
    "BySuffix": 'ctx.buffers.open_name("topics/")',
    "ByNumber": 'ctx.buffers.open_name("2")',
    "ById": 'ctx.buffers.open(2)',
    "ByMissingId": 'ctx.buffers.open(912)',
    "ByMissingNumber": 'ctx.buffers.open_name("912")',
    "ByMissing": 'ctx.buffers.open_name("absent")',
    "ByAmbiguous": 'ctx.buffers.open_name("shared.txt")',
    "ByPartial": 'ctx.buffers.open_name("sha")',
    "ByAbsolute": 'ctx.buffers.open_name(ctx.buffers.list()[3].path)',
    "ByAlternate": 'ctx.buffers.open_name("#")',
    "ByNew": 'ctx.buffers.open_name("[No Name]")',
    "ByCurrent": 'ctx.buffers.open_name("main.txt")',
    "InspectBuffers": 'ctx.storage.set("rows",ctx.buffers.list()) ctx.ui.message("stored buffer list")',
    "Clear": "ctx.editor.clear_search_highlight()",
    "Definition": "ctx.lsp.definition()",
    "Hover": "ctx.lsp.hover()",
    "Diagnostics": "ctx.lsp.line_diagnostics()",
    "RefreshDiagnostics": "ctx.lsp.refresh_diagnostics()",
}
PLUGIN = 'local red=require("red")\n' + "".join(
    f'red.command {{name="Probe{name}",run=function(ctx) {code} end}}\n' for name, code in COMMANDS.items()
)


def probe(name):
    return ":Probe" + name + "\r"


ESC, ENTER, BACK, AHEAD, SAVE = "\x1b", "\r", "\x0f", "\t", ":w\r"
CASES = {
    "file": [probe("PickFiles"), "sample:2", ENTER, BACK, AHEAD],
    "path": [probe("PickFiles"), "sample", ENTER, BACK, AHEAD],
    "current-file": [probe("PickFiles"), "main:2", ENTER, BACK, AHEAD],
    "already-open": [probe("PickFiles"), "notes", ENTER, BACK, AHEAD],
    "from-key": ["j2l", "\x10", "notes:3", ENTER, BACK, AHEAD],
    "key-current": ["\x10", "main:2", ENTER, BACK, AHEAD],
    "key-existing": ["\x10", "notes", ENTER, BACK, AHEAD],
    "key-new": ["\x10", "sample", ENTER, BACK, AHEAD],
    "cancel": [probe("PickFiles"), "notes", ESC],
    "file-preview": [probe("PickFiles"), "\x1bOS", "\x0e", "\x1bp", ESC],
    "helix": [probe("PickFiles"), "sample:2", "\x16", "\x17w"],
    "close-new": [probe("PickThenClose"), ESC],
    "empty-close": [probe("Close"), ESC],
    "show": [probe("Show"), ESC],
    "open": ["j2l", probe("ByName"), BACK, AHEAD],
    "suffix": [probe("BySuffix"), "j", probe("ByAlternate")],
    "number": [probe("ByNumber"), ":ls\r", ESC],
    "by-id": [probe("ById"), BACK, AHEAD],
    "absolute": [probe("ByAbsolute"), probe("ByAlternate")],
    "no-alternate": [probe("ByAlternate"), ESC],
    "missing-id": [probe("ByMissingId"), ESC],
    "missing-number": [probe("ByMissingNumber"), ESC],
    "missing": [probe("ByMissing"), ESC],
    "ambiguous": [probe("ByAmbiguous"), ESC],
    "partial": [probe("ByPartial"), ESC],
    "unnamed": [":enew\r", "iabc", ESC, probe("ByCurrent"), probe("ByNew"), "u"],
    "same": ["j", probe("ByCurrent"), BACK],
    "buffer-info": [probe("InspectBuffers")],
    "buffer-cursors": [":bn\r", "j2l", ":bn\r", "A!", ESC, probe("InspectBuffers")],
    "buffer-alias": [":e link.txt\r", probe("InspectBuffers")],
    "split": [":vs topics/notes.txt\r", "j2l", "\x17w", probe("InspectBuffers")],
    "empty": [":enew\r", "i!", ESC, probe("InspectBuffers")],
    "clear": ["/origin\r", probe("Clear")],
    "definition": [probe("Definition"), ESC],
    "hover": [probe("Hover"), ESC],
    "diagnostics": [probe("Diagnostics"), ESC],
    "refresh": [probe("RefreshDiagnostics"), ESC],
    "ex-file": [":FilePicker\r", ESC],
    "ex-find": [":find notes\r", ESC],
}


def prepare(root, cfg):
    for name, text in FILES.items():
        path = root / name
        path.parent.mkdir(exist_ok=True)
        path.write_text(text)
    (root / "link.txt").symlink_to("src/sample.rs")


def run(exe, reference, home, case):
    options = ["editing_model=helix"] if case.startswith("helix") else []
    views, storage = [], []
    with with_plugin(exe, reference, home, PLUGIN, options=options, name="main.txt",
                     content=FILES["main.txt"], setup=prepare, files=LAUNCH) as (ed, read):
        ed.resize(120, 26)
        settle(ed, 0.18)
        for step in CASES[case]:
            ed.send(step, frame=False)
            if step in (probe("PickFiles"), "\x10"):
                ed.sees("Find Files")
            if step == probe("InspectBuffers"):
                ed.sees("stored buffer list")
                storage.append(read("rows"))
            settle(ed, 0.28 if step.startswith(":") else 0.18)
            ed.wait(lambda: "Scanning..." not in ed.screen and "Searching..." not in ed.screen)
            views.append(frame(ed))
        for name, text in FILES.items():
            assert (home / "work" / name).read_bytes() == text.encode()
        prefs = home / "config" / ("red" if reference else "red-k1") / "preferences.json"
        data = json.loads(prefs.read_bytes()) if prefs.is_file() else {}
        return views, storage, data.get("picker_history", {})


def compare(red, names, verbose):
    total = failed = checks = replies = mismatches = 0
    for name in names:
        with tempfile.TemporaryDirectory(dir="/tmp", prefix="rk-lua-nav-") as tmp:
            home = Path(tmp).resolve() / "owner"
            left, a, h = run(red, True, home, name)
            home.rename(home.with_name("rust"))
            right, b, k = run(BINARY, False, home, name)
            for i, (before, after) in enumerate(zip(left, right, strict=True)):
                total += 1
                if reason := difference(before, after):
                    print(name, i, repr(CASES[name][i]), reason)
                    failed += 1
            checks += 1
            replies += len(a)
            if (a, h) != (b, k):
                mismatches += 1
                print(name, "data", (a, h), (b, k))
            if verbose:
                for i, (before, after) in enumerate(zip(left, right, strict=True)):
                    print(name, i, "Rust", before[1:3], before[0][-1])
                    print(name, i, "K1", after[1:3], after[0][-1])
    print(f"{total-failed}/{total} Lua navigation grids, {checks-mismatches}/{checks} history and data checks, {replies} list replies.")
    if failed or mismatches:
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    parser.add_argument("--show", action="store_true")
    args = parser.parse_args()
    compare(args.red.resolve(), args.cases or CASES, args.show)
