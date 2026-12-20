"""Exercise the built Win64 programs in a disposable directory and private console."""

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time


def smoke(binaries, wine=None, capture=None):
    with tempfile.TemporaryDirectory(prefix="rk-windows-") as tmp:
        root = Path(tmp).resolve()
        for name in ("red-k1.exe", "red-k1-desktop.exe", "console.exe", "io.exe"):
            shutil.copy2(binaries / name, root / name)
        env = dict(os.environ)
        env.pop("NO_COLOR", None)
        for key, directory in [
            ("HOME", "home"),
            ("USERPROFILE", "user"),
            ("APPDATA", "app"),
            ("LOCALAPPDATA", "local"),
            ("XDG_CONFIG_HOME", "config"),
            ("XDG_STATE_HOME", "state"),
        ]:
            folder = root / directory
            if directory != "state":
                folder.mkdir()
            env[key] = "Z:" + str(folder).replace("/", "\\") if wine else str(folder)

        cfg = root / "config/red-k1"
        cfg.mkdir(parents=True, exist_ok=True)
        (cfg / "preferences.json").write_text('{"welcome_completed":true,"last_seen_version":"0.1.0"}')

        def command(name, *args):
            return [wine, name, *args] if wine else [str(root / name), *args]

        def run(name, *args):
            result = subprocess.run(
                command(name, *args),
                cwd=root,
                env=env,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                timeout=60,
            )
            if result.returncode:
                raise RuntimeError(
                    f"{name} {args} exited {result.returncode}: "
                    f"{result.stdout[-1000:]!r} {result.stderr[-1000:]!r}"
                )
            return result.stdout

        run("io.exe")
        run("red-k1.exe", "--self-check")
        filetype = run(
            "red-k1.exe", "language", "detect", "--json", "--name", "main.rs", "-"
        )
        if json.loads(filetype)["filetype"] != "rust":
            raise AssertionError("Unexpected filetype")
        for name in ("buffer_picker", "agent"):
            result = json.loads(
                run("red-k1.exe", "plugin", "test", "@" + name, "--json")
            )
            if not result["ok"] or not result["data"]["passed"]:
                raise AssertionError(f"Worker failed for {name}")
        print(
            "Win64 files, private state, self-check and plugin workers passed",
            flush=True,
        )

        run("console.exe")
        if (root / "console.txt").read_bytes() != "λ💡seed\r\n".encode():
            raise AssertionError("Console changed Unicode input or CRLF")
        print("Private console input, write and exit passed", flush=True)
        draft = root / "draft.txt"
        contents = "seed\r\nλ + 💡 + ☆ = 💡\r\n".encode()
        draft.write_bytes(contents)
        owner = subprocess.Popen(
            command("red-k1.exe", "--core-session", "smoke", draft.name),
            env=env,
            cwd=root,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
        )
        try:
            deadline = time.monotonic() + 30
            while not (root / "state/red-k1/run/smoke.pid").is_file():
                if owner.poll() is not None or time.monotonic() > deadline:
                    raise RuntimeError("The session owner did not publish its endpoint")
                time.sleep(0.1)
            run("red-k1.exe", "--stop", "smoke")
            if owner.wait(timeout=30):
                raise RuntimeError("The session owner did not shut down cleanly")
        finally:
            if owner.poll() is None:
                owner.terminate()
                owner.wait(timeout=10)
        print("Authenticated owner startup and shutdown passed", flush=True)

        run("red-k1-desktop.exe", "--desktop-test", "window.png", draft.name)
        frame = root / "window.png"
        if not frame.read_bytes().startswith(b"\x89PNG\r\n\x1a\n"):
            raise AssertionError("Missing native desktop capture")
        if draft.read_bytes() != contents:
            raise AssertionError("A test changed the saved document")
        if capture:
            shutil.copyfile(frame, capture)
        print("Win64 desktop input, undo, project tree and capture passed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binaries", type=Path, help="Directory written by make windows")
    parser.add_argument(
        "--wine", help="Optional Wine command on a Unix host with a Z: mapping"
    )
    parser.add_argument("--capture", type=Path)
    args = parser.parse_args()
    smoke(args.binaries.resolve(), args.wine, args.capture)
