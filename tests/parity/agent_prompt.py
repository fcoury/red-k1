"""Compare the regular terminal Agent composer with all providers offline."""

import argparse
from contextlib import contextmanager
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

SPECIAL = {
    "Enter", "Escape", "C-c", "C-s", "C-j", "C-w", "C-u", "C-a", "C-e", "C-z",
    "C-r", "C-p", "C-n", "F1", "BSpace", "Left", "Right", "Up", "Down",
    "Home", "End", "Tab", "DC", "M-m", "M-n", "M-c", "M-s", "M-w", "M-f", "M-p", "BTab",
}
CASES = [
    ("typed-undo", [" A", "x", "y", "C-z", "C-r", "Escape", "A", "ab", "Escape", "u", "C-c"]),
    ("leader", [" A", "type here", "C-s", "Escape", "i", "α", "Escape", "Escape"]),
    ("empty", [":AgentPrompt", "Enter", "Enter", " ", "Enter", "C-c"]),
    ("words", [":AgentPrompt", "Enter", "one two", "C-w", "three", "C-a", "1", "C-e",
               "2", "Escape", "b", "dw", "u", "C-r", "C-c"]),
    ("lines", [":AgentPrompt", "Enter", "first", "C-j", "second", "C-j", "東京é",
               "Up", "Down", "Escape", "k", "0", "w", "C-c"]),
    ("wrap", [":AgentPrompt", "Enter", (64, 20), "red green blue " * 6,
              "Left", "Up", (42, 12), (120, 40), "C-c"]),
    ("help", [" A", "draft", "F1", "F1", "Escape", "F1", "F1", "Escape"]),
    ("delete", [" A", "hello world", "Escape", "0", "w", "D", "u", "U", "C-c"]),
    ("cancel", [":Agent", "Enter", "draft", "Escape", "Escape", ":AgentPrompt", "Enter", "C-c"]),
]


@contextmanager
def terminal(exe, reference, *, setup=None, workspace=None):
    with tempfile.TemporaryDirectory(prefix="rk-chat-", dir="/tmp") as tmp:
        root = Path(tmp).resolve()
        if workspace:
            root = root / workspace
            root.mkdir()
        cfg = root / ("config/red" if reference else "config/red-k1")
        cfg.mkdir(parents=True, mode=0o700)
        helper = root / "codex"
        helper.write_text("#!/bin/sh\ntouch unexpected\nexit 1\n")
        helper.chmod(0o700)
        config = CONFIG.replace('"agent", ', "").replace("disable_ai = true", "disable_ai = false")
        config += f'\n[agent]\ncommand={json.dumps(str(helper))}\nbackend="codex"\n'
        (cfg / "config.toml").write_text(config)
        (cfg / "preferences.json").write_text(json.dumps({
            "welcome_completed": True, "last_seen_version": "99.0.0", "copilot_setup_hint_seen": True,
        }))
        env = dict(
            HOME=str(root), PATH=f"{root}:/usr/bin:/bin", TERM="xterm-256color",
            COLORTERM="truecolor", SHELL="/bin/sh", LC_ALL="en_US.UTF-8",
            XDG_CONFIG_HOME=str(root / "config"), XDG_STATE_HOME=str(root / "state"),
            XDG_DATA_HOME=str(root / "data"), XDG_CACHE_HOME=str(root / "cache"),
        )
        source = root / "demo.txt"
        initial = b"first\nsecond\nthird\n"
        source.write_bytes(initial)
        if setup:
            setup(root, helper, cfg)

        def tmux(*args, check=True):
            return subprocess.run(
                [shutil.which("tmux"), "-S", root / "socket", "-f", "/dev/null", *args],
                env=env, cwd=root, capture_output=True, text=True, check=check, timeout=12,
            ).stdout

        def view():
            text = tmux("capture-pane", "-p", "-t", "prompt:0").replace(str(root), "$PROJECT")
            coords = tmux("display-message", "-p", "-t", "prompt:0", "#{cursor_flag}:#{cursor_x},#{cursor_y}")
            return text.splitlines(), (coords.strip() if coords.startswith("1:") else "hidden")

        def send(key):
            if isinstance(key, tuple):
                tmux("resize-window", "-t", "prompt:0", "-x", str(key[0]), "-y", str(key[1]))
            else:
                literal = [] if key in SPECIAL else ["-l", "--"]
                tmux("send-keys", "-t", "prompt:0", *literal, key)

        pid = None
        try:
            tmux("new-session", "-d", "-x", "96", "-y", "26", "-s", "prompt", exe, "demo.txt")
            pid = int(tmux("display-message", "-p", "-t", "prompt:0", "#{pane_pid}"))
            until = time.monotonic() + 12
            while "NORMAL" not in "\n".join(view()[0]):
                if time.monotonic() >= until:
                    raise AssertionError(view())
                time.sleep(0.05)
            yield root, view, send, tmux
        finally:
            tmux("kill-session", "-t", "prompt", check=False)
            # The session can disappear while the editor is still writing
            # its final checkpoint. Keep the temporary home until it exits.
            if pid is not None:
                until = time.monotonic() + 6
                while True:
                    try:
                        os.kill(pid, 0)
                    except ProcessLookupError:
                        break
                    if time.monotonic() >= until:
                        raise AssertionError(f"Editor in the test pane did not exit ({pid})")
                    time.sleep(0.02)
        assert source.read_bytes() == initial
        assert not (root / "unexpected").exists(), "A draft started a provider process"


def run(exe, reference, steps):
    frames = []
    with terminal(exe, reference) as (_, view, send, _):
        for step in steps:
            send(step)
            time.sleep(0.20)
            frames.append(view())
    return frames


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    args = parser.parse_args()
    if not shutil.which("tmux"):
        parser.error("Install tmux to compare the interactive terminal editors")
    passed = total = 0
    for case, steps in CASES:
        if args.cases and case not in args.cases:
            continue
        expected = run(args.red.resolve(), True, steps)
        actual = run(BINARY, False, steps)
        for n, (old, new) in enumerate(zip(expected, actual, strict=True)):
            total += 1
            if old == new:
                passed += 1
                continue
            print(f"{case} {n} {steps[n]!r} cursor {old[1]} vs {new[1]}")
            for y, (a, b) in enumerate(zip(old[0], new[0])):
                if a != b:
                    print(f"  {y} Red {a!r}\n  {y} K1  {b!r}")
                    break
    print(f"{passed}/{total} Agent draft frames matched.")
    if not total or passed != total:
        raise SystemExit(1)
