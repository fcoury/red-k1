"""Compare cross-file Explore navigation in an isolated two-commit Git project."""

import argparse
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from welcome import BINARY, first_launch

SOURCE = "fn main() {\n    let item = ask();\n    ask();\n}\n"
LIB = "pub struct Answer;\n\npub fn ask() -> Answer { Answer }\n"


def fixture(root, env):
    def git(*args):
        subprocess.run(
            ["git", "-c", "init.defaultBranch=main", "-c", "commit.gpgsign=false",
             "-c", "core.hooksPath=/dev/null", "-c", "user.name=Fixture",
             "-c", "user.email=fixture@example.invalid", *args],
            env=env, cwd=root, check=True, stdout=subprocess.DEVNULL,
        )

    (root / ".gitignore").write_text("config/\nstate/\ncache/\ndata/\nignored/\n")
    (root / "lib.rs").write_text(LIB)
    (root / "examples").mkdir()
    (root / "examples/use.rs").write_text("fn check() { ask(); }\n")
    git("init", "-q")
    git("add", "main.rs", "lib.rs", "examples/use.rs")
    git("commit", "-qm", "First revision")
    (root / "lib.rs").write_text(LIB + "// updated\n")
    git("add", "lib.rs")
    git("commit", "-qm", "Change just the library")
    for folder in ["ignored", "vendor", "target", ".hidden"]:
        (root / folder).mkdir()
        (root / folder / "other.rs").write_text("fn ask() { ask(); }\n")
    (root / "scratch.rs").write_text("fn extra() { }\n")


def run(exe, reference):
    with first_launch(exe, reference, name="main.rs", content=SOURCE, prepare=fixture) as (ed, _):
        ed.send("q")
        ed.send(" eej15l")
        ed.sees("ask  call")
        ed.sees("No definition")
        ed.send(" eR")
        ed.sees("Indexing project")
        ed.wait(lambda: "Indexed 4 project files." in ed.screen, timeout=12)
        ed.sees("lib.rs:3  fn  3")
        ed.sees("1 use.rs")
        for keys, file, pos, expected in [
            (" ed", "lib.rs", "3:8", "→ ask"),
            (" et", "lib.rs", "1:12", "→ Answer"),
            (" eb", "lib.rs", "3:8", "trail · ask"),
            (" eb", "main.rs", "2:16", "trail · ask"),
            (" ej", "main.rs", "3:5", "→ ask"),
            (" ej", "use.rs", "1:14", "→ ask"),
            (" ek", "main.rs", "3:5", "→ ask"),
        ]:
            ed.send(keys)
            ed.sees(expected)
            ed.wait(lambda: file in ed.lines[25] and pos in ed.lines[25])
        ed.send(":explore pr HEAD~1\r")
        ed.sees("Indexing review")
        ed.wait(lambda: "Indexed 1 review file." in ed.screen, timeout=12)
        ed.sees("REVIEW")
        ed.sees("+1 −0")
        ed.send(" es")
        ed.sees("DIM  REVIEW")
        ed.send(" ep")
        ed.sees("Review scope off.")
        assert "REVIEW" not in ed.screen
        ed.send(" eq")
        ed.sees("Code explore off.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    args = parser.parse_args()
    run(args.red.resolve(), True)
    print("Rust reference passed.", flush=True)
    run(BINARY, False)
    print("Both sessions matched project and review scopes, cross-file references and the trail.")
