"""Compare real --resume and --import-red inline histories in isolated tmux sessions."""

import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

TESTS = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(TESTS / "parity"), str(TESTS)]
from replay import CONFIG
from terminal_test import BINARY, Editor, existing_user
from terminal_views import tmux_rows

KEYS = [
    " H", "l", "j", "j", "v", "v", "v", "v", "v", "k", "d", "D", "n",
    "w", "/color", "Escape", "q", ":InlineHistoryExport log.json", "Enter",
]


def snapshot(root):
    # An old result with a replacement and no transaction is not an applied edit.
    path = root / "sample.txt"
    path.write_text("red\n")
    area = dict(start=dict(line=0, character=0), end=dict(line=0, character=3))
    place = dict(file=str(path), range=area, start_char=0, end_char=3)

    def turn(n, prompt, answer, before="red", replacement=None):
        return dict(
            request_id=f"id-{n}", created_at_ms=1760000000000 + n,
            prompt=prompt, answer=answer, before=before,
            original_range=area, location=place, state="completed",
            result=dict(replacement=replacement, comments=[]),
        )

    def conversation(name, turns):
        return dict(id=name, cwd=str(root), file=str(path), turns=turns)

    data = json.loads((TESTS / "schema2.json").read_text())
    data["cwd"] = str(root)
    data["saved_at_ms"] = int(time.time() * 1000)
    data["buffers"][0]["path"] = str(path)
    data["window_layout"]["root"] = data["window_layout"]["root"]["left"]
    data["inline_history"] = {
        "conversations": [
            conversation("archived", [turn(0, "Review the name", "A saved reply", "old", "red")]),
            conversation("answers", [
                turn(1, "Explain this name", "It is a color. Use **red**, *green* or `blue`."),
                turn(2, "Give an example", "### Notes\n\n- A *red* coat.\n\n```rust\nfn main() {}\n```"),
            ]),
        ],
        "sources": {},
    }
    return data


def recorded(root):
    """Keep the real K1 transaction ID and dirty buffer for Red to undo."""
    provider = root / "fixture"
    shutil.copyfile(TESTS / "agent_fixture.py", provider)
    provider.chmod(0o755)
    (root / "sample.txt").write_text("red\n")
    editor = Editor(root, [
        "-c", "disable_ai=false", "-c", "agent.backend=codex", "-c", "inline_context_preview=true",
        "-c", "clipboard.enabled=false", "-c", "lsp.enabled=false",
        "-c", f"agent.command={json.dumps(str(provider))}", "sample.txt",
    ])
    try:
        editor.sees("NORMAL")
        editor.send(" ireword this\x13")
        editor.sees("PROPOSED")
        editor.send("a")
        editor.sees("Applied without saving")
        editor.send(":SessionSave inline\r")
        editor.sees("Saved workspace")
        editor.quit()
    finally:
        editor.close()
    snapshot = (root / "state/red-k1/workspace-inline.json").read_text()
    data = json.loads(snapshot)
    turn = data["inline_history"]["conversations"][0]["turns"][0]
    transaction = data["buffers"][0]["undo_history"]["nodes"][0]["transaction"]
    assert turn["transaction_id"] == transaction["id"]
    assert transaction["label"] == "inline assist"
    assert transaction["origin"] == {
        "kind": "agent", "session_id": turn["session_id"], "turn_id": turn["request_id"],
    }
    return data


def history_cells(raw, root):
    rows = []
    for text, styles in tmux_rows(raw):
        if not rows and not text.startswith("╭ Inline history"):
            continue
        assert len(styles) == len(text) and all(38 in dict(cell) and 48 in dict(cell) for cell in styles)
        # Preserve column positions while removing the per-run directory.
        rows.append((text.replace(str(root), "#" * len(str(root))), styles))
        if text.startswith("╰"):
            assert text.endswith("╯")
            return rows
    assert not rows, "History frame did not close"
    return []


def run(exe, reference, *, live=False, captures=None):
    with tempfile.TemporaryDirectory(prefix="rk-ih-", dir="/tmp") as tmp:
        root = Path(tmp).resolve()
        env = dict(
            HOME=str(root), XDG_CONFIG_HOME=str(root / "config"),
            XDG_STATE_HOME=str(root / "state"), XDG_DATA_HOME=str(root / "data"),
            XDG_CACHE_HOME=str(root / "cache"), PATH="/usr/bin:/bin", TERM="xterm-256color",
            COLORTERM="truecolor", LC_ALL="en_US.UTF-8", SHELL="/bin/sh",
        )
        config = root / ("config/red" if reference else "config/red-k1")
        folder = config / "sessions/detached-history"
        folder.mkdir(parents=True)
        config.chmod(0o700)
        folder.chmod(0o700)
        (config / "config.toml").write_text(CONFIG)
        existing_user(root)
        (config / "preferences.json").write_text(
            '{"welcome_completed":true,"last_seen_version":"99.0.0"}\n'
        )
        source = folder / "latest.json"
        original = recorded(root) if live else snapshot(root)
        source.write_text(json.dumps(original))
        events = (root / "provider.events").read_bytes() if live else None
        source.chmod(0o600)
        command = [exe, "--resume"] if reference else [exe, "--import-red", source]

        def tmux(*args, check=True):
            return subprocess.run(
                [shutil.which("tmux"), "-S", root / "socket", "-f", "/dev/null", *args],
                env=env, cwd=root, capture_output=True, text=True, check=check, timeout=10,
            ).stdout

        def pane():
            return tmux("capture-pane", "-t", "history:0", "-p").replace(str(root), "$PROJECT")

        screens = []
        try:
            tmux("new-session", "-d", "-x", "96", "-y", "26", "-s", "history", *command)
            until = time.monotonic() + 10
            while "NORMAL" not in pane():
                if time.monotonic() >= until:
                    raise AssertionError(pane())
                time.sleep(0.05)
            keys = KEYS if not live else [
                " H", "v", "v", "v", "v", "q", "u", " H", "q",
                ":InlineHistoryExport log.json", "Enter",
            ]
            for key in keys:
                flags = [] if key in ("Escape", "Enter") else ["-l", "--"]
                tmux("send-keys", "-t", "history:0", *flags, key)
                time.sleep(0.15)
                screens.append(pane().splitlines())
                if captures is not None:
                    raw = tmux("capture-pane", "-t", "history:0", "-p", "-e")
                    captures.append(history_cells(raw, root))
            report = json.loads((root / "log.json").read_text())
            groups = report["conversations"]
            if live:
                assert "Applied" in "\n".join(screens[0]), screens[0]
                assert "undone" in "\n".join(screens[7]), screens[7]
                target = groups[0]["turns"][0]
                applied = original["inline_history"]["conversations"][0]["turns"][0]
                for key in ("transaction_id", "request_id", "session_id"):
                    assert target[key] == applied[key], key
                assert target["disposition"] == "undone"
                assert target["before"] == "red" and target["result"]["replacement"] == "Edited"
                assert (root / "provider.events").read_bytes() == events
            else:
                assert len(groups) == 2 and groups[1]["resolved"] is True
                assert [entry["request_id"] for entry in groups[1]["turns"]] == ["id-1", "id-2"]
                assert "It is a color." in "\n".join(screens[14])
            assert (root / "sample.txt").read_bytes() == b"red\n"
            tmux("send-keys", "-t", "history:0", ":qa!", "Enter")
            time.sleep(0.15)
        finally:
            tmux("kill-session", "-t", "history", check=False)
        return screens


def compare_dialogs(red, k1, expected):
    assert sum(map(bool, red)) == expected
    for step, (old, new) in enumerate(zip(red, k1, strict=True)):
        for row, ((text, left), (other, right)) in enumerate(zip(old, new, strict=True)):
            assert text == other, (step, row, text, other)
            for col, (a, b) in enumerate(zip(left, right, strict=True)):
                assert a == b, (step, row, col, text, a, b)
    print(f"{expected} inline history dialogs matched including all styled cells.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    args = parser.parse_args()
    if not shutil.which("tmux"):
        parser.error("Install tmux to compare the two terminal renderers")
    red_cells, k1_cells = [], []
    expected = run(args.red.resolve(), True, captures=red_cells)
    actual = run(BINARY, False, captures=k1_cells)
    compare_dialogs(red_cells, k1_cells, 16)
    for i, (old, new) in enumerate(zip(expected, actual, strict=True)):
        for line, (left, right) in enumerate(zip(old, new, strict=True), 1):
            if left != right:
                raise AssertionError(f"Step {i} {KEYS[i]!r}, row {line}\nRed {left!r}\nK1  {right!r}")
    print(f"{len(expected)} restored inline history screens and resolved conversation exports matched.")
    run(args.red.resolve(), True, live=True)
    run(BINARY, False, live=True)
    print("Both editors reopened and undid a K1 inline transaction without contacting the provider.")
