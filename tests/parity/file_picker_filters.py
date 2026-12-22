"""Check per-checkout picker filters across separate owners and subdirectories."""

import argparse
import hashlib
import json
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from find_files import OPEN, ESC, TOGGLE, F6, BINARY, first_launch, git, settle, grid, styled_cells, difference


def run(exe, reference, parent):
    shared = parent / "settings"
    cfg = shared / ("red" if reference else "red-k1")
    cfg.mkdir(parents=True)
    (cfg / "config.toml").touch()
    project, linked = parent / "repo", parent / "linked"
    env = {"PATH": "/usr/bin:/bin", "HOME": str(parent), "GIT_CONFIG_NOSYSTEM": "1",
           "GIT_AUTHOR_DATE": "2025-01-01T00:00:00Z", "GIT_COMMITTER_DATE": "2025-01-01T00:00:00Z"}
    git(parent, env, "init", "-q", "-b", "main", "repo")
    git(project, env, "commit", "-qm", "empty", "--allow-empty")
    git(project, env, "worktree", "add", "-q", "--detach", str(linked))
    for root in [project, linked]:
        (root / "src").mkdir()
        (root / "src/.hidden.txt").write_text("inside\n")
        (root / ".hidden.txt").write_text("root\n")

    def prepare(home, env):
        # Only the checkout filters need to survive another first_launch.
        # Park the prior session's general preferences with its other data.
        prefs = cfg / "preferences.json"
        if prefs.exists():
            prefs.rename(home / "prior-preferences.json")
        (home / "config").symlink_to(shared, target_is_directory=True)

    frames = []
    steps = [(project / "src", False, TOGGLE), (project, True, None), (linked, False, TOGGLE),
             (project / "src", True, F6), (linked / "src", True, None), (project, False, None)]
    for n, (directory, expanded, toggle) in enumerate(steps):
        with first_launch(exe, reference, name=directory / "source.txt", workspace=directory,
                          home=parent / f"home-{n}", prepare=prepare, expect_welcome=False) as (ed, _):
            ed.sees("untouched")
            ed.send(OPEN, frame=False)
            ed.sees("Find Files")
            for key in ([None, toggle] if toggle else [None]):
                if key:
                    ed.send(key, frame=False)
                    expanded = not expanded
                settle(ed, 0.21)
                ed.wait(lambda: "Scanning..." not in ed.screen and "source.txt" in ed.screen)
                assert ("+hidden" in ed.screen) == ("+ignored" in ed.screen) == expanded, ed.screen
                assert (".hidden.txt" in ed.screen) == expanded
                frames.append((*grid(ed), styled_cells(ed)))
            ed.send(ESC, frame=False)
            ed.wait(lambda: "Find Files" not in ed.screen)
    files = {p.name: json.loads(p.read_bytes()) for p in (cfg / "picker-filters").glob("*")}
    assert files == {
        hashlib.sha256(bytes(root)).hexdigest() + "-files.json": dict(hidden=enabled, ignored=enabled)
        for root, enabled in [(project, False), (linked, True)]
    }, files
    return frames


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(dir="/tmp", prefix="rk-slots-") as tmp:
        fixture = Path(tmp).resolve() / "test"
        before = run(args.red.resolve(), True, fixture)
        fixture.rename(fixture.with_name("red"))
        after = run(BINARY, False, fixture)
        for i, (a, b) in enumerate(zip(before, after, strict=True)):
            assert not (diff := difference(a, b)), (i, diff)
        print(f"{len(after)} matching screens across six launches and two independent filter files.")
