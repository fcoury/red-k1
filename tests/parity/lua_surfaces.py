"""Open the log and language pack manager through Lua and editor shortcuts."""

import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from language_packs import MANIFEST
from lua_host import BINARY, difference, frame, settle, with_plugin

PLUGIN = """
local red = require("red")
local count = 0
red.command {name="ShowLog", run=function(ctx) ctx.ui.view_logs() end}
red.command {name="ShowPacks", run=function(ctx) ctx.ui.list_plugins() end}
red.command {name="InspectActive", run=function(ctx)
    count = count + 1
    ctx.storage.set("note"..count, {text=ctx.buffers.text(), windows=ctx.editor.windows()})
end}
"""
ESC = "\x1b"
LOG = ":ShowLog\r"
PACKS = ":ShowPacks\r"
F6 = ESC + "[17~"
DATA = "one line\n  [INFO] 👋 demo\nlast row\n"
CASES = {
    "log": [LOG, "j", "G", "record", "u", ":bprevious\r", "record"],
    "key": [F6, "j", "record", ":bprevious\r"],
    "dirty": ["ihello " + ESC, LOG, "record", ":bprevious\r", "record", "u", "record"],
    "again": [LOG, "j", "3l", LOG, "record"],
    "split": [":vs\r", LOG, "record", "\x17h", "record"],
    "reuse": [LOG, "A!" + ESC, ":bprevious\r", LOG, "record", "u", "record"],
    "missing": [LOG, "record", F6],
    "removed": [LOG, ":bprevious\r", "remove", LOG, "record"],
    "empty": [LOG, "record", ":bprevious\r"],
    "down": [PACKS, "\x1b[B", "\x1b[A", "\x0e", "\x10", ESC],
    "select": [PACKS, "custom", "\r", "~", "/", "some source", ESC, "record"],
    "query": [PACKS, "retry", "\x7f", "y", "\x1b[B", ESC],
    "wide": [[155, 38], PACKS, "cu", "\x7f", ESC, "record"],
    "narrow": [[54, 19], PACKS, "\x1b[B", "re", "t", ESC],
    "resize": [PACKS, [173, 46], "custom", [44, 16], ESC],
    "small": [[33, 11], PACKS, "a", "\x1b[B", ESC],
    "focus": [PACKS, "\x1bOP", ESC, ESC, "record"],
    "top": [PACKS, "ad", ESC, "record"],
    "packs": [PACKS, ESC, "record"],
    "packs-key": [" P", ESC, "record"],
    "packs-typed": [":plugins\r", ESC, "record"],
    "packs-query": [PACKS, "zz", "pack", ESC, "record"],
    "packs-dirty": ["ihello " + ESC, PACKS, ESC, "record", "u", "record"],
    "two": [LOG, PACKS, ESC, "record", ":bprevious\r", "record"],
    "installed": [PACKS, "sample", "\r", "\x1b[B", "\x1b[A", ESC, "record"],
    "installed-term": [PACKS, "extra", " sample", ESC, "record"],
    "installed-disable": [PACKS, "sample", "\r", "dis", ESC, "record"],
    "installed-small": [[60, 18], PACKS, "sample", "\r", "del", ESC],
    "installed-wide": [[154, 35], PACKS, "\x1b[B", "\r", "chec", ESC],
    "installed-long": [PACKS, "extra", " sample", "\r", "dis", ESC],
    "installed-help": [PACKS, "sample", "\r", "\x1bOP", ESC, ESC, "record"],
    "installed-light": [":theme red-light\r", PACKS, "sample", "\r", ESC],
    "installed-retry": [PACKS, "\r", "sample", "\r", ESC],
    "log-save": [LOG, "A!" + ESC, ":w! copied.log\r", "record", ":bprevious\r", "record"],
    "log-light": [":theme red-light\r", LOG, "G", "record"],
    "log-unicode": [LOG, "$", "gg", "record"],
    "source-blank": [PACKS, "custom\r", "\r", "record"],
}


def install_pack(exe, root, name):
    package = root / "sample-language"
    package.mkdir()
    body = MANIFEST
    if name == "installed-long":
        body = body.replace('name="Sample"', 'name="Sample developer tools and language support for 雪"')
    (package / "red-plugin.toml").write_text(body)
    env = dict(
        HOME=str(root),
        XDG_CONFIG_HOME=str(root / "config"),
        XDG_STATE_HOME=str(root / "state"),
        XDG_DATA_HOME=str(root / "data"),
        XDG_CACHE_HOME=str(root / "cache"),
        PATH="/usr/bin:/bin",
    )
    subprocess.run(
        [exe, "plugin", "install", "--path", package],
        cwd=root,
        env=env,
        capture_output=True,
        check=True,
        timeout=12,
    )


def run(exe, reference, root, name):
    path = root / "work" / "sample.log"
    config = f'log_file={json.dumps(str(path))}\n[keys.normal]\nF6="ViewLogs"\n'
    if name == "top":
        config += '\n[picker]\ninput_position="top"\n'
    frames, notes = [], []
    data = "" if name == "empty" else "界  é 🌿\n" if name == "log-unicode" else DATA

    def setup(folder, cfg):
        if name.startswith("installed"):
            install_pack(exe, root, name)

    env = {"RED_PLUGIN_CATALOG_URL": "file:///invalid-catalog"}
    with with_plugin(exe, reference, root, PLUGIN, settings=config, extra_env=env, setup=setup) as (ed, stored):
        # Hold the writer's file open separately. Only the synthetic
        # file at the configured path is an input to these comparisons.
        if path.exists():
            path.rename(path.with_suffix(".old"))
        if name != "missing":
            path.write_text(data)
        for step in CASES[name]:
            if isinstance(step, list):
                ed.resize(*step)
                settle(ed, 0.14)
                frames.append(frame(ed))
                continue
            if step == "remove":
                path.unlink()
                continue
            if step == "record":
                ed.send(":InspectActive\r", frame=False)
                notes.append(stored(f"note{len(notes)+1}"))
            else:
                ed.send(step, frame=False)
            settle(ed, 0.24 if step in (PACKS, " P", ":plugins\r") else 0.16)
            frames.append(frame(ed))
        if name not in ("removed", "missing"):
            assert path.read_text() == data
        if name == "log-save":
            assert (root / "work" / "copied.log").read_bytes() == data.replace("one line", "one line!").encode()
    return frames, notes


def compare(red, names, show):
    errors = frames = checks = 0
    for name in names:
        with tempfile.TemporaryDirectory(prefix="rk-surfaces-", dir="/tmp") as folder:
            root = Path(folder).resolve() / "session"
            old, expected = run(red, True, root, name)
            root.rename(root.with_name("prev"))
            new, actual = run(BINARY, False, root, name)
            for i, (a, b) in enumerate(zip(old, new, strict=True)):
                frames += 1
                if why := difference(a, b):
                    errors += 1
                    print(name, i, why[:260])
            for i, (a, b) in enumerate(zip(expected, actual, strict=True)):
                checks += 1
                if a != b or show:
                    print(name, i, "Rust", a, "K1", b)
                errors += a != b
    print(f"{frames} styled screens, {checks} active buffers and window layouts, {errors} differences.")
    if errors:
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    parser.add_argument("--show", action="store_true")
    args = parser.parse_args()
    compare(args.red.resolve(), args.cases or CASES, args.show)
