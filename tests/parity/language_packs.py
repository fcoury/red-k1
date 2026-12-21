"""Exercise the editor package manager with a local pack and unavailable catalog."""

import argparse
from pathlib import Path
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from welcome import BINARY, first_launch

MANIFEST = """[plugin]
id="sample-language"
name="Sample"
version="0.1.0"
red_api="^0.23.0"

[languages.extra]
extensions=["extra"]
comment="# %s"

[languages.extra.grammar]
builtin="json"
"""


def run(exe, reference):
    # An invalid catalog scheme exercises the retry path without making
    # an HTTP request. The local package works independently of the catalog.
    env = {"RED_PLUGIN_CATALOG_URL": "file:///invalid-catalog"}
    with first_launch(exe, reference, name="demo.extra", content="{}\n", extra_env=env) as (ed, cfg):
        root = cfg.parent.parent
        folder = root / "testing"
        folder.mkdir()
        manifest = folder / "red-plugin.toml"
        manifest.write_text(MANIFEST)

        def verify(state):
            deadline = time.monotonic() + 10
            while True:
                ed.pump()
                output = subprocess.run(
                    [exe, "plugin", "list"], cwd=root, env=ed.env,
                    timeout=8, check=True, capture_output=True, text=True,
                ).stdout
                line = next((s for s in output.splitlines() if s.startswith("sample-language")), "")
                if (state is None and not line) or (state and state in line.split()):
                    return
                if time.monotonic() > deadline:
                    raise AssertionError((state, output, ed.screen))
                time.sleep(0.05)

        def finished():
            # The command may complete between two headless frames. Close
            # any completion picker before reopening from the file.
            until = time.monotonic() + 0.4
            while time.monotonic() < until:
                ed.pump()
            for _ in range(2):
                ed.send("\x1b", frame=False)
                until = time.monotonic() + 0.16
                while time.monotonic() < until:
                    ed.pump()
            ed.wait(lambda: "Language packs" not in ed.screen)

        def open_manager():
            ed.send(":plugins\r")
            ed.sees("Language packs")
            ed.sees("Add custom source")
            ed.send("Sample")
            ed.sees("Sample")
            ed.send("\r")
            ed.sees("Filter actions")
            ed.sees("Check for updates")
            ed.sees("Remove language pack")

        ed.send("q")
        ed.send(":plugins list\r")
        ed.sees("usage: plugins")
        ed.send(":plugins\r")
        ed.sees("Language packs")
        ed.send("custom\r")
        ed.sees("GitHub owner/repo[@ref] or local path")
        ed.send("./testing")
        ed.send("\x1b")
        ed.wait(lambda: "owner/repo" not in ed.screen)
        verify(None)
        ed.send(":plugins\r")
        ed.sees("Language packs")
        ed.send("custom\r")
        ed.sees("GitHub owner/repo[@ref] or local path")
        ed.send("./testing\r")
        verify("enabled")
        for query, state in (("disable", "disabled"), ("enable", "enabled"), ("remove", None)):
            finished()
            open_manager()
            ed.send(query)
            ed.send("\r")
            verify(state)
        assert manifest.read_text() == MANIFEST
        assert not (cfg / "trusted-grammars.json").exists()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    args = parser.parse_args()
    run(args.red.resolve(), True)
    print("Reference passed.", flush=True)
    run(BINARY, False)
    print("Both managers installed, disabled, enabled and removed a local pack without a catalog.")
