"""Resume the same schema-2 NeoTree in the two standalone editors."""

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

TESTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TESTS))
from replay import CONFIG
from terminal_test import BINARY

CASES = {
    "plain": ["j", "k"],
    "hidden": ["j", "k"],
    "disabled": ["j", "k"],
    "focused": ["Tab", "j"],
    "closed": ["q"],
    "reopened": ["q", "C-e"],
    "toggled": ["C-e"],
    "scoped": [":NeoTreeDocumentDirectory", "Enter"],
    "workspace": [":NeoTreeFileWorkspace", "Enter"],
    "nested": ["Tab", "j", "k", "Escape"],
    "marked": ["j", "Tab", "Escape"],
    "filtered": ["fvisible", "Enter"],
    "filter-mark": ["fvisible", "Enter", "Tab"],
    "filter-toggle": ["fvisible", "Enter", "Tab", "C-x", "Escape"],
    "editor": ["j", "k", "C-w", "h", "j", "Escape"],
    "right": ["Tab", "j", "k", "Escape"],
    "bottom": ["k", "j", "Escape"],
    "top": ["j", "k", "Escape"],
    "scrolled": ["j", "k", "Escape"],
    "missing": ["j", "Escape"],
    "untrusted": ["j", "Escape"],
}


# These cases also pass the bytes the first editor wrote directly to
# the other binary. No schema conversion or path substitution in between.
EXCHANGE = {
    "focused": ["Tab", "Escape"],
    "nested": ["C-w", "h", "j", "Escape"],
    "marked": ["C-w", "h", "Tab", "Escape"],
    "right": ["C-w", "l", "j", "Escape"],
    "scrolled": ["C-w", "h", "k", "Escape"],
    "closed": ["j", "k"],
    "workspace": ["q"],
    "filter-mark": ["Escape"],
}


def prepare(home, case):
    root = home / "project"
    root.mkdir()
    # K1 can resume a Rust store without writing to that store.
    store = home / "config/red/sessions/detached-tree"
    store.mkdir(parents=True, mode=0o700)
    for cfg in (home / "config/red", home / "config/red-k1"):
        cfg.mkdir(parents=True, exist_ok=True)
        cfg.chmod(0o700)
        (cfg / "config.toml").write_text(CONFIG if case == "disabled" else CONFIG.replace('"neotree", ', ''))
        (cfg / "preferences.json").write_text('{"welcome_completed":true,"last_seen_version":"99.0.0"}')
    saved = json.loads((TESTS / "schema2-navigation.json").read_text().replace("/example", str(root)))
    saved["saved_at_ms"] = int(time.time() * 1000)
    doc = saved["buffers"][0]
    (root / "demo.rs").write_text(doc["contents"])
    (root / "aaa/nested").mkdir(parents=True)
    (root / "aaa/nested/visible.txt").write_text("visible\n")
    (root / "aaa/sibling.txt").write_text("next\n")
    (root / "last.md").write_text("last\n")
    pane = saved["panels"]["panels"][0]
    state = saved["plugin_extensions"]["neotree:pane_session"]
    if case == "plain":
        saved["panels"] = {"focused": None, "panels": []}
        saved["plugin_extensions"] = {}
    if case == "hidden":
        pane["visible"] = False
        saved["panels"]["focused"] = None
    if case in ("right", "top", "bottom"):
        pane.update(side=case, vertical_size=36, horizontal_size=9)
    if case == "editor":
        saved["panels"]["focused"] = None
    if case == "marked":
        state["selected"] = ["./aaa/nested", "./demo.rs"]
    if case == "scrolled":
        for i in range(50):
            (root / f"row-{i:02}.txt").touch()
        pane.update(selected_row_id="./row-34.txt", row_scroll=21)
    if case == "missing":
        pane["selected_row_id"] = "./not-here"
    if case == "untrusted":
        (home / "outside").mkdir()
        (home / "outside/do-not-list.txt").touch()
        state["expanded"].extend(["..", "./../outside", str(home / "outside")])
    source = store / "latest.json"
    source.write_text(json.dumps(saved))
    source.chmod(0o600)
    return root, source


def run(red, first_is_rust, case):
    with tempfile.TemporaryDirectory(prefix="rk-pane-", dir="/tmp") as tmp:
        home = Path(tmp).resolve()
        root, source = prepare(home, case)
        env = dict(
            HOME=str(home), PATH="/usr/bin:/bin", TERM="xterm-256color", SHELL="/bin/sh",
            LC_ALL="en_US.UTF-8", COLORTERM="truecolor", XDG_CONFIG_HOME=str(home / "config"),
            XDG_STATE_HOME=str(home / "state"), XDG_DATA_HOME=str(home / "data"),
            XDG_CACHE_HOME=str(home / "cache"),
        )

        def tmux(*args, check=True):
            return subprocess.run(
                [shutil.which("tmux"), "-S", home / "socket", "-f", "/dev/null", *args],
                cwd=root, env=env, text=True, capture_output=True, check=check, timeout=10,
            ).stdout

        def view():
            text = tmux("capture-pane", "-p", "-t", "pane:0").replace(str(root), "$PROJECT")
            assert "do-not-list.txt" not in text
            caret = tmux("display-message", "-p", "-t", "pane:0", "#{cursor_flag}:#{cursor_x},#{cursor_y}")
            return (text.splitlines(), caret.strip() if caret.startswith("1:") else "hidden")

        frames, states = [], []

        def resume(reference, steps):
            exe = red if reference else BINARY
            original = source.read_bytes()
            args = [exe, "--resume"]
            try:
                tmux("new-session", "-d", "-x", "96", "-y", "26", "-s", "pane", *args)
                end = time.monotonic() + 12
                while "NORMAL" not in "\n".join(view()[0]):
                    if time.monotonic() > end:
                        raise AssertionError(view())
                    time.sleep(0.05)
                time.sleep(0.75)
                frames.append(view())
                for key in steps:
                    tmux("send-keys", "-t", "pane:0", key)
                    # Let the prefix popup finish its delay before comparing it.
                    time.sleep(0.55 if key == "C-w" else 0.24)
                    frames.append(view())
                tmux("send-keys", "-t", "pane:0", ":qa!", "Enter")
                end = time.monotonic() + 5
                while tmux("list-sessions", check=False):
                    if time.monotonic() > end:
                        raise AssertionError(view())
                    time.sleep(0.05)
            finally:
                tmux("kill-session", "-t", "pane", check=False)
            if reference:
                output = source
            else:
                assert source.read_bytes() == original
                output, = (home / "state/red-k1/sessions").glob("editor-*/latest.json")
            assert (root / "demo.rs").read_text() == json.loads(original)["buffers"][0]["contents"]
            saved = json.loads(output.read_text().replace(str(home), "$HOME"))
            extras = saved["plugin_extensions"]
            if case != "plain":
                assert extras["custom:data"] == {"persist": [3, "雪"]}
            states.append((saved["panels"], extras["neotree:pane_session"]))
            return output

        output = resume(first_is_rust, CASES[case])
        if case in EXCHANGE:
            if not first_is_rust:
                # Rust looks in its own store. Replace the disposable copy only.
                source.write_bytes(output.read_bytes())
            resume(not first_is_rust, EXCHANGE[case])
        return frames, states


def compare(red, cases):
    count = errors = 0
    for case in cases:
        expected, control = run(red, True, case)
        actual, after = run(red, False, case)
        assert control == after, (case, control, after)
        for i, (a, b) in enumerate(zip(expected, actual, strict=True)):
            count += 1
            if a != b:
                print(case, i, a[1], b[1])
                for n, (x, y) in enumerate(zip(a[0], b[0]), 1):
                    if x != y:
                        print(n, "Rust first", repr(x), "K1 first", repr(y))
                        break
                errors += 1
    transfers = sum(2 for name in cases if name in EXCHANGE)
    print(f"Reopened {transfers} snapshots across editors.")
    print(f"{count-errors}/{count} resumed tree screens and cursors matched in {len(cases)} saved workspaces.")
    return errors == 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    args = parser.parse_args()
    if not compare(args.red.resolve(), args.cases or CASES):
        raise SystemExit(1)
