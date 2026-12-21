"""Import the public spellings and argument types of Red key actions."""

import argparse
import json
from pathlib import Path
import re
import subprocess
import tempfile
import tomllib

ROOT = Path(__file__).resolve().parents[1]
PIN = "705bf1bd203f49d99aeedd9468bad19a1ffa54bd"
TARGET = ROOT / "runtime/actions.json"


def catalog(source):
    revision = subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=source, text=True
    ).strip()
    if revision != PIN:
        raise ValueError(f"Expected the pinned Red revision {PIN}")
    text = (source / "src/action.rs").read_text()
    body = text.split("pub enum Action {", 1)[1].split("\n}", 1)[0]
    items = {}
    aliases = {}
    skipped = False
    lines = iter(body.splitlines())
    for line in lines:
        renamed = re.fullmatch(r'    #\[serde\(rename = "([^"]+)", alias = "([^"]+)"\)\]', line)
        if renamed:
            aliases[renamed[2]] = renamed[1]
            continue
        if line == "    #[serde(skip)]":
            skipped = True
            continue
        match = re.match(r"^    ([A-Z]\w*)(.*)$", line)
        if not match:
            continue
        if skipped:
            skipped = False
            continue
        name, shape = match.groups()
        name = aliases.get(name, name)
        if shape == "(":
            fields = []
            for field in lines:
                if field == "    ),":
                    break
                fields.append(field.strip().rstrip(","))
            shape = "(" + ", ".join(fields) + "),"
        if shape == ",":
            items[name] = "unit"
        elif shape == " {":
            items[name] = "record"
        elif shape.startswith("(") and shape.endswith("),"):
            items[name] = shape[1:-2]
        else:
            raise ValueError(f"Unrecognized action declaration: {line}")
    return {"actions": dict(sorted(items.items())), "aliases": aliases}


def verify(source, schema):
    items = schema["actions"]
    # Config parsing instantiates the action but never dispatches it.
    binary = source / "target/release/red"
    units = [key for key, kind in items.items() if kind == "unit"]
    units.extend(schema["aliases"])
    with tempfile.TemporaryDirectory(prefix="red-actions-") as tmp:
        root = Path(tmp)
        (root / "red").mkdir()
        body = "[keys.normal]\n" + "".join(
            f'probe{i} = "{name}"\n' for i, name in enumerate(units)
        )
        output = subprocess.check_output(
            [binary, "--print-config", "-c", body],
            cwd=tmp,
            env={"PATH": "/usr/bin:/bin", "HOME": tmp, "XDG_CONFIG_HOME": tmp},
            text=True,
            timeout=30,
        )
        keys = tomllib.loads(output)["keys"]["normal"]
        for i, name in enumerate(units):
            assert keys[f"probe{i}"] == schema["aliases"].get(name, name), name
    print(f"Red parsed {len(units)} unit spellings. {len(items)} public actions total.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    source = args.source.resolve()
    items = catalog(source)
    verify(source, items)
    # These host bindings are added when Red starts a Helix editor. They
    # are separate from the Vim bindings serialized by --print-config.
    felix = tomllib.loads((source / "src/editor/felix_bindings.toml").read_text())
    actions = (source / "src/action.rs").read_text()
    editor = (source / "src/editor.rs").read_text()
    motion = actions.split("fn is_pure_motion(", 1)[1].split("fn is_visual_inherited(", 1)[0]
    panel = editor.split("fn action_runs_from_panel(", 1)[1].split("=> true,", 1)[0]
    # EnterMode and PluginCommand are conditional. Resolve their payloads
    # against the active editor and the loaded plugin's scope in K1.
    contexts = {
        "felix": felix,
        "motions": sorted(set(re.findall(r"Action::(\w+)", motion))),
        "panel": sorted(set(re.findall(r"Action::(\w+)", panel)) - {"EnterMode"}),
    }
    assert "MoveScreenLineUp" in contexts["motions"] and "CloseWindow" in contexts["panel"]
    for path, data in ((TARGET, items), (TARGET.with_name("key-contexts.json"), contexts)):
        encoded = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
        if args.check:
            if path.read_text() != encoded:
                raise SystemExit(f"The {path.name} catalog changed")
        else:
            path.write_text(encoded)
