"""Compare language requests, Helix selections and signature help through real sessions."""

import argparse
import json
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from helix_views import ESC, WIN, click, painted, pointer
from terminal_views import difference
from welcome import BINARY, first_launch

SERVER = Path(__file__).resolve().parents[1] / "helix_lsp_fixture.py"
SOURCE = "👋ab foo = foo\n  bar();\nfinal\n"
CASES = {
    "diag-list": ("diagnostics", ["4l", " d", "\x1b[B", "\r", ESC, "\x0f"]),
    "diag-list-vim": ("diagnostics", ["4l", " d", "\x1b[B", "\r", ESC, "\x0f"]),
    "diag-workspace": ("diagnostics", ["4l", " D", "miss", "\r", ESC, "\x0f"]),
    "diag-errors-vim": ("diagnostics", ["4l", " D", "\x1b[B", "\r", ESC]),
    "diag-pick": ("diagnostics", ["4l", " d", "unused", "\r", ESC, "\x0f"]),
    "diag-filter": ("diagnostics", ["4l", " d", "rust", "\x7f", "\x7f", "\x7f", "\x7f", "local", "\r", ESC]),
    "diag-nav": ("diagnostics", ["4l", "]d", "]d", "]d", "[d", "[d", "[d", "\x0f"]),
    "diag-nav-vim": ("diagnostics", ["4l", "]d", "]d", "]d", "[d", "[d", "[d", "\x0f"]),
    "diag-edges": ("diagnostics", ["4l", "[D", "]D", "[D", "\x0f", "\t"]),
    "diag-none": ("disabled", ["4l", " d", ESC, " D", ESC, "]d", "[d"]),
    "diag-none-vim": ("disabled", ["4l", " d", ESC, " D", ESC, "D", ESC, "]d", "[d"]),
    "diag-line-vim": ("diagnostics", ["4l", "D", "j", "g", ESC, "j", "D", ESC]),
    "diag-more-vim": ("diagnostics", ["4l", "j", "D", ESC, "j", "D", ESC]),
    "diag-rich-vim": ("many-notes", ["4l", "D", "j", ESC, "]d", "D", ESC]),
    "diag-rich": ("many-notes", ["4l", " d", "\x1b[B", "\x1b[B", "\x1b[B", "\x1b[B", ESC]),
    "diag-wide": ("diagnostics", ["4l", " d", "\x1b[B", "\x1b[B", "\r", "\x0f"]),
    "diag-narrow": ("diagnostics", ["4l", " d", "\x1b[B", "\x1b[B", "\r", "\x0f"]),
    "diag-light": ("diagnostics", ["4l", " d", "\x1b[B", ESC, "]d", "[d"]),
    "diag-unsaved": ("diagnostics", ["4l", "j", "iZ", ESC, " d", ESC, "u"]),
    "diag-unopened": ("unopened", ["4l", " d", "oth", ESC, " D", ESC]),
    "diag-unopened-vim": ("unopened", ["4l", " d", "oth", "\r", "x", "write", "u", "write"]),
    "diag-erase-vim": ("diagnostics", ["4l", " D", "\r", "x", "write", "u", "write"]),
    "action-visual": ("ready", ["4l", "vll", " a", "\r", ESC, "write", "u", "write"]),
    "action-preferred": ("preferred", ["4l", " a", "\x1b[B", "\r", "write", "u", "write"]),
    "action-hidden": ("unavailable", ["4l", " a", ESC, "u"]),
    "action-empty": ("empty", ["4l", " a", ESC]),
    "action-no-server": ("unsupported", ["4l", " a", ESC]),
    "action-filter": ("ready", ["4l", " a", "alt", "\r", "write", "u", "write"]),
    "action-restore": ("ready", ["4l", " a", "zz", "\x7f", "\x7f", "\x1b[B", "\r", ESC, "u"]),
    "action-command": ("command", ["4l", " a", "\r", ESC, "u"]),
    "action-both": ("edit-command", ["4l", " a", "\r", "write", "u", "write"]),
    "action-cancel-command": ("edit-command", ["4l", " a", ESC, "u"]),
    "action-late": ("hold", ["4l", " a", ESC, "reply", "u"]),
    "action-held": ("hold", ["4l", " a", "reply", "\x1b[B", "\r", "write", "u", "write"]),
    "action-error": ("reject", ["4l", " a", ESC]),
    "action-narrow": ("ready", ["4l", " a", "\x1b[B", "\r", ESC, "u"]),
    "action-light": ("ready", ["4l", " a", "\r", ESC, "u"]),
    "action-top": ("ready", ["4l", " a", ESC]),
    "rename-nav": ("ready", ["4l", " r", "\x1b[D", "x", "\x7f", "\x01", "α", "\x05", "1", "\x17", ESC]),
    "rename-abort": ("ready", ["4l", " r", "\x7f", "\r", ESC]),
    "rename-help": ("ready", ["4l", " r", "\x1bOP", ESC, ESC]),
    "rename-narrow": ("ready", ["4l", " r", "verylongName_1234567890abcdefghijklmnop", ESC]),
    "rename-light": ("ready", ["4l", " r", "x", ESC]),
    "rename-long": ("ready", ["4l", " r", "\x1b[200~" + "veryLong" * 11 + "\nsecond\x1b[201~", "\x01", "\x05", ESC]),
    "rename-before-space": ("ready", ["4l", "h", " r", "x", ESC]),
    "rename-empty": ("ready", ["4l", " r", "\r", ESC]),
    "rename-no-server": ("unsupported", ["4l", " r", "abc", "\r", ESC]),
    "rename-error": ("reject", ["4l", " r", "xx", "\r", ESC]),
    "format-no-server": ("unsupported", ["4l", " =", ESC]),
    "format-error": ("reject", ["4l", " =", ESC]),
    "lsp-commands": (
        "ready",
        [
            f":{cmd}\r"
            for cmd in (
                "rename x",
                "Rename x",
                "CodeAction",
                "format",
                "Format",
                "references",
                "symbols",
                "diagnostics",
                "Diagnostics",
                "LspInfo",
                "LspStart",
                "LspStop",
                "LspRestart",
                "lsp-restart",
            )
        ],
    ),
    "hover-action": ("hover-links", ["4l", " k", "K", "\r", "\x0f"]),
    "hover-number": ("hover-links", ["4l", " k", "1", "\x0f"]),
    "hover-shortcuts": ("ready", ["4l", " k", "\x1bOP", ESC, ESC]),
    "hover-type-shortcuts": ("hover-types", ["4l", " k", "K", "\x1bOP", ESC, ESC]),
    "hover-click": ("hover-types", ["4l", " k", "K", click(13, 4), "\r", ESC]),
    "hover-outside": ("ready", ["4l", " k", click(2, 8), "l"]),
    "hover-wheel": ("hover-scroll", ["4l", " k", pointer(12, 5, 65), pointer(12, 5, 64), ESC]),
    "hover": ("ready", ["4l", " k", ESC]),
    "hover-vim": ("ready", ["4l", "K", ESC]),
    "hover-pass": ("ready", ["4l", " k", "l", " k", "j", " k", "q", ESC]),
    "hover-target": ("ready", ["4l", " k", "K", "\r", "\x0f"]),
    "hover-list-vim": ("hover-list", ["4l", "K", ESC]),
    "hover-target-vim": ("ready", ["4l", "K", "K", "\r", "iX", ESC, "write", "u", "write", "\x0f"]),
    "hover-erase-vim": ("ready", ["5l", "K", "K", "\r", "x", "write", "u", "write"]),
    "hover-same-row-vim": ("hover-types", ["4l", "K", "K", "j", "\r", "x", "write", "u", "write"]),
    "hover-types": ("hover-types", ["4l", " k", "\t", "j", "k", "\t", "\r", ESC]),
    "hover-no-types": ("hover-no-types", ["4l", " k", "K", "j", ESC]),
    "hover-scroll": ("hover-scroll", ["4l", " k", "K", "\x04", "G", "g", "\x15", ESC]),
    "hover-plain": ("hover-plain", ["4l", " k", ESC]),
    "hover-legacy": ("hover-legacy", ["4l", " k", ESC]),
    "hover-code": ("hover-code", ["4l", " k", ESC]),
    "hover-wrap": ("hover-wrap", ["4l", " k", ESC]),
    "hover-light": ("ready", ["4l", " k", "K", ESC]),
    "hover-narrow": ("ready", ["4l", " k", ESC]),
    "hover-split": ("ready", ["4l", WIN + "v", " k", ESC]),
    "hover-blank": ("hover-blank", ["4l", " k", ESC]),
    "hover-unsupported": ("unsupported", ["4l", " k", ESC]),
    "hover-disabled": ("disabled", ["4l", " k", ESC]),
    "hover-late": ("hold", ["4l", " k", "l", "reply"]),
    "hover-early-focus": ("hold", ["4l", " k", "K", "reply", ESC]),
    "hover-early-focus-vim": ("hold", ["4l", "K", "K", "reply", ESC]),
    "hover-repeated": ("hold", ["4l", " k", " k", "reply", ESC]),
    "hover-late-types": ("hold-types", ["4l", " k", "K", ESC, "reply"]),
    "highlights": ("ready", ["10l", " h", "cBOX", ESC, "write", "u", "write"]),
    "first": ("ready", ["4l", " h", "y", "p", "u"]),
    "format": ("ready", ["4l", "vll", "=", ESC, "write", "u", "write", "U"]),
    "reverse": ("ready", ["6l", "vhh", "=", ESC, "u"]),
    "multiple": ("ready", ["%sfoo\r", "="]),
    "empty": ("empty", ["4l", " h", "vll", "="]),
    "refused": ("reject", ["4l", " h", "="]),
    "disabled": ("disabled", [" h", "=", "gd", "gr", "gi", "gD", "gy"]),
    "unsupported": ("unsupported", ["4l", " h", "=", "gd", "gr", "gi", "gD", "gy"]),
    "moved": ("hold", ["4l", " h", "l", "h", "reply", "u"]),
    "edited": ("hold", ["4l", "=", "rZ", "reply", "u"]),
    "reused": ("hold", ["4l", WIN + "v", " h", WIN + "q", WIN + "v", "reply"]),
    "selection": ("hold", ["4l", "vll", "=", ";", "reply"]),
    "failed-navigation": ("reject", ["4l", "gd", "gi", "gr", "l", "h", "gD"]),
    "no-result": ("empty", ["4l", "gd", "gi", "gr"]),
    "navigate-after-undo": ("hold", ["4l", "gi", "rX", "u", "reply", "\x0f"]),
    "navigate-after-move": ("hold", ["4l", "gd", "l", "h", "reply", "\x0f"]),
    "navigate-after-split": ("hold", ["4l", WIN + "v", "gy", WIN + "q", WIN + "v", "reply"]),
    "navigate-cancel": ("many", ["4l", "gi", ESC, "\x0f"]),
    "many-references": ("many", ["4l", "gr", "\x0f", "\t"]),
    "choices": ("many", ["4l", "gd", "\x1b[B", "\r", "\x0f", "\t"]),
}
for suffix, fmt, redo in (("", " =", "U"), ("-vim", " f", "\x12")):
    action = " ." if suffix else " a"
    CASES["action" + suffix] = "ready", ["4l", action, "\x1b[B", "\r", "write", "u", "write"]
    CASES["action-one" + suffix] = "single", ["4l", action, "\r", "write", "u", "write"]
    CASES["action-notes" + suffix] = "diagnostics", ["4l", action, "\x1b[B", "\r", "write", "u", "write"]
    CASES["rename" + suffix] = "ready", ["4l", " r", "t", "wo", "\r", "write", "u", "write", redo]
    CASES["rename-grow" + suffix] = "ready", ["4l", " r", "longer", "\r", "write", "u", "write", redo]
    CASES["rename-paste" + suffix] = "ready", ["4l", " r", "\x1b[200~new👋名\nnext\x1b[201~", "\r", "write", "u", "write"]
    CASES["rename-repeat" + suffix] = "ready", ["4l", " r", "x", ESC, " r", "y", "\r", "write", "u", "write"]
    CASES["format-doc" + suffix] = "ready", ["4l", fmt, "write", "u", "write", redo]
    CASES["format-grow" + suffix] = "growth", ["4l", fmt, "write", "u", "write", redo]
    CASES["format-mid" + suffix] = "ready", ["4l", "l", fmt, "write", "u", "write", redo]
    CASES["format-held" + suffix] = "hold", ["4l", fmt, "l", "reply", "u"]

for variant in ("light", "wide", "top"):
    CASES["choices-" + variant] = CASES["choices"]
for variant in ("light", "ascii", "unicode", "none", "plain"):
    CASES["diag-rich-" + variant] = CASES["diag-rich"]
CASES["action-restore-top"] = CASES["action-restore"]
for command in ("gd", "gD", "gi", "gy", "gr"):
    CASES[command] = "ready", ["4l", command, "\x0f", "\t"]


ALT_K = ESC + "k"
CTRL_K = "\x0b"
SIGNATURE = {
    "nested": ("nested", ["j5li", "(", "inner(", "12", ")", ", 34", ")", ESC]),
    "nested-vim": ("nested", ["j5li", "(", "inner(", "12", ")", ", 34", ")", ESC]),
    "reenter": ("hold", ["i", ALT_K, ESC, "i", "reply", ESC]),
    "eol": ("ready", ["jA", ALT_K, ESC]),
    "right": ("ready", ["j5li", ALT_K, "\x1b[C", "\x1b[D", ESC]),
    "manual": ("ready", ["i", ALT_K, ESC, ESC]),
    "manual-light": ("ready", ["i", ALT_K, ESC]),
    "manual-vim": ("ready", ["i", CTRL_K, ESC]),
    "trigger": ("ready", ["j5li", "(", "x", ",", ESC, "write", "u", "write"]),
    "trigger-light": ("ready", ["j5li", "(", "x", ESC]),
    "dismiss": ("ready", ["j5li", "(", "x", ")", ESC]),
    "trigger-vim": ("ready", ["j5li", "(", "x", ",", ESC, "write", "u", "write"]),
    "off": ("ready", ["i", "(", ALT_K, ESC]),
    "disabled": ("unsupported", ["i", ALT_K, "(", ESC]),
    "no-help": ("empty", ["i", ALT_K, ESC]),
    "overloads": ("overloads", ["i", ALT_K, ALT_K, ALT_K, ",", ESC]),
    "overloads-vim": ("overloads", ["i", CTRL_K, CTRL_K, ",", ESC]),
    "no-docs": ("overloads", ["i", ALT_K, ALT_K, ESC]),
    "wide": ("wrapped", ["i", ALT_K, ESC]),
    "half-pair": ("surrogate", ["i", ALT_K, ESC]),
    "late": ("hold", ["i", ALT_K, ESC, "reply"]),
    "reverse": ("reordered", ["i", ALT_K, "x", ESC]),
}
CASES.update({f"sig-{name}": case for name, case in SIGNATURE.items()})


def records(root):
    path = root / "server.log"
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_bytes().split(b"\n")[:-1]]


def requests(root):
    return [(item["method"], item["params"]) for item in records(root)
            if "id" in item and item.get("method", "").startswith("textDocument/")]


def settle(ed, seconds=0.2):
    stop = time.monotonic() + seconds
    while time.monotonic() < stop:
        ed.pump()
    assert ed.proc.poll() is None


def trial(exe, reference, case):
    behavior, steps = CASES[case]
    signature = case.startswith("sig-")
    options = ["key_hints.enabled=false", "tabstop=6", "shiftwidth=3"]
    if not case.endswith("-vim"):
        options.append("editing_model=helix")
    if signature:
        options.append("completion.auto_trigger=false")
    if case == "sig-off":
        options.append("signature_help.auto_trigger=false")
    if case == "sig-no-docs":
        options.append("signature_help.show_documentation=false")
    if case.endswith("-light"):
        options.append("theme=red-light.json")
    if case in ("choices-top", "action-top", "action-restore-top"):
        options.append("picker.input_position=top")
    icons = case.removeprefix("diag-rich-")
    configured = icons in ("ascii", "unicode", "none", "plain")

    def prepare(root, env):
        cfg = root / ("config/red" if reference else "config/red-k1")
        cfg.mkdir(parents=True, exist_ok=True)
        value = "color=false" if icons == "plain" else f'style="{icons}"'
        (cfg / "config.toml").write_text(f"[picker.icons]\n{value}\n")

    if behavior != "disabled":
        options.extend([
            "lsp.enabled=true", f"lsp.servers.rust.command={json.dumps(sys.executable)}",
            f"lsp.servers.rust.args={json.dumps([str(SERVER), behavior])}",
        ])
    content = "name foo\n  bar();\nfinal\n" if case == "hover-erase-vim" else SOURCE
    with first_launch(exe, reference, content=content, options=options, name="sample.rs",
                      prepare=prepare if configured else None, expect_welcome=not configured) as (ed, folder):
        root = folder.parents[1]
        source = root / "sample.rs"
        written = root / "other.rs" if case == "diag-unopened-vim" else source
        if case in ("hover-narrow", "rename-narrow", "action-narrow", "diag-narrow"):
            ed.resize(31, 10)
        if case == "diag-wide":
            ed.resize(137, 31)
        if case == "choices-wide":
            ed.resize(130, 32)
        if configured:
            ed.sees("bar();")
        else:
            ed.send("q")
        if behavior != "disabled":
            ed.wait((root / "opened").exists)
        settle(ed)
        frames, saved = [], []
        for step in steps:
            if step == "reply":
                assert requests(root), case
                (root / "release").touch()
                ed.wait((root / "sent").exists)
                settle(ed, 0.45)
            elif step == "write":
                ed.send(":w!\r", frame=False)
                ed.sees("written")
                saved.append(written.read_bytes())
            else:
                ed.send(step, frame=False)
                if behavior in ("hold", "reordered") and step in (" h", "=", "gd", "gi", "gy", ALT_K, " =", " f"):
                    ed.wait(lambda: bool(requests(root)))
                if case.startswith("hover-") and step in (" k", "K") and behavior in ("hold", "hold-types"):
                    if behavior == "hold" or step == "K":
                        ed.wait((root / "blocked").exists)
                request = step in (" a", " .", " =", " f", "\r", " k", "K", "\t", " h", "=", "gd", "gi", "gy", "gr", "gD") or signature and step not in (ESC, "i")
                if behavior == "hold" and step == " a":
                    # Capture the same spinner phase while the response is gated.
                    ed.wait((root / "blocked").exists)
                    ed.wait(lambda: "⠹ Loading actions..." in ed.screen)
                else:
                    settle(ed, 0.4 if request else 0.15)
            lines, cursor, native, styles = painted(ed)
            lines[-1] = lines[-1].replace(str(written), "<file>")
            if case.startswith("hover"):
                lines = [line.replace(root.name, "<session>") for line in lines]
            frames.append((step, (lines, cursor, native, styles)))
        actual = requests(root)
        for _, params in actual:
            assert params["textDocument"]["uri"] == source.as_uri()
            params["textDocument"]["uri"] = "<source>"
        silent = case in {"multiple", "lsp-commands", "rename-nav", "rename-abort", "rename-help",
                          "rename-narrow", "rename-light", "rename-long", "rename-before-space"}
        assert bool(actual) == (behavior not in ("disabled", "unsupported") and not silent and not case.startswith("diag-")), case
        if case.startswith("action"):
            commands = [("workspace/executeCommand", msg["params"]) for msg in records(root)
                        if msg.get("method") == "workspace/executeCommand"]
            if case in ("action-command", "action-both"):
                assert commands == [("workspace/executeCommand", {
                    "arguments": [{"value": "hello"}], "command": "local.fixture",
                })], commands
            else:
                assert not commands, (case, commands)
            actual.extend(commands)
        if signature:
            assert all(method == "textDocument/signatureHelp" for method, _ in actual), (case, actual)
        if saved:
            if case == "diag-unopened-vim":
                assert saved == [b"fn ain() {}\n", b"fn main() {}\n"]
                assert source.read_bytes() == content.encode()
            else:
                assert saved[-1] == content.encode()
            assert saved[0] != saved[-1]
            if case.startswith("rename-paste"):
                assert saved[0] == content.replace("foo", "new👋名").encode()
            if case in ("hover-erase-vim", "diag-erase-vim"):
                assert saved[0] == content.replace("bar()", "ar()").encode()
            if case == "hover-target-vim":
                assert saved[0] == content.replace("bar()", "Xbar()").encode()
            if case == "hover-same-row-vim":
                assert saved[0] == content.replace("= foo", "= oo").encode()
        return frames, saved, actual


# https://github.com/codersauce/red/issues/535
# Rust paints the old Vim goal column until the next movement. Check the
# exact two cells that switch styles, then compare the actual edits too.
LOCATION_CURSOR = {
    "diag-unopened-vim": ((5, 1), (8, 1), 4, 7),
    "diag-errors-vim": ((10, 2), (7, 2), 9, 6),
    "diag-erase-vim": ((10, 2), (7, 2), 9, 6),
    "hover-list-vim": ("hover-list", ["4l", "K", ESC]),
    "hover-target-vim": ((10, 2), (7, 2), 9, 6),
    "hover-erase-vim": ((10, 2), (7, 2), 9, 6),
    "hover-same-row-vim": ((10, 1), (16, 1), 8, 14),
}


def check_hover_cursor(case, old, new):
    previous, target, old_cell, new_cell = LOCATION_CURSOR[case]
    assert old[0] == new[0] and old[1:3] == (previous, None) and new[1:3] == (target, None)
    changes = {(y, x): (a, b) for (y, x, a), (v, u, b) in zip(old[3], new[3], strict=True)
               if a != b or (y, x) != (v, u)}
    row = target[1]
    assert set(changes) == {(row, old_cell), (row, new_cell)}, changes
    caret = b"", b"16;16;20", b"229;72;77"
    assert changes[row, old_cell][0] == changes[row, new_cell][1] == caret
    expected = "m" if case == "diag-unopened-vim" else "f" if row == 1 else "b"
    assert old[0][row - 1][new_cell] == expected


def compare(red, cases):
    count = failed = writes = protocol = corrected = 0
    for case in cases:
        expected, old, requested = trial(red, True, case)
        actual, new, sent = trial(BINARY, False, case)
        assert old == new, (case, old, new)
        assert requested == sent, (case, requested, sent)
        writes += len(old)
        protocol += len(requested)
        for (key, a), (_, b) in zip(expected, actual, strict=True):
            if case in LOCATION_CURSOR and key == "\r":
                check_hover_cursor(case, a, b)
                corrected += 1
                continue
            count += 1
            if diff := difference(a, b):
                failed += 1
                print(f"{case} {key!r} {diff}")
    print(f"{count-failed}/{count} language-server screens, {protocol} requests and {writes} saves matched.")
    if corrected:
        print(f"Verified {corrected} intentional Vim cursor correction{'s' if corrected > 1 else ''} separately (#535).")
    return failed == 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    args = parser.parse_args()
    if not compare(args.red.resolve(), args.cases or CASES):
        raise SystemExit(1)
