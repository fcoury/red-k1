"""Compare startup behavior against the pinned Red executable in fresh homes."""

import argparse
from difflib import unified_diff
import json
from pathlib import Path
import re
import shlex
import subprocess
import tempfile
import tomllib

ROOT = Path(__file__).resolve().parents[2]

# Do not run the provider, updater or plugin installer. The shell, state and
# workspace here are independent of the editor in the developer's session.
CASES = """\
--version
-V
--self-check
--no-typecheck --self-check
--check-config --self-check
--check-config
--print-config
--print-config --check-config
--check-config --print-config
--check-config --check-config
--config
-c
-r
--root
--config xx
--no-typecheck --no-typecheck --check-config
--check-config --no-typecheck
-r. --check-config
-r=. --check-config
--root=. --check-config
--root nowhere --check-config
--root . --root . --check-config
--root= --check-config
--root . --runtime-files --check-config
--runtime-files x
--eject=theme_browser.lua
--eject-force=theme_browser.lua
--eject x --eject-force y
--eject x y
--resume --root .
--resume x
--stop=x --root .
--attach=none --resume
--detach=x --stop y
--stop=x --core-session z
--attach x --stop y
--stop=
--strict
--strict --self-check
--agent-check x
--check-config x
-cfoo=x --check-config
-c=tabstop=2 --check-config
--print-config language detect --json foo.txt
--print-config completions fish
--print-config plugin api list
--print-config keys --count 0
--print-config --runtime-files
--root nowhere --print-config
--badflag
--chec-config
--attac
--verion
--hel
--config-overide
-unk
--check-config -r --foo
--self-check -- -h
--process-editor-replace
--process-editor-replace a b
--process-editor-replace one
--process-editor-replace --check-config test
--check-config --runtime-files
--runtime-files --eject theme_browser.lua
completions fish
completions bash
completions zsh
completions powershell
completions elvish
completions
completions bad
completions fi
completions --bad
completions fish more
language any
language detet
plugin invalid
plugin insall
plugin chec
--no-typecheck husk --help
help no
husk --version
husk
husk nope
keys --protocol wrong
keys --protocol kit
keys --count=-1
keys --count wrong
keys --count 0
""".splitlines()


def compare_config(stdout, exe):
    settings = tomllib.loads(stdout)
    server = settings["lsp"]["servers"].get("husk")
    if server and server["command"] in (str(exe), "red-k1"):
        server["command"] = "<embedded>"
    # The Rust CLI prints hash-map entries in a different order on each
    # invocation. Compare both structured values and the stable comments.
    header = stdout.split("\n\n", 1)[0]
    _, marker, body = stdout.partition("# resolved theme ")
    theme = None
    if marker:
        name, content = body.split("\n", 1)
        theme = [name, json.loads("\n".join(
            line.removeprefix("# ") for line in content.splitlines()
        ))]
    return json.dumps([header, settings, theme], sort_keys=True, ensure_ascii=False, indent=2)


def invoke(exe, args, reference, config=None):
    name = "red" if reference else "red-k1"
    with tempfile.TemporaryDirectory(prefix="red-startup-") as tmp:
        root = Path(tmp).resolve()
        folder = root / "config" / name
        folder.mkdir(parents=True)
        if config is not None:
            (folder / "config.toml").write_text(config)
        result = subprocess.run(
            [exe, *args],
            cwd=root,
            env=dict(
                HOME=str(root),
                XDG_CONFIG_HOME=str(root / "config"),
                XDG_STATE_HOME=str(root / "state"),
                XDG_CACHE_HOME=str(root / "cache"),
                XDG_DATA_HOME=str(root / "data"),
                PATH="/usr/bin:/bin",
                TERM="xterm-256color",
                RED_PROCESS_EDITOR_CONTENT="replaced α\n",
            ),
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=15,
        )
        out = result.stdout
        err = result.stderr
        if "--print-config" in args and out.startswith("# effective configuration\n"):
            out = compare_config(out, exe)
        if reference:
            if args in (["--version"], ["-V"]):
                assert out == "red 0.16.3\n"
                out = "red-k1 0.1.0\n"
            if args[0] == "completions" and result.returncode == 0:
                out = out.replace("__fish_red_", "__fish_red_k1_")
                out = re.sub(r"\b_red\b", "_red_k1", out)
                out = re.sub(r"(?<![\w-])red(?![\w-])", "red-k1", out)
            out = out.replace("red self-check ok", "red-k1 self-check ok")
            out = out.replace("Usage: red ", "Usage: red-k1 ")
            err = err.replace("Usage: red ", "Usage: red-k1 ")

        def normalize(text):
            return text.replace(str(folder), "<config>").replace(str(root), "<home>")

        # Compare the bytes written by the process editor and asset ejection.
        output = {}
        for path in [root / "one", root / "test", *folder.glob("plugins/*")]:
            if path.is_file():
                output[normalize(str(path))] = path.read_bytes()
        return result.returncode, normalize(out), normalize(err), output


def compare(red, k1, cases):
    failures = []
    for case in cases:
        args = shlex.split(case)
        left = invoke(red, args, True)
        right = invoke(k1, args, False)
        if left == right:
            continue
        failures.append(case)
        print(f"{case} (Red {left[0]}, K1 {right[0]})")
        for i, label in [(1, "stdout"), (2, "stderr")]:
            if left[i] != right[i]:
                delta = unified_diff(
                    left[i].splitlines(keepends=True),
                    right[i].splitlines(keepends=True),
                    fromfile=f"red/{label}",
                    tofile=f"k1/{label}",
                    n=1,
                )
                print("".join(delta)[:760])
        if left[3] != right[3]:
            print("Files differ:", list(left[3]), list(right[3]))
    print(f"{len(cases) - len(failures)}/{len(cases)} launch comparisons passed")
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("--k1", type=Path, default=ROOT / "bin/red-k1")
    args = parser.parse_args()
    compare(args.red.resolve(), args.k1.resolve(), CASES)
