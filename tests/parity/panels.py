"""Compare workspace-scoped NeoTree preferences, positions and temporary zoom."""

import argparse
import json
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from welcome import BINARY, first_launch

STEPS = ["\x05", *(f"\x17{op}" for op in (">", "L", "z", "z", "J", "+", "r")),
         "j", "\x1b", *(f"\x17{op}" for op in ("K", "H", "=", "l")),
         ":panel-layout-reset bogus\r", ":panel-layout-reset neotree\r"]


def run(exe, reference):
    with first_launch(exe, reference) as (ed, cfg):
        ed.send("q")
        ed.wait(lambda: "WELCOME TO RED" not in ed.screen)
        records = []
        root = str(cfg.parent.parent)
        for key in STEPS:
            ed.send(key, frame=False)
            deadline = time.monotonic() + 0.16
            while time.monotonic() < deadline:
                ed.pump()
            prefs = json.loads((cfg / "preferences.json").read_bytes())
            layout = prefs.get("panel_layouts", {}).get(root, {}).get("neotree")
            line = next(((i, text.index("untouched")) for i, text in sorted(ed.lines.items())
                         if "untouched" in text), None)
            records.append((layout, line, "ZOOM" in ed.screen, "RESIZE" in ed.screen,
                            'unknown panel "bogus"' in ed.screen))
        return records


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    args = parser.parse_args()
    old = run(args.red.resolve(), True)
    new = run(BINARY, False)
    assert old[3][1] is None and old[10][0]["side"] == "top" and old[-1][0] is None, old
    failures = 0
    for key, ref, port in zip(STEPS, old, new, strict=True):
        if ref != port:
            print(f"{key!r} Red {ref!r} vs K1 {port!r}")
            failures += 1
    print(f"{len(old) - failures}/{len(old)} dock and layout preference checks matched.")
    if failures:
        raise SystemExit(1)
