"""Compare Vim numeric targets, visual extents, undo and dot after every key."""

import argparse
from pathlib import Path
import re
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from editor import compare_cases, differences, normalize, reference


def cases():
    rows = []

    def add(label, text, keys):
        parts = re.findall(r"<C-.>|<Esc>|.", keys)
        assert "".join(parts) == keys
        rows.append(dict(id="number-" + label, initial=text, keys=parts))

    # Preserve the key order from Red's four built-in mapping cases.
    add("normal", "é -009 99\nempty\n0x0F 5", "10<C-a>j0<C-x>j$.u03l<C-x>3.")
    add("progress", "x 009 3\nsome\n0b001\n7\n8\n9", "Vjj2g<C-a>4G3.uu<C-r>")
    add("bounds", "x-1234\nx-1234\nx-1234", "llvl<C-a><C-v>ljjg<C-x>u")
    add("reverse", "0x10\n0X10\n0b100\n-009\n100\n0x0", "GVgg<C-x>u")

    tokens = [
        "0", "-1", "99", "010", "-099", "0000", "-000", "0x00", "0b0000", "0B1000",
        "0x09", "0X09", "0xFf", "0xfF", "-0xF", "0xg", "0b012", "a1_002", "+7", "1.009",
        "18446744073709551615", "-18446744073709551615", "18446744073709551616",
        "0xffffffffffffffff", "0XFFFF0000FFFF0000FFFF", "0x000000000000000000000f",
    ]
    for i, text in enumerate(tokens):
        for letter in "ax":
            add(f"{letter}-{i}", "λ " + text + " tail\n", f"<C-{letter}>u<C-r>")
    for column in range(14):
        add(f"column-{column}", "0x0f -007 0b01\n", (f"{column}l" if column else "") + "2<C-a>u")

    text = "a 009 x 45\nb 7 y\nnothing\nd 0xFF\nz 0B10"
    for label, selection in (
        ("forward", "vG"), ("backward", "G$vgg"), ("lines", "VG"), ("lines-back", "GVgg"),
        ("slice", "3lvjl"), ("part", "2lvl"), ("block", "2l<C-v>2lG"),
        ("block-back", "G$<C-v>gg2h"), ("none", "2jV"), ("blank", "v"),
    ):
        for prefix in ("", "g"):
            for letter in "ax":
                add(f"{label}-{prefix}{letter}", text, selection + f"2{prefix}<C-{letter}>u<C-r>")

    for shape in ("vl", "Vj", "<C-v>jl"):
        for prefix in ("", "g"):
            add("dot-" + shape + prefix, "01 20\n09 15\n99 10\n08 11\n10 20\n",
                shape + "3" + prefix + "<C-a>3G0.5G0.uu")
    add("negative-prefix", "value=-10\n", "6l12<C-a>u")
    add("partial-negative", "x -009\n", "3lv$<C-x>u")
    add("mixed", "x001\r\nx002\r\nx003\r\n", "V2jg<C-a>u")
    add("empty", "\n\n", "<C-a>j<C-x>")
    add("graphemes", "λ 👋 008\nπ é 009\n", "Vjg<C-a>u")
    add("old-repeat", "88\nempty\n12\n", "xj0<C-a>j0.u")
    # Counts, dot with and without a target, and a subsequent unrelated edit.
    for i, keys in enumerate((
        "7<C-a>3..", "4<C-x>2..", "<C-a>j0.vl.", "<C-a>j0.4.", "100000<C-a>", "65536<C-a>",
        "vll<C-a>j0.2.", "Vjj<C-x>G$.", "Vj<C-a>2gvg<C-x>", "ll<C-v>2j<C-a>G.",
        "0g<C-a>", "l<C-a>iZ<Esc>..", "x<C-a>u.u", "jjVg<C-a>gg.", "l3<C-x>w3<C-a>", "<C-a>u<C-r>j.",
    )):
        add(f"repeat-{i}", "x 3 + 75\nz 9\nno\n22\n80\n", keys)
    for name, source in (
        ("eof", "0123\n45"), ("tab", "\t01\nAA99\n\t2"), ("wide", "αα\n1🌊2\na-005"),
        ("short", "first\n0040\n\t005\nno\n-1"), ("crlf", "1 2\r\n2 3\r\n4\r\n"), ("empty", "17x\n\n"),
    ):
        for i, keys in enumerate((
            "vjl<C-a>G.", "l<C-v>2jg<C-x>G.", "Vjg<C-a>G.", "lvl<C-x>j.",
            "$Vg<C-a>G.", "GVgg3<C-x>u<C-r>", "$vgg<C-a>gv",
        )):
            add(f"extent-{name}-{i}", source, keys)
    return rows


def visible_digit(oracle, scenarios):
    # Red #549. On the first "1 2" row, $ in Rust can land on the CR.
    # Check each resulting difference against another run of Rust that
    # reaches the visible 2 directly, including all later transactions.
    checks = {}
    for item in scenarios:
        if item["initial"].startswith("1 2\r\n") and item["keys"][0] == "$":
            other = dict(item, id="visible-" + item["id"], keys=["2", "l", *item["keys"][1:]])
            with tempfile.TemporaryDirectory(prefix="rk-digit-") as tmp:
                (raw, visible), _ = reference(oracle, [item.copy(), other], Path(tmp))
            assert visible[1]["state"]["x"] == 2
            for step, (a, b) in enumerate(zip(raw, visible[1:], strict=True), 1):
                checks[item["id"], step] = [
                    {"path": path, "red": left, "k1": right}
                    for path, left, right in differences(normalize(a), normalize(b))
                ]

    def check(name, step, key, gaps):
        if (name, step) not in checks:
            return False
        assert gaps == checks[name, step], (name, step, key, gaps)
        return bool(gaps)

    return check


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("oracle", type=Path)
    parser.add_argument("--report", type=Path)
    parser.add_argument("--strict", action="store_true", help="Require the raw CRLF positions from Red #549.")
    args = parser.parse_args()
    oracle = args.oracle.resolve()
    scenarios = cases()
    compare_cases(oracle, args.report, scenarios, correction=None if args.strict else visible_digit(oracle, scenarios))
