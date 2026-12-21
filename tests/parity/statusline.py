"""Compare every status-line glyph, foreground, background and text attribute."""

import argparse
from dataclasses import dataclass
import json
import subprocess
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import diagnostics
from terminal_views import STYLE, capture
from welcome import BINARY, first_launch

ESC = "\x1b"
MOTION = ("l", "j", "i!", ESC, "u")
LIGHT = "theme=red-light.json"


def layout(left, right):
    return (f"statusline.left={json.dumps(left.split())}", f"statusline.right={json.dumps(right.split())}")


@dataclass(frozen=True)
class Case:
    options: tuple = ()
    steps: tuple = MOTION
    name: str = "sample.rs"
    content: str = "fn main() {\n    let n = 42;\n    let a = n;\n}\n"
    notes: bool = False
    project: bool = False
    readonly: bool = False


SYMBOLS = layout("mode current_symbol", "position")
CASES = {
    "translucent": Case(("theme=synthwave-84.json",), ("l", (45, 13)), notes=True),
    "tint-error": Case(
        ("theme=community-material-theme.json", *layout("diagnostics mode", "syntax position")), ("l",), notes=True
    ),
    "tint-warning": Case(("theme=nightfox.json", *layout("position mode diagnostics", "syntax")), ("l",), notes=True),
    "shell-permissions": Case(layout("mode read_only filename", "position"), ("j", "l"), readonly=True),
    "readonly": Case(
        ("statusline.icons.style=ascii", *layout("filename", "position read_only")), ("j",), readonly=True
    ),
    "index": Case(
        layout("buffer_index window_index relative_path", "position file_size"),
        ("l", "i雪", ESC, "u", ":vsplit\r", "\x17w"),
    ),
    "saved-size": Case(
        layout("mode file_size", "indentation encoding line_endings"),
        ("l", "i!", ESC, "u"),
        content="abc def\r\nnext\r\n",
    ),
    "size-kib": Case(layout("filename file_size", ""), ("l", "x", "u"), content="a" * 1279 + "\n"),
    "tabs": Case(("expandtab=false", "tabstop=6", *layout("mode indentation", "line_endings encoding")), ("l", "j")),
    "lsp": Case(layout("filename lsp_status formatter", "position"), ("l", "j"), notes=True),
    "symbols-rs": Case(
        SYMBOLS,
        ("l", "j", "j", "j", "j", "j", "j"),
        content="pub struct A;\nimpl A {\n pub async fn go() {}\n}\n\nconst fn bye() {}\ntrait B {}\n",
    ),
    "symbols-md": Case(
        SYMBOLS, ("l", "j", "j", "j", "j"), "note.md", "# Getting started\nbody\n## Test 雪\nok\n### Detail\n"
    ),
    "symbols-js": Case(
        SYMBOLS,
        ("l", "j", "j", "j", "j"),
        "app.js",
        "const arrow = () => 1;\nexport function render() {}\n\nclass Panel {}\nlet view = function() {}\n",
    ),
    "symbols-window": Case(SYMBOLS, ("l", "200G", "j", "k"), content="fn distant() {}\n" + "row\n" * 202),
    "git": Case(layout("mode git_branch git_changes filename", "position"), ("l", "j"), project=True),
    "workspace": Case(layout("workspace relative_path", "git_changes git_branch"), ("l", "j"), project=True),
    "custom-icons": Case(
        ("statusline.icons.style=ascii", *layout("mode git_branch git_changes filename", "position syntax file_size")),
        ("l", "j"),
        project=True,
    ),
    "vim": Case(steps=("l", "j", "vll", ESC, "Vj", ESC, "i!", ESC, "u", ":", ESC, "/", ESC)),
    "helix": Case(("editing_model=helix",), ("l", "vj", ESC, "i!", ESC, "u", "x", "C", ESC)),
    "light": Case((LIGHT,)),
    "width": Case(
        steps=((58, 17), (39, 13), (27, 10), (21, 10), (16, 10), (9, 8), (96, 26)), name="long-雪-grapheme-name.rs"
    ),
    "hidden-left": Case(layout("git_branch filename position", ""), ("j", (19, 10))),
    "hidden-right": Case(layout("", "recording mode modified syntax filename"), ("l", "i!", ESC, (23, 10))),
    "outer": Case(layout("filename", "mode"), ("l", (17, 9), (54, 14))),
    "both": Case(layout("mode position filename", "syntax filename position"), ("l", (38, 13), (26, 11), (11, 8))),
    "inner": Case(
        layout("recording read_only filename mode", "git_changes recording position syntax"), ("j", "qa", "l", "q")
    ),
    "empty": Case(layout("", ""), ("j", "l")),
    "dirty": Case(
        layout("mode modified filename", "position read_only encoding line_endings indentation"),
        ("l", "i!", ESC, "u", (50, 16)),
    ),
    "select": Case(layout("mode selection filename", "position current_symbol"), ("j", "vll", "j", ESC, "V", ESC)),
    "search": Case(
        layout("mode search_matches filename", "position recording"), ("/let", "\r", "n", "N", "qa", "j", "q")
    ),
    "two": Case(
        layout("mode buffer_index filename", "position window_index"), (":split\r", "\x17w", "\x17z", "\x17z")
    ),
    "no-colors": Case(("statusline.icons.color=false",), ("l", "j"), notes=True),
    "badges": Case(steps=("l", (41, 16), (28, 9), (23, 9), (19, 9), (14, 9), (95, 24)), notes=True),
    "light-badges": Case((LIGHT,), ("j", "l"), notes=True),
    "outer-badges": Case(layout("diagnostics mode", "filename position syntax"), ("l", (45, 13)), notes=True),
    "right-badges": Case(layout("mode filename", "position syntax diagnostics"), ("l", (45, 13)), notes=True),
}
CASES["syntax"] = Case(steps=(":syntax off\r", ":syntax rust\r", ":syntax auto\r"), name="plain.unknown")
CASES["modeline"] = Case(steps=("j", "l"), content="// vim: set ft=typescriptreact :\nnext\n", name="plain.unknown")
for file in (
    "demo.k1",
    "demo.jsx",
    "demo.tsx",
    "f.pyw",
    "f.sh",
    "f.zsh",
    "demo.md",
    "demo.rs",
    "demo.cpp",
    "config.toml",
    "Dockerfile",
    "Makefile",
    "f.jsonc",
    "f.ini",
    "demo.txt",
    "f.mjs",
    "f.ps1",
):
    CASES[file] = Case(name=file, steps=("l",))
for style in ("ascii", "none", "unicode"):
    CASES[style] = Case((f"statusline.icons.style={style}",), ("j", (44, 14), (32, 9)), notes=True)
for theme in ("github-light-default", "tokyo-night-light", "edge", "duckbones", "nordern"):
    CASES[theme] = Case((f"theme={theme}.json",), ("j", "l"))
for name in ("README.md", "go.mod", "a.py", "a.ts", "data.json", "notes.txt", "demo.lua", "plain.unknown"):
    CASES[name] = Case(name=name, steps=("l", "j"))


def status(ed):
    # Keep spaces and their styles, including the unoccupied center.
    row = ed.rows - 1
    cells = [(ch, flags, fg, bg) for flags, fg, bg, run in STYLE.findall(ed.ansi_rows[row]) for ch in run.decode()]
    text = "".join(cell[0] for cell in cells)
    assert text and text.rstrip() == ed.lines[row].rstrip(), (text, ed.lines[row])
    return text, cells


def run(exe, reference, case):
    opts = ["key_hints.enabled=false", *case.options]
    if case.notes:
        args = [str(diagnostics.FIXTURE), "events", "notes.json"]
        opts += [
            "lsp.enabled=true",
            f"lsp.servers.rust.command={json.dumps(sys.executable)}",
            f"lsp.servers.rust.args={json.dumps(args)}",
        ]

    def prepare(root, env):
        if case.readonly:
            (root / case.name).chmod(0o444)
        if case.notes:
            diagnostics.prepare(root, env)
        if case.project:
            subprocess.run(["git", "init", "-q", "-b", "topic/status"], cwd=root, env=env, check=True)
            (root / ".git/info/exclude").write_text("/*\n!/" + case.name + "\n")
            subprocess.run(["git", "add", case.name], cwd=root, env=env, check=True)

    with first_launch(
        exe,
        reference,
        options=opts,
        name=case.name,
        content=case.content,
        prepare=prepare,
    ) as (ed, _):
        if case.notes:
            events = Path(ed.env["HOME"]) / "events"
            ed.wait(lambda: events.exists() and "textDocument/didOpen" in events.read_text())
        rows = capture(ed, case.steps, status)
        if not case.project:
            return rows
        # The fixture directories have unique names of the same length.
        root = Path(ed.env["HOME"]).name
        result = []
        for line, cells in rows:
            text = line.replace(root, "#" * len(root))
            result.append((text, [(ch, *cell[1:]) for ch, cell in zip(text, cells, strict=True)]))
        return result


def compare(red, names):
    passed = total = 0
    for name in names:
        case = CASES[name]
        before = run(red, True, case)
        after = run(BINARY, False, case)
        seen = set()
        for step, (old, a), (new, b) in zip(case.steps, before, after, strict=True):
            total += 1
            if a == b:
                passed += 1
            elif old != new:
                print(f"{name} {step!r} Red {old!r}\n  K1 {new!r}")
            else:
                i = next(i for i, pair in enumerate(zip(a, b, strict=True)) if pair[0] != pair[1])
                if (a[i], b[i]) not in seen:
                    print(f"{name} {step!r} at {i} Red {a[i]} K1 {b[i]}")
                    seen.add((a[i], b[i]))
    print(f"{passed}/{total} styled status lines matched.")
    return passed == total


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*", help="Compare just these named cases.")
    parser.add_argument("--themes", nargs="*", help="Compare diagnostic badges in named themes or all bundled themes.")
    args = parser.parse_args()
    if args.themes is not None:
        folder = Path(__file__).resolve().parents[2] / "runtime/themes"
        themes = args.themes or sorted(p.stem for p in folder.glob("*.json"))
        for theme in themes:
            assert (folder / f"{theme}.json").is_file(), theme
            CASES[theme] = Case((f"theme={theme}.json",), ("l",), notes=True)
        args.cases.extend(themes)
    if not compare(args.red.resolve(), args.cases or CASES):
        raise SystemExit(1)
