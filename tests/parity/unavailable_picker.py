"""Verify that a missing picker cannot run a filter as commands (Red #547)."""

import argparse
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from git_dashboard import settle
from welcome import BINARY, first_launch

ORIGINAL = b"untouched\nsecond\n"
ESC = "\x1b"
# The first four cases verify the pinned Rust loss separately, including
# its exact saved bytes and undo. Exercise the same guard on other inputs.
CASES = {
    "theme": (" t", "dd", b"second\n"),
    "buffer": (" b", "dd", b"second\n"),
    "invalid-theme": (" t", "dd", b"second\n"),
    "invalid-filter": (" t", "broken", b"ontouched\nsecond\n"),
    "invalid-buffer": (" b", "dd", None),
    "ctrl-j": ("\n", "dd", None),
    "ex-theme": (":ThemeBrowser\r", "dd", None),
    "ex-buffer": (":BufferPicker\r", "dd", None),
    "helix-theme": (" t", "d", None),
    "helix-buffer": (" b", "d", None),
    "remap": ("\x1b[17~", "dd", None),
    "slow": (" b", "", None),
}


def run(exe, reference, root, name):
    trigger, keys, loss = CASES[name]
    malformed = name.startswith("invalid-")
    helix = name.startswith("helix-")
    settings = "bad=[" if malformed else 'disabled_plugins=["theme_browser","buffer_picker"]\n'
    if name == "remap":
        settings += '[keys.normal]\nF6={PluginCommand="ThemeBrowser"}\n'

    def prepare(folder, _):
        cfg = folder / ("config/red" if reference else "config/red-k1")
        cfg.mkdir(parents=True)
        (cfg / "config.toml").write_text(settings)

    options = ["editing_model=helix"] if helix else []
    with first_launch(
        exe,
        reference,
        home=root,
        prepare=prepare,
        options=options,
        expect_welcome=False,
        content=ORIGINAL.decode(),
    ) as (ed, cfg):
        file = root / "demo.txt"

        def saved():
            if not malformed:
                ed.saved(file)
                return
            # The configuration warning occupies part of the save row.
            row = lambda: ed.lines.get(ed.rows, "")
            ed.wait(lambda: row().startswith('✓ "') and "needs attention" in row())
            assert str(file.resolve()) in row(), row()

        if malformed:
            ed.sees("Configuration diagnostics")
            ed.send(ESC, frame=False)
            ed.wait(lambda: "Configuration diagnostics" not in ed.screen)
        ed.sees("untouched")
        ed.send(trigger + keys, frame=False)
        settle(ed, 0.24)
        if not reference:
            ed.sees("Esc to resume")
            for step in ("dd", "\x1b[200~x<Esc>dd\x1b[201~", ":w!\r", "iOops"):
                ed.send(step, frame=False)
                settle(ed, 0.09)
                assert "Esc to resume" in ed.screen and "untouched" in ed.screen, ed.screen
                assert file.read_bytes() == ORIGINAL
        ed.send(ESC, frame=False)
        settle(ed, 0.12)
        ed.send(":w!\r", frame=False)
        saved()
        assert file.read_bytes() == (loss if reference else ORIGINAL), (name, file.read_bytes())
        if not reference:
            assert "Esc to resume" not in ed.screen
            ed.send("d" if helix else "x", frame=False)
            settle(ed, 0.1)
            ed.send(":w!\r", frame=False)
            saved()
            assert file.read_bytes() == ORIGINAL[1:], (name, file.read_bytes())
        ed.send("u", frame=False)
        settle(ed, 0.12)
        ed.send(":w!\r", frame=False)
        saved()
        assert file.read_bytes() == ORIGINAL
        assert (cfg / "config.toml").read_text() == settings


def compare(red, names):
    reproduced = 0
    for name in names:
        with tempfile.TemporaryDirectory(dir="/tmp", prefix="rk-blocked-") as tmp:
            if CASES[name][2] is not None:
                run(red, True, Path(tmp) / "original", name)
                reproduced += 1
            run(BINARY, False, Path(tmp) / "port", name)
    print(
        f"{reproduced} Rust reproductions, {len(names)} protected workflows with exact saves and undo."
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("cases", nargs="*")
    args = parser.parse_args()
    compare(args.red.resolve(), args.cases or CASES)
