"""Compare complete server messages inside one temporary workspace."""

import argparse
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from husk_lsp_test import BINARY, conversation, exchange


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
    args = parser.parse_args()
    compare(args.red.resolve(), args.k1.resolve())
