"""Read a standalone terminal when the command cannot run through --core-session."""

import shutil
import subprocess
import time


def terminal_frames(exe, home, root, args, steps, settle=0.35):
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
        caret = tmux("display-message", "-p", "-t", "pane:0", "#{cursor_flag}:#{cursor_x},#{cursor_y}")
        return (text.splitlines(), caret.strip() if caret.startswith("1:") else "hidden")

    frames = []
    try:
        tmux("new-session", "-d", "-x", "96", "-y", "26", "-s", "pane", exe, *args)
        end = time.monotonic() + 12
        while "NORMAL" not in "\n".join(view()[0]):
            if time.monotonic() > end:
                raise AssertionError(view())
            time.sleep(0.05)
        time.sleep(settle)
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
    return frames
