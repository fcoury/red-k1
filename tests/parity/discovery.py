"""Compare the top visible palette choices through the session protocol."""

import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from welcome import BINARY, first_launch

QUERIES = [
    "view logs", "logs", "wrap", "first launch", ":keys", "undo", "theme", "Ctrl-p", "Alt-x",
    "learn", "syntax", ":w", "config", "Space ?", "buffer", "save", "file new",
]


def selected(editor, query, titles):
    editor.send(" ?")
    editor.sees("Commands")
    editor.send(query)
    editor.sees("/ " + query)
    rows = [s.split("›", 1)[1].strip() for s in editor.lines.values() if "›" in s]
    rows = [s for s in rows if not s.startswith(query + " ") and s != query]
    if not rows:
        return None
    # A label can be a proper substring of another. Cropped rows are
    # reported literally instead of being accepted as a shorter name.
    return next((name for name in titles if name in rows[0]), rows[0])


def run(exe, reference):
    fixtures = json.loads(Path(__file__).with_name("palette.json").read_text())
    titles = sorted({s["label"] for s in fixtures["rows"]}, key=len, reverse=True)
    results = {}
    with first_launch(exe, reference) as (editor, folder):
        editor.send("q")
        for query in QUERIES:
            results[query] = selected(editor, query, titles)
            editor.send("\x1b")
            editor.wait(lambda: " Commands " not in editor.screen)
        editor.send(" ?wrap")
        editor.sees("Toggle line wrapping")
        editor.send("\r")
        editor.wait(lambda: " Commands " not in editor.screen)
        history = json.loads((folder / "preferences.json").read_text())
        assert history["picker_history"]["command-palette"] == ["wrap"]
        editor.send(":keys\r")
        editor.sees("Keyboard shortcuts")
        editor.sees("Editor · Normal")
        editor.send("/undo")
        editor.sees("Undo")
        editor.send("\x1bOP")
        editor.wait(lambda: "Keyboard shortcuts" not in editor.screen)
    return results


def compare(red):
    old = run(red, True)
    new = run(BINARY, False)
    issues = []
    for query, expected in old.items():
        if expected != new[query]:
            print(f"{query!r} → Red {expected!r}, K1 {new[query]!r}")
            issues.append(query)
    print(f"{len(old)-len(issues)}/{len(old)} visible choices matched. History and shortcut search passed.")
    if issues:
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    args = parser.parse_args()
    compare(args.red.resolve())
