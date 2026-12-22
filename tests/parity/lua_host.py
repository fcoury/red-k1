"""Load a local Lua command in an isolated editor and inspect its own results."""

import json
from contextlib import contextmanager
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from welcome import first_launch, BINARY
from git_dashboard import settle
from terminal_views import difference, grid, styled_cells


@contextmanager
def with_plugin(exe, reference, home, plugin, *, options=(), settings="", content="untouched\n",
                name="sample.txt", setup=None, files=None, extra_env=None, check_early_prefs=None):
    def prepare(folder, env):
        cfg = folder / ("config/red" if reference else "config/red-k1")
        cfg.mkdir(parents=True)
        script = cfg / "observe.lua"
        script.write_text(plugin)
        (cfg / "config.toml").write_text(f"{settings}\n[plugins]\nobserve={json.dumps(str(script))}\n")
        if setup:
            setup(folder / "work", cfg)

    with first_launch(exe, reference, workspace="work", name="work/" + name, home=home, content=content,
                      options=["key_hints.enabled=false", *options], startup_args=files, extra_env=extra_env,
                      expect_welcome=False, prepare=prepare, check_early_prefs=check_early_prefs) as (ed, cfg):
        ed.sees("NORMAL" if "editing_model=helix" not in options else "NOR")
        settle(ed, 0.18)

        def recorded(key):
            path = cfg / "preferences.json" if reference else home / f"state/red-k1/plugin-observe.{key}.json"
            # Red can be partway through rewriting preferences. Keep the
            # complete read that contains the requested callback result.
            found = []

            def published():
                try:
                    data = json.loads(path.read_bytes())
                except (FileNotFoundError, json.JSONDecodeError, UnicodeDecodeError):
                    return False
                if reference:
                    storage = data.get("plugin_storage", {})
                    if f"observe:{key}" not in storage:
                        return False
                    data = storage[f"observe:{key}"]
                found.append(data)
                return True

            ed.wait(published, timeout=10)
            return found[0]

        yield ed, recorded


def frame(ed):
    return (*grid(ed), styled_cells(ed))


def offline_rejection(exe, root, source, command):
    plugin = root / "offline.lua"
    plugin.write_text(source)
    result = subprocess.run(
        [exe, "plugin", "try", plugin, command, "--json"], text=True, capture_output=True,
        cwd=root, env={"HOME": str(root), "XDG_CONFIG_HOME": str(root), "PATH": "/usr/bin:/bin"}, timeout=10,
    )
    assert result.returncode and "requires a live service" in result.stderr, result
    return result.returncode, result.stdout, result.stderr


def check_live_only(red, root, source, command):
    expected = offline_rejection(red, root, source, command)
    assert offline_rejection(BINARY, root, source, command) == expected, command
