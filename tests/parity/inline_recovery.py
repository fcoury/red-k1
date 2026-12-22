"""Compare real --resume and --import-red inline histories in isolated tmux sessions."""

import argparse
import hashlib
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

EXPORT = [":InlineHistoryExport log.json", "Enter"]
CASES = {
    "answers": [
        " H", "l", "j", "j", "v", "v", "v", "v", "v", "k", "d", "D", "n",
        "w", "/color", "Escape", "q",
    ],
    "edit": [" H", "v", "v", "v", "v", "q", "u", " H", "q"],
    "pin": [" H", "p", " H", "d", "p", " H", "q", "u", " H", "s", " H", "q"],
    "comment": [" H", "q", " x", " H", "p", " v", "Escape", " H", "d", "q", " H", "s"],
}
DIALOGS = {"answers": 16, "edit": 6, "pin": 6, "comment": 5}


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


def with_comment(root):
    data = snapshot(root)
    history = data["inline_history"]
    turn = history["conversations"][1]["turns"][1]
    key = hashlib.sha256(b"red").hexdigest()
    history["sources"][key] = "red"
    turn["comment_source_ids"] = [key]
    turn["comment_locations"] = [turn["location"]]
    turn["result"]["comments"] = [dict(start_line=1, end_line=1, message="Consider blue instead")]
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


def visible_cells(raw, root):
    """Keep styles up to the last visible character, including card padding."""
    rows = []
    for text, styles in tmux_rows(raw):
        # Keep display columns intact. The fixture does not use wide glyphs.
        text = text.rstrip().replace(str(root), "#" * len(str(root)))
        assert len(styles) >= len(text)
        cells = []
        for ch, style in zip(text, styles):
            # tmux may reset only the foreground on an unmarked space.
            # Its background and any emphasis are still visible.
            if ch == " " and 4 not in dict(style):
                style = tuple(part for part in style if part[0] != 38)
            cells.append(style)
        if text.startswith("╭ Inline history"):
            assert text.endswith("╮") and all(48 in dict(cell) for cell in cells)
        rows.append((text, cells))
    return rows


def run(exe, reference, name):
    live = name in ("edit", "pin")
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
        original = recorded(root) if live else with_comment(root) if name == "comment" else snapshot(root)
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

        screens, captures = [], []
        try:
            tmux("new-session", "-d", "-x", "96", "-y", "26", "-s", "history", *command)
            until = time.monotonic() + 10
            while "NORMAL" not in pane():
                if time.monotonic() >= until:
                    raise AssertionError(pane())
                time.sleep(0.05)
            for key in [*CASES[name], *EXPORT]:
                flags = [] if key in ("Escape", "Enter") else ["-l", "--"]
                tmux("send-keys", "-t", "history:0", *flags, key)
                time.sleep(0.15)
                captured = visible_cells(tmux("capture-pane", "-t", "history:0", "-p", "-e"), root)
                captures.append(captured)
                screens.append("\n".join(row for row, _ in captured))
            report = json.loads((root / "log.json").read_text())
            groups = report["conversations"]
            if live:
                assert "Applied" in screens[0], screens[0]
                assert any("✓ Undone" in screen for screen in screens)
                if name == "pin":
                    assert "[resolved]" in screens[3] and "change summary restored" in screens[4]
                    assert groups[0]["resolved"] is False
                    assert groups[0]["visible_request"] == groups[0]["turns"][0]["request_id"]
                    assert groups[0]["turns"][0]["change_summary"]["hidden"] is False
                target = groups[0]["turns"][0]
                applied = original["inline_history"]["conversations"][0]["turns"][0]
                for key in ("transaction_id", "request_id", "session_id"):
                    assert target[key] == applied[key], key
                assert target["disposition"] == "undone"
                assert target["before"] == "red" and target["result"]["replacement"] == "Edited"
                assert (root / "provider.events").read_bytes() == events
            elif name == "comment":
                assert "Consider blue instead" in screens[1] and "Consider blue instead" not in screens[2]
                assert "showing 1/1 retained annotation(s)" in screens[4]
                assert "You: Give an example" in screens[5]
                assert "Consider blue instead" not in screens[9]
                assert groups[1]["resolved"] is False and groups[1]["visible_request"] == "id-2"
                assert not groups[1]["turns"][1].get("hidden_comments")
            else:
                assert len(groups) == 2 and groups[1]["resolved"] is True
                assert [entry["request_id"] for entry in groups[1]["turns"]] == ["id-1", "id-2"]
                assert "It is a color." in screens[14]
            assert (root / "sample.txt").read_bytes() == b"red\n"
            tmux("send-keys", "-t", "history:0", ":qa!", "Enter")
            time.sleep(0.15)
        finally:
            tmux("kill-session", "-t", "history", check=False)
        assert sum("╭ Inline history" in screen for screen in screens) == DIALOGS[name]
        return captures


def compare(exe, name):
    red = run(exe, True, name)
    k1 = run(BINARY, False, name)
    for step, (old, new) in enumerate(zip(red, k1, strict=True)):
        for row, ((text, left), (other, right)) in enumerate(zip(old, new, strict=True)):
            assert text == other, (name, step, row, text, other)
            for col, (a, b) in enumerate(zip(left, right, strict=True)):
                assert a == b, (name, step, row, col, text, a, b)
    print(f"{name}: {len(red)} restored screens matched with {DIALOGS[name]} styled history dialogs.")
    return len(red)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    args = parser.parse_args()
    if not shutil.which("tmux"):
        parser.error("Install tmux to compare the two terminal renderers")
    total = sum(compare(args.red.resolve(), name) for name in args.cases or CASES)
    print(f"{total} restored inline history screens and conversation exports checked.")
