"""Compare complete server messages inside one temporary workspace."""

import argparse
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from husk_lsp_test import BINARY, conversation, exchange
from husk_plugin_test import pick_buffer


def compare(reference, candidate):
    with tempfile.TemporaryDirectory(prefix="husk-parity-") as work:
        root = Path(work).resolve()
        messages = conversation(root)
        expected = exchange(root, messages, reference)
        actual = exchange(root, messages, candidate)
        for a, b in zip(expected, actual, strict=True):
            if a != b:
                raise AssertionError(f"{a!r} != {b!r}")
        print(f"Matched all {len(expected)} JSON-RPC messages")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    parser.add_argument("--k1", type=Path, default=BINARY)
    parser.add_argument("--source", type=Path, help="Rust Red source checkout")
    args = parser.parse_args()
    compare(args.red.resolve(), args.k1.resolve())
    if args.source:
        if args.k1.resolve() != BINARY:
            parser.error("set RED_K1_BINARY to select the terminal test executable")
        with tempfile.TemporaryDirectory(prefix="husk-picker-") as work:
            pick_buffer(
                Path(work).resolve(),
                args.source.resolve() / "examples/husk-plugin/buffers.hk",
            )
        print("HuskBuffers opened the selected buffer")
