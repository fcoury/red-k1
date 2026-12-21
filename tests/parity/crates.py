"""Run Husk crate inspection with real Cargo in isolated offline projects."""

import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from terminal_test import BINARY


def installed(name):
    if shutil.which("rustup"):
        result = subprocess.run(["rustup", "which", name], text=True, capture_output=True)
        if result.returncode == 0:
            return result.stdout.strip()
    path = shutil.which(name)
    if not path:
        raise RuntimeError(f"{name} is needed for these comparisons")
    return path


def fixture(root, kind):
    crate = root / "crate space"
    (crate / "src").mkdir(parents=True)
    header = (
        '[package]\nname="fixture-local"\nversion="0.2.3"\nlicense="MIT"\n'
        'repository="https://example.invalid/sample"\nrust-version="1.85"\nedition="2024"\n'
    )
    if kind == "profile":
        header = header.replace('name="fixture-local"', 'name="serde_json"').replace('0.2.3', '1.0.130')
    if kind == "macros":
        header += "[lib]\nproc-macro=true\n"
    if kind == "native":
        header += 'links="native_demo"\n'
        (crate / "build.rs").write_text(
            'fn main() { std::fs::write("ran", "ran").unwrap(); panic!("must never run") }\n'
        )
    header += '[features]\ndefault=["two"]\ntwo=[]\none=[]\n'
    (crate / "Cargo.toml").write_text(header)
    (crate / "src" / ("main.rs" if kind == "binary" else "lib.rs")).write_text(
        'compile_error!("inspection must not compile the target");\n'
    )
    return crate


def compare(red):
    count = 0
    cargo, rustc = installed("cargo"), installed("rustc")
    for kind in ("library", "macros", "native", "binary", "profile"):
        with tempfile.TemporaryDirectory(prefix="rk-crates-") as directory:
            root = Path(directory)
            scratch = root / "tmp"
            scratch.mkdir()
            project = fixture(root, kind)
            original = {file: file.read_bytes() for file in project.rglob("*") if file.is_file()}
            env = {
                "HOME": str(root), "CARGO_HOME": str(root / "cargo"), "TMPDIR": str(scratch),
                "PATH": os.environ["PATH"], "CARGO": cargo, "RUSTC": rustc,
                "CARGO_NET_OFFLINE": "true", "RUSTC_WRAPPER": "",
            }
            base = ["fixture-local", "--offline", "--path", str(project)]
            cases = [
                (["inspect", *base, "--json"], 0),
                (["inspect", *base, "--features=one,two", "--no-default-features"], 0),
                (["inspect", *base, "--json", "--no-default-features", "--features", "one"], 0),
            ]
            # Cargo omits a dependency that has no library or macro target.
            if kind == "binary":
                cases = [(argv, 1) for argv, _ in cases]
            if kind == "library":
                cases.extend([
                    (["inspect", "invalid!"], 1),
                    (["inspect", *base, "--version", "junk"], 1),
                    (["inspect", "sample", "--path", "missing"], 1),
                    (["inspect", "sample", "--path", str(scratch)], 1),
                    (["interface", *base, "--include", "fixture_local::hello"], 1),
                ])
            if kind == "profile":
                options = ["serde_json", "--offline", "--path", str(project)]
                decode = "serde_json::from_str<serde_json::Value>"
                encode = "serde_json::to_string<serde_json::Value>"
                cases = [
                    (["inspect", *options, "--json"], 0),
                    (["inspect", *options], 0),
                    (["inspect", *options, "--specialize", encode, "--json"], 0),
                    (["inspect", *options, "--specialize", "serde_json::to_string::<serde_json::Value>"], 0),
                    (["inspect", *options, "--specialize", "serde_json::foo<&str>"], 1),
                    (["inspect", *options, "--specialize", "other::item<Type>"], 1),
                    (["inspect", *options, "--specialize", "serde_json::bad<serde_json::Value>"], 1),
                    (["inspect", *options, "--specialize", "serde_json::from_str<bool>"], 1),
                    (["inspect", *options, "--specialize", decode, "--specialize", decode], 1),
                    (["interface", *options, "--include", decode], 0),
                    (["interface", *options, "--include", encode, "--include", decode], 0),
                    (["interface", *options, "--include", encode, "--include", encode], 1),
                    (["interface", *options, "--include", "unknown"], 1),
                    (["adapter", *options, "--output", str(root / "adapter")], 1),
                ]
            for args, status in cases:
                def capture(exe):
                    return subprocess.run(
                        [exe, "husk", "crate", *args], cwd=root, env=env,
                        stdin=subprocess.DEVNULL, capture_output=True, timeout=12,
                    )

                expected, actual = capture(red), capture(BINARY)
                if (expected.returncode, expected.stdout, expected.stderr) != (status, actual.stdout, actual.stderr) or actual.returncode != status:
                    raise AssertionError(
                        f"{kind} {args}\nRed {expected.returncode} {expected.stdout[:600]!r} {expected.stderr[:350]!r}"
                        f"\nK1 {actual.returncode} {actual.stdout[:600]!r} {actual.stderr[:350]!r}"
                    )
                assert not (project / "ran").exists()
                assert not (project / "Cargo.lock").exists()
                assert not (project / "target").exists()
                assert not (root / "adapter").exists()
                assert not list(scratch.iterdir()), list(scratch.iterdir())
                assert original == {p: p.read_bytes() for p in project.rglob("*") if p.is_file()}
                count += 1
    print(f"{count} Cargo inspection reports, exit codes and project-integrity checks matched.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("red", type=Path)
    compare(parser.parse_args().red.resolve())
