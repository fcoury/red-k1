"""Read a dirty Rust snapshot in K1 and let the real Red CLI undo the result."""

import argparse
import fcntl
import json
import os
from pathlib import Path
import pty
import struct
import subprocess
import sys
import tempfile
import termios

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from replay import CONFIG, drive
from terminal_test import BINARY, Editor

sys.path.insert(0, str(Path(__file__).resolve().parent))
from wire import attach, owner


def restore_with_red(red, root, env, file, keys):
    master, slave = pty.openpty()
    try:
        size = struct.pack("HHHH", 26, 96, 0, 0)
        fcntl.ioctl(slave, termios.TIOCSWINSZ, size)
        with subprocess.Popen(
            [red, "--resume"],
            cwd=root,
            env=env,
            stdin=slave,
            stdout=slave,
            stderr=slave,
        ) as proc:
            try:
                drive(proc, master, slave, file, keys, None, 0.17)
                if proc.returncode:
                    raise RuntimeError(f"Red --resume exited with {proc.returncode}")
            finally:
                if proc.poll() is None:
                    proc.terminate()
                    proc.wait(timeout=5)
    finally:
        os.close(master)
        os.close(slave)


def run(red):
    with tempfile.TemporaryDirectory(prefix="rk-round-", dir="/tmp") as work:
        root = Path(work).resolve()
        file = root / "demo.txt"
        file.write_text("abc\n")
        env = dict(
            HOME=str(root),
            XDG_CONFIG_HOME=str(root / "config"),
            XDG_STATE_HOME=str(root / "state"),
            XDG_CACHE_HOME=str(root / "cache"),
            XDG_DATA_HOME=str(root / "data"),
            PATH="/bin:/usr/bin:/usr/sbin:/sbin",
            TERM="xterm-256color",
        )
        cfg = root / "config/red"
        cfg.mkdir(parents=True)
        (cfg / "config.toml").write_text(CONFIG)
        with owner(red, root, env, "draft", cfg / "run"):
            attach(root, "draft", "edit")
            subprocess.run(
                [BINARY, "--stop", "draft"], cwd=root, env=env, check=True, timeout=8
            )
        source = cfg / "sessions/detached-draft/latest.json"
        original = source.read_bytes()
        if file.read_text() != "abc\n":
            raise AssertionError("Rust owner unexpectedly wrote the dirty draft")
        k1 = Editor(root, ["--import-red", source])
        try:
            k1.sees("こんにちは abc")
            k1.send("u")
            k1.wait(lambda: "こんにちは abc" not in k1.screen)
            k1.send("\x12")
            k1.sees("こんにちは abc")
            k1.send("0i雪 ")
            k1.sees("雪 こんにちは abc")
            k1.send("\x1b")
            k1.sees("NORMAL")
            k1.send(":SessionSave back\r")
            k1.sees("Saved workspace")
            k1.quit()
        finally:
            k1.close()
        if original != source.read_bytes():
            raise AssertionError("K1 modified the source snapshot")
        exported = (root / "state/red-k1/workspace-back.json").read_bytes()
        document = json.loads(exported)
        if (
            document["version"] != 2
            or document["buffers"][0]["contents"] != "雪 こんにちは abc\n"
        ):
            raise AssertionError("Wrong Red session contents")
        if len(document["buffers"][0]["undo_history"]["nodes"]) != 2:
            raise AssertionError("Missing undo transaction")
        # Replace only the copy in this disposable home.
        source.write_bytes(exported)
        restore_with_red(red, root, env, file, ["u", "\x12", "u", ":wq\r"])
        if file.read_text() != "こんにちは abc\n":
            raise AssertionError(
                f"Rust restored unexpected bytes {file.read_bytes()!r}"
            )
        print("Rust → K1 → Rust verified dirty contents, undo, redo and saved bytes")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    run(parser.parse_args().red.resolve())
