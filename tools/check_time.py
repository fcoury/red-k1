"""Measure full K1 checks after preparing native dependencies once."""

import argparse
from pathlib import Path
from statistics import median
import subprocess
import time


ROOT = Path(__file__).resolve().parents[1]
K1 = ROOT / "tools/k1"


def measure(args):
    samples = []
    for _ in range(5):
        start = time.perf_counter()
        result = subprocess.run(
            [K1, *args, "--no-cache"],
            cwd=ROOT,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        elapsed = time.perf_counter() - start
        if result.returncode:
            raise SystemExit(result.stdout)
        if "Setting up module" in result.stdout or "modules from cache" in result.stdout:
            raise SystemExit(f"Unexpected setup or cache reuse during check\n{result.stdout}")
        samples.append(elapsed * 1000)
    times = ", ".join(f"{sample:.0f}" for sample in samples)
    print(f"k1 {' '.join(args)} --no-cache    {median(samples):.0f} ms median ({times} ms)")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--desktop", action="store_true", help="include the desktop bridge")
    options = ["-Ddesktop"] if parser.parse_args().desktop else []
    # Setup freshness is independent of the compiler's module snapshots.
    start = time.perf_counter()
    subprocess.run([K1, "setup", ".", *options], cwd=ROOT, check=True)
    print(f"Setup command (excluded)    {time.perf_counter() - start:.3f} s")
    measure(["check", ".", *options])
    # Include k1/test declarations and run static tests without linking a binary.
    measure(["test", ".", "--skip-runtime", *options])


if __name__ == "__main__":
    main()
