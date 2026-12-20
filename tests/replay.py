#!/usr/bin/env python3
"""Replay the companion red-k1-pty.json on a local Unix pseudo-terminal.

Use Python 3.10+ with --red /path/to/red or --k1 /path/to/red-k1.
Pass case IDs to select a subset. Each runs in its own temporary directory.
"""

import argparse
import fcntl
import json
import os
import pty
import select
import shutil
import struct
import subprocess
import sys
import tempfile
import termios
import time
from pathlib import Path

CASES = Path(__file__).with_name("red-k1-pty.json")
CONFIG = """disabled_plugins = [
  "agent", "barbecue", "buffer_picker", "cool_search", "fidget", "git",
  "indent_guides", "inlay_hints", "lsp_symbols", "neotree", "project_search",
  "session_restore", "theme_browser"
]
disable_ai = true
show_whats_new = false
fetch_release_notes = false
[updates]
mode = "off"
[clipboard]
enabled = false
backend = "none"
[lsp]
enabled = false
[formatting]
on_save = false
on_paste = false
trim_trailing_whitespace = false
[completion]
auto_trigger = false
"""


def drain(master, seconds):
    """Drain output without interpreting or echoing it on the caller's terminal."""
    end = time.monotonic() + seconds
    while (remaining := end - time.monotonic()) > 0:
        if not select.select([master], [], [], remaining)[0]:
            break
        if not os.read(master, 65536):
            break


def check_file(path, text):
    actual = path.read_bytes()
    expected = text.encode("utf-8")
    if actual != expected:
        raise ValueError(f"{path.name} expected {expected!r}, got {actual[:200]!r}")


def drive(proc, master, slave, path, steps, log, pause):
    # Rust Red exposes a startup span. The K1 editor only needs to enter raw
    # mode and draw on the alternate screen. No test protocol is required.
    deadline = time.monotonic() + 12
    output = b""
    while True:
        if proc.poll() is not None or time.monotonic() > deadline:
            raise RuntimeError(f"startup failed or timed out (exit {proc.poll()})")
        if select.select([master], [], [], 0.025)[0]:
            output = (output + os.read(master, 65536))[-262144:]
        if log is not None:
            if log.exists() and b"startup:interactive:" in log.read_bytes():
                break
        elif b"\x1b[?1049h" in output and not termios.tcgetattr(slave)[3] & (
            termios.ECHO | termios.ICANON
        ):
            break
    drain(master, pause)
    for n, step in enumerate(steps, 1):
        if proc.poll() is not None:
            raise RuntimeError(f"editor quit before step {n}")
        if isinstance(step, dict):
            path.write_bytes(step["replace_disk"].encode("utf-8"))
        else:
            chunk = step.encode("utf-8")
            if os.write(master, chunk) != len(chunk):
                raise RuntimeError(f"short terminal write in step {n}")
        if n < len(steps):
            drain(master, pause)
    deadline = time.monotonic() + 8
    while proc.poll() is None:
        if time.monotonic() > deadline:
            raise RuntimeError("editor did not exit after the last step")
        drain(master, 0.025)
    if proc.returncode != 0:
        raise RuntimeError(f"exit status {proc.returncode}")


def replay(root, case, binary, reference, size, pause):
    extension = case.get("extension", "txt")
    if not extension.isalnum():
        raise ValueError(f"Unexpected fixture extension {extension!r}")
    path = root / f"fixture.{extension}"
    path.write_bytes(case["initial"].encode("utf-8"))
    env = {
        "HOME": str(root),
        "XDG_CONFIG_HOME": str(root / "config"),
        "XDG_CACHE_HOME": str(root / "cache"),
        "XDG_DATA_HOME": str(root / "data"),
        "XDG_STATE_HOME": str(root / "state"),
        "TMPDIR": str(root),
        "LANG": "en_US.UTF-8" if sys.platform == "darwin" else "C.UTF-8",
        "TERM": size["terminal"],
        "PATH": "/usr/bin:/bin:/usr/sbin:/sbin",
    }
    cmd = [binary, str(path)]
    log = None
    options = case.get("config", "")
    if options and not reference:
        config = root / "config/red-k1"
        config.mkdir(parents=True)
        (config / "config.toml").write_text(options + "\n" + CONFIG, encoding="utf-8")
    if reference:
        log = root / "red.log"
        config = root / "config/red"
        config.mkdir(parents=True)
        (config / "config.toml").write_text(
            f"log_file = {json.dumps(str(log))}\n{options}\n" + CONFIG, encoding="utf-8"
        )
        env["RED_PERF"] = "trace"
        cmd = [binary, "--root", str(root), str(path)]
    master, slave = pty.openpty()
    try:
        dimensions = struct.pack("HHHH", size["rows"], size["columns"], 0, 0)
        fcntl.ioctl(slave, termios.TIOCSWINSZ, dimensions)
        before = termios.tcgetattr(slave)
        with subprocess.Popen(
            cmd, stdin=slave, stdout=slave, stderr=slave, cwd=root, env=env
        ) as proc:
            try:
                drive(proc, master, slave, path, case["steps"], log, pause)
            finally:
                if proc.poll() is None:
                    proc.terminate()
                    try:
                        proc.wait(timeout=2)
                    except subprocess.TimeoutExpired:
                        proc.kill()
        # Let macOS process a pending transition back to canonical input.
        # Poll without consuming input or changing any terminal settings.
        select.select([slave], [], [], 0)
        if termios.tcgetattr(slave) != before:
            raise RuntimeError("terminal attributes changed on exit")
        check_file(path, case["expected"])
        if "expected_copy" in case:
            check_file(root / "copy.txt", case["expected_copy"])
    finally:
        os.close(master)
        os.close(slave)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    which = parser.add_mutually_exclusive_group(required=True)
    which.add_argument(
        "--red", metavar="BINARY", help="Rust Red 0.16.3 with RED_PERF tracing"
    )
    which.add_argument("--k1", metavar="BINARY", help="red-k1 binary with services off")
    parser.add_argument(
        "--pause", type=float, default=0.18, help="seconds between chunks"
    )
    parser.add_argument("ids", nargs="*", help="case IDs, default all")
    args = parser.parse_args()
    found = shutil.which(args.red or args.k1)
    if not found:
        parser.error("executable not found")
    if not 0 < args.pause <= 10:
        parser.error("choose a pause greater than zero and at most 10 seconds")
    binary = str(Path(found).resolve())
    suite = json.loads(CASES.read_text(encoding="utf-8"))
    indent = json.loads(CASES.with_name("indent-pty.json").read_text(encoding="utf-8"))
    tabs = json.loads(CASES.with_name("tabs-pty.json").read_text(encoding="utf-8"))
    inputs = suite["cases"] + indent + tabs
    cases = {case["id"]: case for case in inputs}
    if len(cases) != len(inputs):
        raise ValueError("Duplicate terminal scenario name")
    selected = args.ids or list(cases)
    if missing := set(selected) - set(cases):
        parser.error(f"unknown case IDs {sorted(missing)}, choose from {list(cases)}")
    passed = 0
    for name in selected:
        try:
            with tempfile.TemporaryDirectory(prefix="red-k1-") as tmp:
                replay(
                    Path(tmp).resolve(),
                    cases[name],
                    binary,
                    bool(args.red),
                    suite["reference"],
                    args.pause,
                )
        except (OSError, RuntimeError, ValueError, termios.error) as exc:
            print(f"FAIL {name}   {exc}", flush=True)
        else:
            passed += 1
            print(f"PASS {name}", flush=True)
    print(f"{passed}/{len(selected)} passed")
    return int(passed != len(selected))


if __name__ == "__main__":
    sys.exit(main())
