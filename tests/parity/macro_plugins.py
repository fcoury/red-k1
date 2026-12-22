"""Run macros against a gated RPC command in both editors, using a disposable file."""

import argparse
from contextlib import contextmanager
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

TESTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TESTS))
from replay import CONFIG
from terminal_test import BINARY, Editor, existing_user
from parity.wire import owner

ORIGINAL = "🌿abc\r\ntail".encode()
SESSION = "probe"


def fixture(root):
    package = root / "plugin"
    package.mkdir()
    (root / "isolated-probe").touch()
    (package / "fixture-root").write_text(str(root))
    shutil.copyfile(TESTS / "rpc_gate.py", package / "worker.py")
    (package / "red-plugin.toml").write_text(
        'schema_version=1\n[plugin]\nid="rpc-document"\nname="RPC Document"\n'
        'version="0.1.0"\nred_api="^0.19.0"\n[rpc]\ncommand="python3"\n'
        'args=["worker.py"]\n[activation]\ncommands=["DocumentProbe"]\n'
    )
    return package


@contextmanager
def trial(exe, reference, warm=True, bindings=""):
    with tempfile.TemporaryDirectory(prefix="rk-macro-", dir="/tmp") as tmp:
        root = Path(tmp).resolve()
        env = dict(
            HOME=str(root), PATH="/usr/bin:/bin", XDG_CONFIG_HOME=str(root / "config"),
            XDG_STATE_HOME=str(root / "state"), XDG_CACHE_HOME=str(root / "cache"),
            XDG_DATA_HOME=str(root / "data"), TERM="xterm-256color",
        )
        config = root / ("config/red" if reference else "config/red-k1")
        config.mkdir(mode=0o700, parents=True)
        existing_user(root)
        (config / "config.toml").write_text(CONFIG + bindings)
        (config / "preferences.json").write_text('{"last_seen_version":"99.0.0","welcome_completed":true}\n')
        path = root / "demo.txt"
        path.write_bytes(ORIGINAL)
        subprocess.run([exe, "plugin", "install", "--path", fixture(root)], cwd=root, env=env,
                       capture_output=True, check=True, timeout=12)
        end = config / "run" if reference else root / "state/red-k1/run"
        with owner(exe, root, env, SESSION, end):
            ed = Editor(root, ["--attach", SESSION], env)
            try:
                ed.sees("NORMAL")
                if warm:
                    ed.send(":DocumentProbe ready\r")
                    ed.sees("Fixture online")
                yield ed, path
            finally:
                for entry in root.glob("*.json"):
                    entry.with_suffix(".go").touch()
                ed.close()
                subprocess.run([BINARY, "--stop", SESSION], cwd=root, env=env, timeout=10, check=True)


def start(ed, command):
    ed.send(f":register b {command}", frame=False)
    ed.sees(command)
    ed.send("\r", frame=False)
    ed.wait(lambda: "NORMAL" in ed.screen and ":register b" not in ed.screen)
    ed.send("@b", frame=False)


def expect_snapshot(ed, source, name, expected=ORIGINAL):
    path = source.parent / f"{name}.json"
    ed.wait(path.is_file, timeout=10)
    result = json.loads(path.read_text())
    assert source.read_bytes() == ORIGINAL, (name, "saved while command pending")
    assert "result" in result, result
    doc = result["result"]
    assert doc["text"].encode() == expected and doc["path"] == str(source), doc
    return path.with_suffix(".go")


def settle(ed):
    stop = time.monotonic() + 0.3
    while time.monotonic() < stop:
        ed.pump()


def apply_before_save(exe, reference):
    keys = '\n[keys.normal]\nX=[{PluginCommand="DocumentProbe"}, "Save"]\n'
    for mapped in (False, True):
        with trial(exe, reference, bindings=keys) as (ed, source):
            (source.parent / "apply").touch()
            if mapped:
                ed.send("X", frame=False)
            else:
                start(ed, ":DocumentProbe edit<CR>:w<CR>")
            expect_snapshot(ed, source, "edit").touch()
            ed.wait((source.parent / "applied").exists)
            ed.sees("λ🌿abc")
            if mapped:
                ed.wait(lambda: source.read_bytes() == "λ".encode() + ORIGINAL, timeout=10)
            else:
                ed.sees("macro stopped because the document changed during RPC")
                assert source.read_bytes() == ORIGINAL
            ed.send("u")
            ed.wait(lambda: "λ🌿abc" not in ed.screen)
            ed.send(":w\r", frame=False)
            ed.wait(lambda: source.read_bytes() == ORIGINAL)


def mapping(exe, reference):
    keys = '\n[keys.normal]\nX=[{PluginCommand="DocumentProbe"}, "DeleteCharAtCursorPos", "Save"]\n'
    with trial(exe, reference, bindings=keys) as (ed, source):
        ed.send("X", frame=False)
        expect_snapshot(ed, source, "allow").touch()
        ed.wait(lambda: source.read_bytes() == b"abc\r\ntail", timeout=10)
        ed.send("u")
        ed.sees("🌿abc")
        ed.send(":w\r", frame=False)
        ed.wait(lambda: source.read_bytes() == ORIGINAL)


def run(exe, reference, decision, warm=True):
    with trial(exe, reference, warm) as (ed, source):
        start(ed, f":DocumentProbe {decision}<CR>dd:w<CR>")
        gate = expect_snapshot(ed, source, decision)
        gate.touch()
        if decision == "allow" or (reference and decision == "deny"):
            ed.wait(lambda: source.read_bytes() == b"tail", timeout=10)
            ed.sees("tail")
            ed.send("u")
            ed.sees("🌿abc")
            ed.send(":w\r", frame=False)
            ed.wait(lambda: source.read_bytes() == ORIGINAL)
        else:
            if decision == "deny":
                ed.sees("denied")
            else:
                # The activation notice may still be in front. The retained
                # issue identifies the worker and distinguishes these failures.
                ed.sees("1 needs attention")
                ed.send(":messages\r", frame=False)
                ed.sees("Plugin: rpc-document")
                ed.sees("Stage: runtime")
                ed.sees("RPC plugin closed stdout" if decision == "exit" else "RPC command returned an invalid result")
                ed.send("\x1b", frame=False)
                ed.wait(lambda: "Messages ·" not in ed.screen)
            settle(ed)
            assert "🌿abc" in ed.screen and source.read_bytes() == ORIGINAL, ed.screen
        assert source.read_bytes() == ORIGINAL


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    args = parser.parse_args()
    for exe, reference in [(args.red.resolve(), True), (BINARY, False)]:
        for decision in ("allow", "deny", "exit", "invalid"):
            run(exe, reference, decision)
            print(f"{exe.name} · {decision} checked")
        mapping(exe, reference)
        print(f"{exe.name} · plugin, delete, save mapping checked")
        apply_before_save(exe, reference)
        print(f"{exe.name} · apply, save and undo checked")
    print("Both wait for the plugin. Red continues after denial and K1 preserves the file.")
