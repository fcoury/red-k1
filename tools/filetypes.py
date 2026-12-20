#!/usr/bin/env python3
"""Translate Red's Neovim registry data into tables for the K1 compiler.

Usage: python3 tools/filetypes.py /path/to/pinned/red
The K1 implementation owns the matching logic. No test cases feed the tables.
"""

import ast
import json
from pathlib import Path
import re
import sys


def decode(node):
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        return -decode(node.operand)
    if isinstance(node, (ast.Tuple, ast.List)):
        return [decode(item) for item in node.elts]
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
        args = [decode(arg) for arg in node.args]
        return args[0] if node.func.id in ("Some", "Under") else [node.func.id, *args]
    raise ValueError(ast.dump(node))


def record(text):
    text = text.replace("mixed!(", "Regex(").replace("Or(&[", "Or([")
    text = text.replace("{ static LINE: Pattern = ", "").replace("; &LINE }", "")
    return decode(ast.parse(text, mode="eval").body)


def condition(spec):
    kind, value, *guard = spec
    return dict(kind=kind, value=value, guard=guard[0] if guard else "")


def action(spec):
    kind, *params = spec if isinstance(spec, list) else [spec]
    result = dict(kind=kind, name="", fallback="", test=condition(["Equal", ""]))
    if kind in ("Check", "Fixed"):
        result["name"] = params[0]
    elif kind == "Or":
        result["name"] = ",".join(params[0])
        result["fallback"] = params[1]
    elif kind == "First":
        result.update(
            test=condition(params[0]), name=params[1], fallback=params[2] or ""
        )
    elif kind not in ("StripTildes", "StripExtension"):
        raise ValueError(spec)
    return result


def registry(source):
    actions, ids = [], {}

    def index(item):
        key = json.dumps(item)
        if key not in ids:
            ids[key] = len(actions)
            actions.append(action(item))
        return ids[key]

    def lookup(function):
        body = source.split(f"fn {function}(", 1)[1].split("\n}", 1)[0]
        entries = {}
        for line in body.splitlines():
            if " => " not in line or line.strip().startswith("_"):
                continue
            names, rule = line.strip().removesuffix(",").split(" => ")
            for key in names.split(" | "):
                entries[json.loads(key)] = index(record(rule))
        return [dict(key=k, index=i) for k, i in sorted(entries.items())]

    def table(name):
        body = (
            source.split(f"static {name}:", 1)[1]
            .split("= &[\n", 1)[1]
            .split("\n];", 1)[0]
        )
        for raw in body.splitlines():
            line = raw.strip().removesuffix(",")
            if line.endswith("&["):
                yield condition(record(line[1:-4]))
            elif line.startswith("("):
                yield record(line)

    def path_rules(name):
        groups = []
        for row in table(name):
            if isinstance(row, dict):
                groups.append(dict(parent=row, rules=[]))
            else:
                target, test, rule = row
                groups[-1]["rules"].append(
                    dict(target=target, test=condition(test), index=index(rule))
                )
        return groups

    return dict(
        names=lookup("filename"),
        extensions=lookup("extension"),
        early=path_rules("EARLY"),
        late=path_rules("LATE"),
        interpreters=[
            dict(test=condition(c), name=v) for c, v in table("INTERPRETERS")
        ],
        signatures=[
            dict(first=i, last=j, test=condition(c), name=v)
            for i, j, c, v in table("TEXT")
        ],
        actions=actions,
    )


def main(red):
    root = Path(__file__).resolve().parents[1]
    generated = red / "crates/red-filetype/src/generated.rs"
    tables = registry(generated.read_text())
    output = root / "runtime/filetypes.json"
    output.parent.mkdir(exist_ok=True)
    with output.open("w") as f:
        f.write("{\n")
        for number, (name, rows) in enumerate(tables.items()):
            if number:
                f.write(",\n")
            f.write(f'  "{name}": [\n')
            f.write(
                ",\n".join(
                    "    " + json.dumps(row, ensure_ascii=False, separators=(",", ":"))
                    for row in rows
                )
            )
            f.write("\n  ]")
        f.write("\n}\n")
    (root / "licenses/neovim.txt").write_bytes(
        (red / "licenses/neovim.txt").read_bytes()
    )


if __name__ == "__main__":
    main(Path(sys.argv[1]))
