"""Build a checksum-pinned cross compiler and stage tracked editor sources."""

import hashlib
import os
from pathlib import Path
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[1]
VERSION = "v2026.12.02"
TAG = "a5b74b2bd87b588428a9a2e2a62707b8b632ef8c"
LLVM = "llvm-23.1.2-k1-1"
SHA = "cda6fb9c2ffe2158fdfdd975ffb0b14032c574038ce593fe394877371c120961"
UPSTREAM = "https://github.com/kolemannix/k1"


def run(*args, cwd=ROOT, **kwargs):
    subprocess.run(args, cwd=cwd, check=True, **kwargs)


def query(*args, cwd=ROOT):
    return subprocess.check_output(args, cwd=cwd).decode().strip()


def compiler(source, patch, llvm_root=None):
    if not source.exists():
        run(
            "git",
            "clone",
            "--depth",
            "1",
            "--branch",
            VERSION,
            UPSTREAM + ".git",
            source,
        )
    if query("git", "rev-parse", "HEAD", cwd=source) != TAG:
        raise ValueError("The cross build requires the pinned K1 source")
    # Never reset a checkout. Reuse the applied patch, or require a clean
    # source tree before applying it for the first time.
    apply = ["git", "apply", "--unidiff-zero"]
    if query("git", "status", "--porcelain", "--untracked-files=no", cwd=source):
        run(*apply, "--reverse", "--check", patch, cwd=source)
    else:
        run(*apply, patch, cwd=source)

    llvm_root = llvm_root or source
    prefix = llvm_root / "llvm/install-llvm"
    archive = llvm_root / "builds/llvm.tar.xz"
    if not archive.is_file():
        url = f"{UPSTREAM}/releases/download/{LLVM}/{LLVM}-macos-arm64.tar.xz"
        run("curl", "-fsSL", "--retry", "3", "-o", archive, url)
    digest = hashlib.sha256()
    with archive.open("rb") as stream:
        for block in iter(lambda: stream.read(1048576), b""):
            digest.update(block)
    if digest.hexdigest() != SHA:
        raise ValueError("K1 LLVM checksum failed")
    if not (prefix / "bin/llvm-config").is_file():
        run("tar", "-xJf", archive, "-C", llvm_root / "llvm")
    env = dict(os.environ, LLVM_SYS_231_PREFIX=str(prefix))
    run(
        "cargo",
        "build",
        "--locked",
        "--bin",
        "k1",
        "--features=llvm-sys/force-static",
        cwd=source,
        env=env,
    )
    return source


def stage(root):
    paths = subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT)
    for item in paths.split(b"\0"):
        if not item:
            continue
        name = os.fsdecode(item)
        dest = root / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / name, dest)
    cache = root / ".cache/sources"
    cache.mkdir(parents=True, exist_ok=True)
    for pattern in ("*.crate", "*.tar.bz2"):
        for archive in (ROOT / ".cache/sources").glob(pattern):
            shutil.copy2(archive, cache / archive.name)
