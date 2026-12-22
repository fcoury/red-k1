"""Compare first launch and saved tutorial progress through real session clients."""

import argparse
from contextlib import contextmanager, nullcontext
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from terminal_test import BINARY, Editor

OFFLINE = [
    "disable_ai=true",
    "updates.mode=off",
    "fetch_release_notes=false",
    "show_whats_new=false",
    "lsp.enabled=false",
    "clipboard.enabled=false",
    'disabled_plugins=["git","session_restore","barbecue","fidget","inlay_hints","indent_guides"]',
]


@contextmanager
def first_launch(
    exe, reference, scratch=None, *, options=(), name="demo.txt",
    content="untouched\n", prepare=None, extra_env=None, enable_plugins=(), expect_welcome=True, owner_ready=None, home=None,
    startup_args=None, workspace=None, defaults=OFFLINE, check_early_prefs=None,
):
    if home is not None:
        home.mkdir()
    with (nullcontext(home) if home is not None else tempfile.TemporaryDirectory(prefix="rk-ui-", dir="/tmp")) as tmp:
        root = Path(tmp).resolve()
        env = dict(
            HOME=str(root),
            XDG_CONFIG_HOME=str(root / "config"),
            XDG_STATE_HOME=str(root / "state"),
            XDG_DATA_HOME=str(root / "data"),
            XDG_CACHE_HOME=str(root / "cache"),
            PATH="/usr/bin:/bin",
            TERM="xterm-256color",
        )
        if extra_env:
            env.update(extra_env)
        if scratch is not None:
            env["TMPDIR"] = str(scratch)
        directory = root / ("config/red" if reference else "config/red-k1")
        endpoint = directory / "run" if reference else root / "state/red-k1/run"
        source = root / name
        source.parent.mkdir(parents=True, exist_ok=True)
        source.write_text(content)
        if prepare is not None:
            prepare(root, env)
        args = [exe, "--core-session", "tour"]
        for option in (*defaults, *options):
            if enable_plugins and option.startswith("disabled_plugins="):
                # Repeating an array override leaves disabled entries in Red.
                disabled = json.loads(option.split("=", 1)[1])
                option = "disabled_plugins=" + json.dumps([p for p in disabled if p not in enable_plugins])
            args.extend(["-c", option])
        proc = subprocess.Popen(
            [*args, *([source] if startup_args is None else startup_args)], env=env,
            cwd=root / workspace if workspace else root, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
        )
        editor = None
        try:
            deadline = time.monotonic() + 12
            # Rust creates the file before writing its contents. Wait for
            # this fixture's owner before asking either client to attach.
            owner = endpoint / "tour.pid"
            while (not owner.is_file() or owner.read_bytes().strip() != str(proc.pid).encode()
                   or (owner_ready and not owner_ready(root))):
                if proc.poll() is not None or time.monotonic() >= deadline:
                    raise RuntimeError(f"Session startup failed in {exe}")
                time.sleep(0.02)
            prefs = directory / "preferences.json"
            # A startup callback may finish between socket creation and
            # attachment. Validate a single snapshot of these preferences.
            if prefs.exists():
                saved = json.loads(prefs.read_bytes())
                assert reference and not saved.get("welcome_completed"), saved
                if check_early_prefs is not None:
                    check_early_prefs(saved)
                else:
                    assert "disable_ai=false" in options and saved.get("copilot_setup_hint_seen"), saved
                    print("Red recorded Copilot availability before first attach.")
            editor = Editor(root, ["--attach", "tour"], env, fresh=True)
            if expect_welcome:
                editor.sees("WELCOME TO RED")
                editor.sees("Take the guided tour")
            yield editor, directory
            assert source.read_bytes() == content.encode()
        finally:
            try:
                if editor and editor.proc.poll() is None:
                    # Avoid joining a previous Esc into an Alt chord on
                    # error paths that exit while the decoder is waiting.
                    editor.pump(0.05)
                    editor.send("\x1c", frame=False)
                    editor.wait(lambda: editor.proc.poll() is not None)
            finally:
                if editor:
                    editor.close()
                try:
                    if proc.poll() is None and (endpoint / "tour.pid").is_file():
                        subprocess.run(
                            [BINARY, "--stop", "tour"], env=env, cwd=root, timeout=6, check=True,
                        )
                finally:
                    try:
                        proc.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        proc.terminate()
                        proc.wait(timeout=6)


def state(path):
    if not path.is_file():
        return None
    doc = json.loads(path.read_text())
    return doc.get("welcome_completed"), doc.get("tutorial_progress")


def run(exe, reference, guided):
    with first_launch(exe, reference) as (editor, folder):
        prefs = folder / "preferences.json"
        config = folder / "config.toml"
        assert not config.exists()
        assert not prefs.exists()
        editor.send("v")
        editor.sees("What’s new in Red")
        editor.send("q")
        editor.sees("Take the guided tour")
        editor.send("c")
        editor.wait(config.is_file)
        starter = config.read_bytes()
        assert not prefs.exists()
        config.write_text("scrolloff=14\n")
        editor.send("c", frame=False)
        editor.send("t" if guided else "i", frame=False)
        editor.sees("Welcome to Red. This practice buffer")
        assert config.read_text() == "scrolloff=14\n"
        records = [("start", state(prefs))]
        steps = []
        if guided:
            steps += [("insert", "i"), ("type", "z"), ("normal", "\x1b"), ("undo", "u"),
                      ("next after undo", ":tutorial next\r")]
        steps += [
            ("palette", " ?"), ("close palette", "\x1b"),
            ("files", "\x10"), ("close files", "\x1b"),
            ("search", " g"), ("close search", "\x1b"),
        ]
        if guided:
            steps += [
                ("insert again", "i"), ("complete", "\x00"), ("escape", "\x1b"),
                ("git", " G"), ("close diff", "\x1b"),
            ]
        steps += [("agent", " A"), ("accept", "a")]
        if guided:
            steps += [("themes", " t"), ("close themes", "\x1b"),
                      ("finish guided", ":tutorial next\r")]
        for action, keys in steps:
            editor.send(keys, frame=False)
            # Allow both the terminal escape decoder and any plugin
            # callbacks to drain before reading the owner's persisted state.
            until = time.monotonic() + 0.18
            while time.monotonic() < until:
                editor.pump()
            if action == "git":
                editor.sees("GIT · SAFE PRACTICE DIFF")
            if action == "agent":
                editor.sees("AGENT · SAFE PRACTICE")
            current = state(prefs)
            records.append((action, current))
            if action == "undo":
                assert "z// Welcome to Red." not in editor.screen
                assert "undo your practice edit" in editor.screen
            if action == "next after undo":
                editor.sees("Discover every command")
            if action == "close themes":
                editor.sees("Make Red yours")
        editor.sees("untouched")
        return starter, records


def compare(red, guided):
    starter, expected = run(red, True, guided)
    actual, observed = run(BINARY, False, guided)
    if starter != actual:
        raise AssertionError("Different starter configuration bytes")
    differences = []
    for (step, old), (name, new) in zip(expected, observed, strict=True):
        assert name == step
        if old != new:
            print(f"{step}: Red {old}, K1 {new}")
            differences.append(step)
    print(f"Identical starter configuration. {len(expected)-len(differences)}/{len(expected)} tutorial states matched.")
    if differences:
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("--guided", action="store_true")
    args = parser.parse_args()
    compare(args.red.resolve(), args.guided)
