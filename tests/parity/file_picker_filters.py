"""Check per-checkout picker filters across separate owners and subdirectories."""

import argparse
import hashlib
import json
import re
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from find_files import OPEN, ESC, TOGGLE, F6, BINARY, first_launch, git, settle, grid, styled_cells, difference
from project_search import OPEN as SEARCH


def check_result_target(ed, directory, expanded):
    # Rust publishes the first row from a parallel walk. Compare all
    # matching paths, then edit the row this particular launch selected.
    files = {p.relative_to(directory): p.read_bytes() for p in directory.rglob("*.txt")
             if ".git" not in p.parts and (expanded or not p.name.startswith("."))}
    ed.send(SEARCH, frame=False)
    ed.sees("Find in Files")
    ed.send("untouched", frame=False)
    ed.sees(f"{len(files)} matches")
    rows = ed.screen.splitlines()
    shown = []
    for row in rows:
        match = re.search(r"(\.hidden\.txt|source\.txt) (src/)?:1:1\s+(untouched[^│]*)│", row)
        if match:
            path = Path(match[2] or "") / match[1]
            assert match[3].strip() == files[path].decode().strip()
            shown.append(path)
    assert sorted(shown) == sorted(files), ed.screen
    selected = next(row for row in rows if "│›" in row and ":1:1" in row)
    target = directory / shown[0]
    assert target.name in selected and ("src/" in selected) == (shown[0].parent == Path("src"))
    preview = rows[next(i for i, row in enumerate(rows) if "Find in Files" in row) + 1]
    assert preview.split("│")[1].strip() == files[shown[0]].decode().strip()
    ed.send("\r", frame=False)
    ed.wait(lambda: "Find in Files" not in ed.screen and target.name in ed.screen)
    for prefix in (b"!", b""):
        if prefix:
            ed.send("i!", frame=False)
            ed.wait(lambda: "INSERT" in ed.screen and "!untouched" in ed.screen)
            ed.send(ESC, frame=False)
            ed.sees("NORMAL")
        else:
            ed.send("u", frame=False)
            ed.wait(lambda: "!untouched" not in ed.screen)
        ed.send(":w\r", frame=False)
        ed.saved(target)
        for path, original in files.items():
            expected = prefix + original if path == shown[0] else original
            assert (directory / path).read_bytes() == expected, path
    return tuple(shown)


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
        (root / "src/.hidden.txt").write_text("untouched inside\n")
        (root / ".hidden.txt").write_text("untouched root\n")

    def prepare(home, env):
        # Only the checkout filters need to survive another first_launch.
        # Park the prior session's general preferences with its other data.
        prefs = cfg / "preferences.json"
        if prefs.exists():
            prefs.rename(home / "prior-preferences.json")
        (home / "config").symlink_to(shared, target_is_directory=True)

    frames, results = [], []
    steps = [
        (OPEN, project / "src", False, TOGGLE), (OPEN, project, True, None),
        (OPEN, linked, False, TOGGLE), (OPEN, project / "src", True, F6),
        (OPEN, linked / "src", True, None), (OPEN, project, False, None),
        # The two kinds must remember different choices in each checkout.
        (SEARCH, linked / "src", False, TOGGLE), (SEARCH, linked, True, None),
        (SEARCH, project, False, TOGGLE), (SEARCH, linked / "src", True, F6),
        (SEARCH, project / "src", True, None), (SEARCH, linked, False, None),
        (OPEN, linked, True, None), (OPEN, project, False, None),
    ]
    for n, (command, directory, expanded, toggle) in enumerate(steps):
        with first_launch(exe, reference, name=directory / "source.txt", workspace=directory,
                          home=parent / f"home-{n}", prepare=prepare, expect_welcome=False) as (ed, _):
            ed.sees("untouched")
            title = "Find Files" if command == OPEN else "Find in Files"
            ed.send(command, frame=False)
            ed.sees(title)
            if command == SEARCH:
                ed.send("inside", frame=False)
                ed.sees("matches")
            for key in ([None, toggle] if toggle else [None]):
                if key:
                    ed.send(key, frame=False)
                    expanded = not expanded
                settle(ed, 0.21)
                if command == SEARCH:
                    ed.sees(f"{int(expanded)} matches")
                else:
                    ed.wait(lambda: "Scanning..." not in ed.screen and "source.txt" in ed.screen)
                assert ("+hidden" in ed.screen) == ("+ignored" in ed.screen) == expanded, ed.screen
                assert (".hidden.txt" in ed.screen) == expanded
                frames.append((*grid(ed), styled_cells(ed)))
            ed.send(ESC, frame=False)
            ed.wait(lambda: title not in ed.screen)
            if command == SEARCH:
                results.append(check_result_target(ed, directory, expanded))
    files = {p.name: json.loads(p.read_bytes()) for p in (cfg / "picker-filters").glob("*")}
    expected = {}
    for root, enabled in [(project, False), (linked, True)]:
        key = hashlib.sha256(bytes(root)).hexdigest()
        expected[key + "-files.json"] = dict(hidden=enabled, ignored=enabled)
        expected[key + "-content.json"] = dict(hidden=not enabled, ignored=not enabled, follow=False, regex=True)
    assert files == expected, files
    return frames, results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(dir="/tmp", prefix="rk-slots-") as tmp:
        fixture = Path(tmp).resolve() / "test"
        before, first = run(args.red.resolve(), True, fixture)
        fixture.rename(fixture.with_name("red"))
        after, second = run(BINARY, False, fixture)
        for i, (a, b) in enumerate(zip(before, after, strict=True)):
            assert not (diff := difference(a, b)), (i, diff)
        reordered = sum(a != b for a, b in zip(first, second, strict=True))
        print(f"{len(after)} matching screens across 14 launches and four independent filter files.")
        print(f"{len(second)} result sets and selected edits verified. {reordered} differed in row order.")
