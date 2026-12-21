"""Drive the GTK executable only inside a private Xvfb display."""

import argparse
import os
from pathlib import Path
import select
import struct
import subprocess
import tempfile
import time


def eventually(check, seconds=12):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        result = check()
        if result:
            return result
        time.sleep(0.05)
    raise AssertionError(f"Timed out waiting for {check.__name__}")


def stop(proc):
    if proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()


def drive(root, exe, image, env):
    cfg = Path(env["XDG_CONFIG_HOME"]) / "red-k1"
    cfg.mkdir(parents=True, exist_ok=True)
    (cfg / "preferences.json").write_text('{"welcome_completed":true,"last_seen_version":"0.1.0"}')
    source = root / "desktop.txt"
    source.write_text("seed\n")
    subprocess.run(
        [exe, "--desktop-test", image, source],
        env=env,
        cwd=root,
        check=True,
        timeout=45,
    )
    data = image.read_bytes()
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    width, height = struct.unpack(">II", data[16:24])
    assert width >= 340 and height >= 190 and len(data) > 1500, (
        width,
        height,
        len(data),
    )
    assert source.read_text() == "seed\n"

    def xdo(*args, check=True):
        return subprocess.run(
            ["xdotool", *args],
            env=env,
            cwd=root,
            check=check,
            timeout=10,
            text=True,
            stdout=subprocess.PIPE,
        ).stdout.strip()

    def window():
        if proc.poll() is not None:
            raise AssertionError(f"GTK exited with {proc.returncode}")
        return xdo("search", "--onlyvisible", "--name", "desktop.txt", check=False)

    def keys(*args):
        xdo("key", "--delay", "55", *args)

    def saved(expected):
        try:
            eventually(lambda: source.read_text() == expected)
        except AssertionError as e:
            raise AssertionError((source.read_text(), expected)) from e

    proc = subprocess.Popen([exe, source], cwd=root, env=env)
    try:
        target = eventually(window).splitlines()[0]
        xdo("windowfocus", "--sync", target)
        xdo("windowsize", "--sync", target, "880", "490")
        keys("i", "a", "b", "c", "Escape", "ctrl+s")
        saved("abcseed\n")
        keys("0", "v", "l", "l", "ctrl+shift+c", "Escape", "shift+a", "ctrl+shift+v")
        keys("Escape", "ctrl+s")
        saved("abcseedabc\n")
        keys("u", "ctrl+s")
        saved("abcseed\n")
        keys("ctrl+r", "ctrl+s")
        saved("abcseedabc\n")
        keys("ctrl+shift+q")
        assert proc.wait(timeout=12) == 0
    finally:
        stop(proc)
    print(
        f"GTK {width}x{height} capture, resize, input, clipboard, save, undo, redo and quit passed"
    )


def smoke(exe, capture):
    with tempfile.TemporaryDirectory(prefix="red-k1-display-") as tmp:
        root = Path(tmp)
        env = {
            "PATH": os.environ["PATH"],
            "HOME": tmp,
            # Recovery requires a private state directory even when the
            # preferences fixture was created under the default umask.
            "XDG_CONFIG_HOME": str(root / "config"),
            "XDG_STATE_HOME": str(root / "state"),
            "XDG_RUNTIME_DIR": tmp,
            "GDK_BACKEND": "x11",
            "LANG": "C.UTF-8",
            "NO_AT_BRIDGE": "1",
            "GSETTINGS_BACKEND": "memory",
        }
        read_fd, write_fd = os.pipe()
        server = subprocess.Popen(
            [
                "Xvfb",
                "-displayfd",
                str(write_fd),
                "-screen",
                "0",
                "1280x900x24",
                "-nolisten",
                "tcp",
                "-noreset",
            ],
            pass_fds=[write_fd],
            env=env,
            cwd=root,
        )
        os.close(write_fd)
        try:
            ready, _, _ = select.select([read_fd], [], [], 30)
            assert ready, "Xvfb startup timed out"
            display = os.read(read_fd, 32).strip()
            assert display.isdigit(), f"invalid Xvfb display {display!r}"
            env["DISPLAY"] = ":" + display.decode()
            drive(root, exe, capture or root / "view.png", env)
        finally:
            os.close(read_fd)
            stop(server)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("executable", type=Path)
    parser.add_argument("--capture", type=Path)
    args = parser.parse_args()
    smoke(args.executable.resolve(), args.capture.resolve() if args.capture else None)
