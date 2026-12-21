"""Exercise both v5 directions using isolated endpoints and real executables."""

import argparse
from contextlib import contextmanager
from pathlib import Path
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from terminal_test import BINARY, Editor, existing_user


@contextmanager
def owner(binary, root, env, name, endpoint, *options):
    proc = subprocess.Popen(
        [binary, "--core-session", name, *options, "demo.txt"],
        cwd=root,
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
    )
    try:
        deadline = time.monotonic() + 10
        while not (endpoint / f"{name}.pid").exists():
            if proc.poll() is not None or time.monotonic() > deadline:
                raise RuntimeError(f"{binary} failed to publish the owner endpoint")
            time.sleep(0.01)
        yield
        if proc.wait(timeout=6) != 0:
            raise RuntimeError(f"{binary} did not stop cleanly")
    finally:
        if proc.poll() is None:
            proc.terminate()
            proc.wait(timeout=6)


def attach(root, name, phase):
    editor = Editor(root, ["--attach", name])
    try:
        editor.sees("NORMAL")
        if "RELEASE NOTES" in editor.screen:
            editor.send("\x1b")
        editor.sees("abc")
        if phase == "edit":
            editor.send("i")
            editor.sees("INSERT")
            editor.send("\x1b[200~こんにちは \x1b[201~")
            editor.sees("こんにちは abc")
            editor.send("\x1b")
            editor.sees("NORMAL")
            editor.resize(72, 20)
            editor.wait(lambda: "NORMAL" in editor.lines.get(19, ""))
        else:
            editor.sees("こんにちは abc")
            editor.send(":w\r")
            editor.wait(lambda: (root / "demo.txt").read_text() == "こんにちは abc\n")
        editor.send("\x1c", frame=False)
        editor.wait(lambda: editor.proc.poll() is not None)
        if editor.proc.returncode != 0:
            raise RuntimeError("K1 client failed to detach")
    finally:
        editor.close()


def verify(red, client):
    with tempfile.TemporaryDirectory(prefix="rkref-", dir="/tmp") as work:
        root = Path(work).resolve()
        env = dict(
            HOME=str(root),
            XDG_CONFIG_HOME=str(root / "config"),
            XDG_STATE_HOME=str(root / "state"),
            PATH="/usr/bin:/bin",
            TERM="xterm-256color",
        )
        existing_user(root)
        cfg = root / "config/red"
        cfg.mkdir(parents=True)
        (cfg / "config.toml").write_text(
            "disable_ai=true\nshow_whats_new=false\nfetch_release_notes=false\n"
            'disabled_plugins=["git","session_restore","barbecue","fidget","inlay_hints","indent_guides"]\n'
            '[updates]\nmode="off"\n[lsp]\nenabled=false\n[clipboard]\nsync_on_yank=false\n'
        )
        file = root / "demo.txt"
        file.write_text("abc\n")
        endpoint = root / "state/red-k1/run"
        with owner(BINARY, root, env, "test", endpoint):
            subprocess.run(
                [client, endpoint], cwd=root, env=env, check=True, timeout=15
            )
        for header in (False, True):
            options = ["-c", "editing_model=helix"]
            arguments = [client, endpoint, "--mouse"]
            if header:
                arguments.append("--header")
            else:
                options.extend(["-c", 'disabled_plugins=["barbecue"]'])
            with owner(BINARY, root, env, "mouse", endpoint, *options):
                subprocess.run(arguments, cwd=root, env=env, check=True, timeout=15)
            if file.read_bytes() != b"abc\n":
                raise AssertionError("A two-caret session wrote without a save command")
        if file.read_text() != "abc\n":
            raise AssertionError("The K1 owner saved an unrequested edit")
        with owner(red, root, env, "ref.2", cfg / "run"):
            attach(root, "ref.2", "edit")
            if file.read_text() != "abc\n":
                raise AssertionError("Detaching must not write the buffer to disk")
            attach(root, "ref.2", "save")
            subprocess.run(
                [BINARY, "--stop", "ref.2"], cwd=root, env=env, check=True, timeout=8
            )
        print(
            "K1 v5 client verified Rust owner, paste, resize, detach, reconnect, save and stop"
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("rust_client", type=Path)
    args = parser.parse_args()
    verify(args.red.resolve(), args.rust_client.resolve())
