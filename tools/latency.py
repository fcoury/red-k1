#!/usr/bin/env python3
"""Measure key-to-PTY output latency and save correctness, with services off.

Each key has a unique UTF-8 encoding. Timing ends when that glyph arrives
on the terminal stream. It excludes the terminal emulator and display panel.
"""

import argparse
import fcntl
import json
import os
import pty
import select
import shutil
import statistics
import struct
import subprocess
import sys
import tempfile
import termios
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tests"))
from replay import CONFIG


def sample(binary, reference, size, cols, rows, root, *, completion=False, rust_source=False):
    if rust_source:
        seed = b"first();\n"
        line = b"fn sample(x: i32) -> Option<i32> { Some(x + 1) } // comment\n"
    else:
        seed = b"first line\n"
        line = b"source text for a typical line in a project\n"
    data = (seed + line * (size // len(line) + 1))[:size]
    doc = root / ("bench.rs" if rust_source else "bench.txt")
    doc.write_bytes(data)
    env = dict(
        HOME=str(root),
        XDG_CONFIG_HOME=str(root / "config"),
        XDG_STATE_HOME=str(root / "state"),
        TERM="xterm-256color",
        PATH="/usr/bin:/bin",
        LANG="en_US.UTF-8" if sys.platform == "darwin" else "C.UTF-8",
    )
    settings = root / "config" / ("red" if reference else "red-k1")
    settings.mkdir(parents=True)
    config = CONFIG
    if completion:
        assert "auto_trigger = false" in config
        config = config.replace("auto_trigger = false", "auto_trigger = true")
    (settings / "config.toml").write_text(config)
    master, slave = pty.openpty()
    fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", rows, cols, 0, 0))
    start = time.perf_counter_ns()
    child = subprocess.Popen(
        [binary, doc], cwd=root, env=env, stdin=slave, stdout=slave, stderr=slave
    )
    try:

        def read_until(marker):
            buf = b""
            deadline = time.monotonic() + 15
            while marker not in buf:
                if time.monotonic() > deadline or child.poll() is not None:
                    raise AssertionError(
                        ("missing output", marker, child.poll(), buf[-150:])
                    )
                if select.select([master], [], [], 0.05)[0]:
                    buf = (buf + os.read(master, 65536))[-131072:]
            return time.perf_counter_ns()

        def drain(delay):
            until = time.monotonic() + delay
            while (n := until - time.monotonic()) > 0 and select.select(
                [master], [], [], n
            )[0]:
                os.read(master, 65536)

        startup = (read_until(b"irst") - start) / 1e6
        drain(0.08)
        os.write(master, b"i")
        drain(0.04)
        letters = [chr(i).encode() for i in range(0x410, 0x450)]
        times = []
        for glyph in letters:
            start = time.perf_counter_ns()
            os.write(master, glyph)
            times.append((read_until(glyph) - start) / 1e6)
            drain(0.005)
        os.write(master, b"\x1b")
        drain(0.10)
        os.write(master, b":wq\r")
        end = time.monotonic() + 15
        while child.poll() is None and time.monotonic() < end:
            drain(0.02)
        if child.returncode != 0 or doc.read_bytes() != b"".join(letters) + data:
            raise AssertionError("unsaved, missing, or reordered input")
        return dict(
            editor="red" if reference else "red-k1",
            bytes=len(data),
            columns=cols,
            rows=rows,
            launch_ms=round(startup, 2),
            p50_ms=round(statistics.median(times), 3),
            p95_ms=round(sorted(times)[60], 3),
            max_ms=round(max(times), 3),
            keys=len(times),
        )
    finally:
        if child.poll() is None:
            child.kill()
        child.wait()
        os.close(master)
        os.close(slave)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--red", help="optional reference binary")
    p.add_argument("--k1", default="bin/red-k1")
    p.add_argument("--completion", action="store_true", help="enable automatic buffer-word completion")
    p.add_argument("--rust-source", action="store_true", help="exercise the Rust parser and syntax colors")
    args = p.parse_args()
    for cmd, reference in ((args.k1, False), (args.red, True)):
        if not cmd:
            continue
        path = str(Path(shutil.which(cmd)).resolve())
        for size in (10240, 1048576, 10485760):
            for cols, rows in ((80, 24), (160, 50)):
                with tempfile.TemporaryDirectory(prefix="rk-latency-") as folder:
                    print(
                        json.dumps(
                            sample(
                                path,
                                reference,
                                size,
                                cols,
                                rows,
                                Path(folder).resolve(),
                                completion=args.completion,
                                rust_source=args.rust_source,
                            )
                        ),
                        flush=True,
                    )


if __name__ == "__main__":
    main()
