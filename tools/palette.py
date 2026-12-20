"""Export Red's command metadata and authoritative filter scores offline."""

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from actions import PIN


def export(source, check):
    head = subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=source, text=True
    ).strip()
    if head != PIN:
        raise ValueError(f"Use the pinned Red commit {PIN}")
    with tempfile.TemporaryDirectory(prefix="red-palette-") as tmp:
        work = Path(tmp)
        copy = work / "red"
        copy.mkdir()
        archive = work / "source.tar"
        subprocess.run(
            ["git", "archive", PIN, "-o", archive], cwd=source, check=True
        )
        subprocess.run(["tar", "-xf", archive], cwd=copy, check=True)
        with (copy / "src/command_palette.rs").open("a") as code:
            code.write("\n" + (ROOT / "tools/palette-probe.rs").read_text())
        shutil.copy2(ROOT / "runtime/plugins.json", work)
        shutil.copy2(ROOT / "runtime/actions.json", work)
        env = dict(
            os.environ, RED_K1_EXPORT=tmp, CARGO_TARGET_DIR=str(source / "target"),
            XDG_CONFIG_HOME=tmp, XDG_STATE_HOME=tmp,
        )
        subprocess.run(
            [
                "cargo", "test", "--offline", "--locked", "--lib",
                "command_palette::k1_palette_probe::export_catalog", "--", "--exact",
            ],
            cwd=copy,
            check=True,
            env=env,
        )
        for output in ("runtime/commands.json", "runtime/action-labels.json", "tests/parity/palette.json"):
            dest = ROOT / output
            data = json.loads((work / dest.name).read_text())
            if dest.name == "commands.json":
                assert len({entry["id"] for entry in data}) == 110
                print(f"{len(data)} built-ins")
            elif dest.name == "action-labels.json":
                print(f"{len(data)} action labels")
            else:
                print(f"{len(data['rows'])} palette rows, {len(data['shortcuts'])} shortcuts")
                print(f"{len(data['scores'])} reference queries")
            text = json.dumps(data, sort_keys=True, ensure_ascii=False, indent=2) + "\n"
            if tmp in text or "/Users/" in text:
                raise ValueError("Machine-specific path in output")
            if check:
                if dest.read_text() != text:
                    raise ValueError(f"{output} differs from Red")
            else:
                dest.write_text(text)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    export(args.source.resolve(), args.check)
