"""Replay real symbol callbacks, breadcrumb clicks and edits in isolated editor sessions."""

import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from helix_language import records, settle
from helix_views import ESC, click
from terminal_views import difference, saved_grid
from welcome import BINARY, first_launch

SERVER = Path(__file__).resolve().parents[1] / "symbol_lsp_fixture.py"
SOURCE = "mod measure {\n    fn outer() {\n        let count = 3;\n        inner();\n    }\n    fn inner() {}\n}\n// goodbye\n"
SAVE = ":w!\r"
WALK = ["j", "j", "j", "j", "j", "j", "j", "gg"]
CASES = {
    "tree": WALK,
    "helix": WALK,
    "light": WALK,
    "flat": ["j", "j", "5G", "6G", "gg"],
    "null": ["j", "2j", "gg"],
    "empty": ["j", "2j", "gg"],
    "invalid": ["j", "2j", "gg"],
    "unsupported": ["j", "2j", "gg"],
    "wide": ["2j", (33, 13), (21, 12), (65, 22), "2j", click(18, 1)],
    "click": ["3j", click(28, 1), "j", click(38, 1), click(18, 1), "\x0f", "\x0f", "\t"],
    "utf16": ["3j", click(28, 1), "rZ", SAVE, "u", SAVE],
    "edit": ["3j", "A 1", ESC, "u", "k"],
    "split": [":vsplit\r", "3j", "\x17w", "5j", "\x17w", "\x17c"],
    "hold": ["j", "A!", ESC, "u", "reply", "gg"],
    "reordered": ["j", "A!", ESC, "u", "gg"],
}


DOCUMENT = "\x14"
WORKSPACE = " w"
NEXT = "\x0e"
BOTH = ["j", DOCUMENT, NEXT, ESC, WORKSPACE, NEXT, ESC]
PICKERS = {
    "doc": ["j", DOCUMENT, NEXT, NEXT, "\r", "\x0f", "\t"],
    "work": ["3j", WORKSPACE, NEXT, "\r", "\x0f", "\t"],
    "filter": ["j", DOCUMENT, "o", "u", "\x7f", "zz", "\x15", "count", "\r"],
    "work-filter": ["j", WORKSPACE, "n", "n", "\x17", "zz", "\x15", "Out", "\r"],
    "vert": ["j", DOCUMENT, NEXT, "\x16", "\x17w", "\x17c"],
    "horz": ["j", WORKSPACE, NEXT, "\x13", "\x17w", "\x17c"],
    "helix-doc": ["j", " s", NEXT, "\r", "\t", "\x0f"],
    "helix-work": ["j", " S", NEXT, "\r", "\t", "\x0f"],
    "light-picker": BOTH,
    "no-guides": BOTH,
    "top": [(132, 31), *BOTH],
    "narrow": [(38, 16), *BOTH],
    "thin": [(20, 9), *BOTH],
    "alias": [":symbols\r", ESC, ":outline\r", ESC, ":references\r", ESC],
    "empty-picker": ["j", DOCUMENT, ESC, WORKSPACE, ESC],
    "cmd": ["j", WORKSPACE, ESC, ":LspDocumentSymbols\r", ESC, ":LspWorkspaceSymbols\r", ESC],
    "unsupported-picker": ["j", WORKSPACE, ESC, ":LspDocumentSymbols\r", ESC],
    "work-burst": ["j", WORKSPACE+"ou", ESC],
}
CASES.update(PICKERS)


def protocol(root, extra=()):
    documents = {(root / "sample.rs").as_uri(): "<source>"}
    documents.update({(root / name).as_uri(): name for name in extra})
    steps = []
    for data in records(root):
        method = data.get("method", "")
        if method in ("initialize", "initialized", "shutdown", "exit"):
            continue
        params = data.get("params", {})
        if "textDocument" in params:
            document = params["textDocument"]
            document["uri"] = documents[document["uri"]]
        steps.append((method, params))
    return steps


def server_options(provider):
    return [
        "key_hints.enabled=false", "completion.auto_trigger=false", "lsp.enabled=true",
        f"lsp.servers.rust.command={json.dumps(sys.executable)}",
        f"lsp.servers.rust.args={json.dumps(['-B', str(SERVER), provider])}",
    ]


def requested_initial_symbols(root):
    # Both activation and editor:ready ask for the initial symbol list.
    # Attach after both requests so the first motion cannot race bar startup.
    return sum(m.get("method") == "textDocument/documentSymbol" for m in records(root)) >= 2


def run(exe, reference, case):
    provider = case.removesuffix("-picker")
    options = server_options(provider)
    if case.startswith("helix"):
        options.append("editing_model=helix")
    if case == "top":
        options.append("picker.input_position=top")
    if case == "no-guides":
        options.append("picker.tree_guides=false")
    if provider == "light":
        options.append("theme=red-light.json")
    text = SOURCE.replace("fn outer", "/*🌊*/ fn outer") if case == "utf16" else SOURCE
    with first_launch(
        exe, reference, options=options, name="sample.rs", content=text, enable_plugins=("barbecue", "indent_guides"),
        owner_ready=requested_initial_symbols if provider == "invalid" else None,
    ) as (ed, cfg):
        root = cfg.parents[1]
        source = root / "sample.rs"
        ed.send("q")
        ed.wait((root / "opened").exists)
        if provider != "unsupported":
            ed.wait((root / "sent").exists)
        frames, saves = [], []
        for step in ["", *CASES[case]]:
            if isinstance(step, tuple):
                ed.resize(*step)
            elif step == "reply":
                (root / "release").touch()
                ed.wait((root / "sent").exists)
            elif step:
                ed.send(step, frame=False)
            # Wait for the surface that will receive the next key. A
            # server's initial document outline can precede activation
            # of the plugin that owns the interactive picker.
            if step in (DOCUMENT, " s", ":LspDocumentSymbols\r"):
                if provider == "unsupported":
                    ed.sees("Document symbols unavailable")
                elif provider == "empty":
                    ed.sees("No document symbols found")
                else:
                    ed.sees("Document Sym" if case == "thin" else "Document Symbols")
            if step in (WORKSPACE, " S", ":LspWorkspaceSymbols\r"):
                if provider == "unsupported":
                    ed.sees("Workspace symbols unavailable")
                else:
                    ed.sees("Workspace Sy" if case == "thin" else "Workspace Symbols")
            if step == WORKSPACE + "ou":
                ed.sees("/ ou")
            if step == "A!" and case in ("hold", "reordered"):
                ed.wait((root / "blocked").exists)
            if step == SAVE:
                ed.saved(source)
                saves.append(source.read_bytes())
            settle(ed, 0.3 if step else 0.45)
            assert "old" not in ed.lines[1]
            frames.append(saved_grid(ed, source))
        if case == "utf16":
            assert saves == [text.replace("fn outer", "fn Zuter").encode(), text.encode()], saves
        if case == "tree":
            assert "count" in frames[2][0][0] and frames[-2][0][0].endswith("sample.rs")
        if case == "doc":
            assert "└╴" in frames[2][0][10]
            assert [f[1] for f in frames[-3:]] == [(17, 4), (5, 3), (17, 4)]
        if case in ("vert", "horz"):
            assert frames[-1][2] == (16, 19) and "/ wc" in frames[-1][0][18]
        if case == "click":
            assert [f[1] for f in frames[4:]] == [(17, 4), (9, 2), (17, 4), (5, 5), (17, 4)]
        return frames, protocol(root), saves


def compare(red, cases):
    total = failed = messages = saved = 0
    for name in cases:
        expected, requested, files = run(red, True, name)
        actual, sent, writes = run(BINARY, False, name)
        if requested != sent:
            print(f"{name} protocol differs\n  Red {requested!r}\n  K1  {sent!r}")
            failed += 1
        else:
            messages += len(sent)
        assert files == writes
        saved += len(writes)
        for i, (a, b) in enumerate(zip(expected, actual, strict=True)):
            total += 1
            if diff := difference(a, b):
                failed += 1
                print(f"{name} {i} {diff}")
    print(f"Checked {total} symbol screens, {messages} matching protocol messages and {saved} saves, {failed} differences.")
    return not failed


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    args = parser.parse_args()
    if not compare(args.red.resolve(), args.cases or CASES):
        raise SystemExit(1)
