"""Check Lua's file_workspace result and the tree that consumes it."""

import argparse
import json
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from git_dashboard import git, settle
from terminal_views import difference, grid, styled_cells
from welcome import BINARY, first_launch

# Expected workspace relative to the editor's working directory.
CASES = {
    "checkout": ".",
    "nested": "repo",
    "worktree": "repo",
    "checkout-first": ".",
    "markers": "repo/sub",
    "missing-server": "repo/sub/src",
    "disabled": "repo/sub/src",
    "unknown": "repo/sub/src",
    "fallback": ".",
    "elsewhere": "../elsewhere/sub/src",
    "other-checkout": "../elsewhere",
    "unnamed": None,
}

PLUGIN = """
local red = require("red")
red.command { name = "CheckFileRoot", run = function()
    local workspace = red.config.get("file_workspace")
    red.storage.set("context", workspace)
    red.ui.message("inspected file workspace")
end }
"""


def run(exe, reference, home, case):
    outside = case in ("elsewhere", "other-checkout")
    repo = "../elsewhere" if outside else "repo"
    filename = "main.notes" if case == "unknown" else "main.py"
    name = f"{repo}/sub/src/{filename}"

    def prepare(root, env):
        project = (root / repo).resolve()
        if case in ("checkout", "nested", "checkout-first", "other-checkout", "worktree"):
            git(root, env, "init", "-q", "-b", "outer")
            # A K1 owner stores its own preferences in the state directory.
            (root / ".git/info/exclude").write_text("/state/\n/config/\n/cache/\n/data/\n")
        if case in ("nested", "other-checkout"):
            git(project, env, "init", "-q", "-b", "inner")
        if case == "worktree":
            # Use a real checkout whose .git entry is a file.
            git(project, env, "init", "-q", "--separate-git-dir", str(root / ".git/nested"))
            assert (project / ".git").is_file()
        if case in ("markers", "checkout-first", "disabled", "missing-server"):
            (project / "pyproject.toml").touch()
            (project / "sub/setup.py").touch()
        if case in ("checkout", "nested", "worktree", "other-checkout", "checkout-first"):
            # Git collapses a wholly untracked directory into one entry.
            # Track a descendant so the sibling has its own visible badge.
            git(project, env, "add", "--", f"sub/src/{filename}")
            git(project, env, "commit", "-qm", "track the active document")
        (project / "sibling.txt").write_text("peer\n")
        cfg = root / ("config/red" if reference else "config/red-k1")
        cfg.mkdir(parents=True)
        (cfg / "empty.json").write_text("[]")
        plugin = cfg / "scope.lua"
        plugin.write_text(PLUGIN)
        (cfg / "config.toml").write_text(f"[plugins]\nscope={json.dumps(str(plugin))}\n")

    options = ["key_hints.enabled=false"]
    if case != "disabled":
        options.append("lsp.enabled=true")
    if case in ("markers", "checkout-first", "fallback", "elsewhere", "disabled"):
        driver = Path(__file__).resolve().parents[1] / "service_fixture.py"
        cfg = home / ("config/red" if reference else "config/red-k1")
        args = [str(driver), str(cfg / "lsp.log"), str(cfg / "empty.json")]
        options.extend([f"lsp.servers.python.command={json.dumps(sys.executable)}",
                        f"lsp.servers.python.args={json.dumps(args)}"])
    with first_launch(exe, reference, name=name, home=home, prepare=prepare,
                      expect_welcome=False, options=options) as (ed, cfg):
        ed.sees("untouched")
        if case in ("markers", "fallback", "checkout-first", "elsewhere"):
            log = cfg / "lsp.log"
            ed.wait(lambda: log.exists() and "textDocument/didOpen" in log.read_text())
        settle(ed, 0.20)
        if case == "unnamed":
            ed.send(":enew\r")
            ed.wait(lambda: "untouched" not in ed.screen)
        ed.send(":CheckFileRoot\r", frame=False)
        ed.sees("inspected file workspace")
        if reference:
            data = json.loads((cfg / "preferences.json").read_bytes())["plugin_storage"]["scope:context"]
        else:
            data = json.loads((home / "state/red-k1/plugin-scope.context.json").read_bytes())
        root = home.resolve()
        expected = None if case == "unnamed" else {
            "cwd": str(root), "file": str((root / name).resolve()), "root": str((root / CASES[case]).resolve())
        }
        assert data == expected, (case, exe, data, expected)
        if case in ("missing-server", "disabled"):
            assert not (cfg / "lsp.log").exists()
        frames = []
        for step in (":NeoTreeFileWorkspace\r", "k", "j", "q"):
            ed.send(step, frame=False)
            if step.startswith(":"):
                ed.wait(lambda: " " in ed.screen and ed.cursor is None, timeout=8)
                if case in ("checkout", "nested", "worktree", "other-checkout", "checkout-first"):
                    # The root, nested directories and Git badges arrive independently.
                    ed.wait(lambda: any("sibling.txt" in s and "" in s for s in ed.lines.values()), timeout=8)
            settle(ed, 0.4 if step.startswith(":") else 0.2)
            frames.append((*grid(ed), styled_cells(ed)))
        return frames


def compare(red, cases):
    count = failed = 0
    for case in cases:
        with tempfile.TemporaryDirectory(prefix="rk-file-workspace-", dir="/tmp") as tmp:
            folder = Path(tmp).resolve()
            project = folder / "project"
            expected = run(red, True, project, case)
            project.rename(folder / "reference")
            if (folder / "elsewhere").exists():
                (folder / "elsewhere").rename(folder / "original-elsewhere")
            actual = run(BINARY, False, project, case)
            for i, (a, b) in enumerate(zip(expected, actual, strict=True)):
                count += 1
                if diff := difference(a, b):
                    print(case, i, diff)
                    failed += 1
    print(f"{count-failed}/{count} styled file workspace screens, {len(cases)} matching Lua results.")
    return failed == 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    args = parser.parse_args()
    if not compare(args.red.resolve(), args.cases or CASES):
        raise SystemExit(1)
