"""Find in Files through live session clients, including preview, history and exact saves."""

import argparse
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from git_dashboard import settle
from terminal_views import difference, grid, styled_cells
from welcome import BINARY, first_launch


SOURCE = ('fn garden() {\n    let 種 = "Orchid orchid";\n    let flower = "🌺 orchid blossom";\n'
          '    // orchid\n}\n')
OPEN = ":ProjectSearch\r"
ESC = "\x1b"
DOWN, UP, F1, F4, F6 = ESC + "[B", ESC + "[A", ESC + "OP", ESC + "OS", ESC + "[17~"
BASE = [OPEN, "orchid", DOWN, UP, ESC + "p", F4, ESC]
CASES = {
    "normal": (96, 24, [], BASE),
    "click-help": (96, 24, [], [OPEN, "orchid", ESC+"[<0;80;20M", ESC+"[<0;80;20m", ESC, ESC]),
    "click-reset": (96, 24, [], [OPEN, "orchid", ESC+"h", ESC+"[<0;72;20M", ESC+"[<0;72;20m", ESC]),
    "click-result": (96, 24, [], [OPEN, "orchid", ESC+"[<0;23;13M", ESC+"[<0;23;13m", ESC]),
    "wheel": (96, 24, [], [OPEN, "orchid", ESC+"[<65;20;13M", ESC+"[<64;20;13M", ESC]),
    "hidden": (128, 29, [], [OPEN, "bluebell", ESC+"h", F6, ESC]),
    "ignored": (110, 25, [], [OPEN, "crocus", ESC+"i", F6, ESC]),
    "outside": (107, 26, [], [OPEN, "magnolia", ESC+"f", F6, ESC]),
    "outside-open": (117, 31, [], [OPEN, "magnolia", ESC+"f", "\r"]),
    "outside-dir-open": (128, 32, [], [OPEN, "magnolia", ESC+"f", "\r"]),
    "outside-dir": (97, 26, [], [OPEN, "magnolia", ESC+"f", ESC+"f", ESC]),
    "delete-word": (103, 23, [], [OPEN, "orchid grass", ESC+"\x7f", ESC]),
    "rapid": (95, 27, [], [OPEN, "orchid", DOWN, "z", "\x7f", ESC]),
    "endpoints": (126, 37, [], [OPEN, "orchid", UP, "\x0e", "\x0a", DOWN, "\x0b", ESC]),
    "shortcut": (96, 24, [], [" g", "orchid", DOWN, ESC]),
    "burst": (106, 26, [], [" gorchid", ESC, " gOrchid", ESC]),
    "command-burst": (94, 28, [], [OPEN+"orchid", ESC, OPEN+"orchid", ESC]),
    "choose": (114, 29, [], [" gorchid", "\r"]),
    "vertical": (158, 33, [], [OPEN, "orchid", DOWN, "\x16"]),
    "horizontal": (124, 39, [], [" gorchid", DOWN, "\x13"]),
    "history": (124, 30, [], [OPEN, "orchid", "\r", OPEN, "flower", "\x08", "\x0c", ESC]),
    "help-run": (133, 36, [], [OPEN, "orchid", F1, "/toggle hidden", "\r", "\r", ESC]),
    "help-all": (119, 29, [], [OPEN, F1, "\t", "\t", ESC, ESC]),
    "typing": (88, 24, [], [" g", "x", "y", "\x7f", "\x7f", "Orchid", ESC]),
    "preview-off": (134, 35, [], [OPEN, "orchid", DOWN, F4, "\r"]),
    "paste": (118, 28, [], [OPEN, "\x1b[200~orchid\x1b[201~", ESC]),
    "cancelled": (118, 28, [], [OPEN, "orchi"+ESC, "u", ":w\r"]),
    "wide": (136, 35, [], BASE),
    "narrow": (62, 18, [], BASE),
    "short": (80, 10, [], BASE),
    "side-by-side": (100, 22, [], BASE),
    "stacked": (99, 22, [], BASE),
    "top": (96, 25, ["picker.input_position=top"], BASE),
    "wide-top": (137, 36, ["picker.input_position=top"], BASE),
    "ascii": (104, 26, [], BASE),
    "unicode-icons": (126, 27, [], BASE),
    "no-icons": (120, 31, [], BASE),
    "light": (108, 29, ["theme=red-light.json"], BASE),
    "helix": (91, 22, ["editing_model=helix"], BASE),
    "error": (112, 26, [], [OPEN, "[", ESC + "r", "\x7f", "Z", ESC]),
    "badges": (96, 24, [], [OPEN, "orchid", ESC+"h", ESC+"i", ESC+"f", ESC+"r", F6, "\x05", "\x05", ESC]),
    "persist": (134, 32, [], [OPEN, ESC+"r", ESC+"i", ESC, OPEN, F6, ESC]),
    "many": (107, 26, [], [OPEN, "orchid", "\x0e", "\x06", "\x02", "\x04", "\x15", ESC]),
    "scroll": (83, 20, [], [OPEN, "orchid", ESC+"[6~", ESC+"[5~", "\x10", ESC]),
    "clip": (90, 20, [], [OPEN, "orchid", DOWN, ESC]),
    "unicode": (117, 35, [], [OPEN, "🌺", "\x7f", "種", ESC]),
    "help": (132, 36, [], [OPEN, "orchid", F1, ESC, ESC]),
    "empty": (90, 30, [], [OPEN, "missing", ESC]),
    "export": (96, 24, [], [OPEN, "orchid", "\x11", ESC]),
    "resize": (101, 28, [], [OPEN, "orchid", DOWN, (70, 20), (140, 31), ESC]),
}


def setup(root, reference, case):
    cfg = root / ("config/red" if reference else "config/red-k1")
    cfg.mkdir(parents=True)
    icon = {"ascii": "ascii", "unicode-icons": "unicode", "no-icons": "none"}.get(case)
    (cfg / "config.toml").write_text(f"[picker.icons]\nstyle='{icon}'\n" if icon else "")
    (root / ".ignore").write_text("config/\nstate/\ncache/\ndata/\nomit\n")
    (root / ".secret").write_text("bluebell\n")
    (root / "omit").write_text("crocus\n")
    if case.startswith("outside"):
        other = root.parent / "other"
        other.mkdir(exist_ok=True)
        (other / "notes.txt").write_text("before\n花 magnolia\nafter\n")
        if case in ("outside", "outside-open"):
            (root / "alias.txt").symlink_to(other / "notes.txt")
        else:
            (root / "linked").symlink_to(other, target_is_directory=True)
    (root / "src").mkdir()
    text = SOURCE
    if case in ("many", "scroll"):
        text = "".join(f"let v{i} = \"orchid {i}\";\n" for i in range(1, 72))
    elif case == "clip":
        text = 'let s = "🌺' + "x" * 80 + 'orchid";\n// orchid\n'
    (root / "src/sample.rs").write_text(text)
    return text


def run(exe, reference, case, home):
    cols, rows, options, steps = CASES[case]
    frames, saves = [], []
    with first_launch(exe, reference, home=home, options=options, expect_welcome=False,
                      prepare=lambda root, env: setup(root, reference, case)) as (ed, cfg):
        ed.sees("untouched")
        source = home / "src/sample.rs"
        initial = source.read_bytes()
        ed.resize(cols, rows)
        settle(ed, 0.14)
        for i, step in enumerate(steps):
            if isinstance(step, tuple):
                ed.resize(*step)
            else:
                ed.send(step, frame=False)
            if step == OPEN or step == " g":
                ed.sees("Find in Files")
            elif isinstance(step, str) and step.lower().endswith("orchid"):
                ed.sees("matches")
            elif step in ("\r", "\x16", "\x13") and case != "help-run":
                if case.startswith("outside"):
                    ed.wait(lambda: "Find in Files" not in ed.screen and "花 magnolia" in ed.screen)
                else:
                    ed.wait(lambda: "Find in Files" not in ed.screen and "sample.rs" in ed.screen)
            elif step == ":w\r":
                ed.saved(home / "demo.txt")
                saves.append((home / "demo.txt").read_bytes())
                assert saves[-1] == b"untouched\n"
            settle(ed, 0.21 if isinstance(step, str) and len(step) <= 2 else 0.13)
            if case == "rapid" and step in ("z", "\x7f"):
                # Record the in-flight state at the original sample time.
                # Compare only once this exact query has produced its rows.
                if "Searching (" in ed.screen:
                    print("Rust" if reference else "K1", "search pending at 210 ms", repr(step))
                if step == "z":
                    ed.wait(lambda: "orchidz" in ed.screen and "0 matches" in ed.screen)
                else:
                    ed.wait(lambda: "orchidz" not in ed.screen and "orchid" in ed.screen
                            and "sample.rs" in ed.screen and "Searching (" not in ed.screen)
            frames.append((*grid(ed), styled_cells(ed)))
        if case in ("choose", "vertical", "horizontal", "preview-off"):
            token = b"Orchid" if case == "choose" else b"orchid blossom"
            changed = initial.replace(token, b"!" + token, 1)
            for keys, expected in [("i!", None), (ESC, None), (":w\r", changed),
                                   ("u", None), (":w\r", initial)]:
                ed.send(keys, frame=False)
                if expected is not None:
                    ed.saved(source)
                    saves.append(source.read_bytes())
                    assert saves[-1] == expected, (case, keys, saves)
                settle(ed, 0.09)
                frames.append((*grid(ed), styled_cells(ed)))
        if case.startswith("outside"):
            assert (home.parent / "other/notes.txt").read_text() == "before\n花 magnolia\nafter\n"
        assert source.read_bytes() == initial
    return frames, saves


def compare(red, cases):
    failures = frames = saved = 0
    for case in cases:
        with tempfile.TemporaryDirectory(prefix="rk-find-", dir="/tmp") as tmp:
            home = Path(tmp).resolve() / "project"
            expected, original = run(red, True, case, home)
            home.rename(home.with_name("reference"))
            actual, writes = run(BINARY, False, case, home)
            assert original == writes, (case, original, writes)
            saved += len(writes)
            for i, (before, after) in enumerate(zip(expected, actual, strict=True)):
                frames += 1
                if diff := difference(before, after):
                    failures += 1
                    step = (CASES[case][-1] + ["i!", ESC, ":w", "u", ":w"])[i]
                    print(f"{case} {i + 1} {step!r}: {diff}")
    print(f"{frames - failures}/{frames} styled Find in Files screens matched, {saved} exact saves.")
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    args = parser.parse_args()
    compare(args.red.resolve(), args.cases or CASES)
