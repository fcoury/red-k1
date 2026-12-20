"""Cross-compile the editor for Intel Macs in an isolated K1 checkout.

This target checks the architecture, link dependencies and local signature.
Run the resulting programs on a compatible host to verify runtime behavior.
"""

import argparse
import hashlib
import os
from pathlib import Path
import platform
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
VERSION = "v2026.12.02"
TAG = "a5b74b2bd87b588428a9a2e2a62707b8b632ef8c"
LLVM = "llvm-23.1.2-k1-1"
SHA = "cda6fb9c2ffe2158fdfdd975ffb0b14032c574038ce593fe394877371c120961"
UPSTREAM = "https://github.com/kolemannix/k1"
PATCH = ROOT / "packaging/k1-intel-macos.patch"


def run(*args, cwd=ROOT, **kwargs):
    subprocess.run(args, cwd=cwd, check=True, **kwargs)


def query(*args, cwd=ROOT):
    return subprocess.check_output(args, cwd=cwd).decode().strip()


def compiler(work):
    source = work / "k1-source"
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
        raise ValueError("The Intel build requires the pinned K1 source")
    # Never reset a checkout. Reuse the applied patch, or require a clean
    # source tree before applying it for the first time.
    apply = ["git", "apply", "--unidiff-zero"]
    if query("git", "status", "--porcelain", "--untracked-files=no", cwd=source):
        run(*apply, "--reverse", "--check", PATCH, cwd=source)
    else:
        run(*apply, PATCH, cwd=source)

    prefix = source / "llvm/install-llvm"
    archive = source / "builds/llvm.tar.xz"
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
        run("tar", "-xJf", archive, "-C", source / "llvm")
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


def runtime(work, source):
    native = ROOT / ".toolchain" / VERSION
    if not (native / "k1bindgen").exists():
        raise ValueError("Run make bootstrap for the native compiler tools")
    if not (source / "lib").exists():
        (source / "lib").symlink_to(native / "lib")
    libs = source / "modules/core/libs"
    for lib in ("libk1rt.a", "libk1rt.dylib"):
        shutil.copy2(native / "modules/core/libs" / lib, libs / lib)
    # K1 and CMake both receive CC. Use one compiler path so shell builds
    # and Python's subprocess module agree about the argument boundaries.
    cc = work / "intel-cc"
    cc.write_text(
        '#!/bin/sh\nunset NO_COLOR\nexec /usr/bin/clang -arch x86_64 -mmacosx-version-min=15.0 "$@"\n'
    )
    cc.chmod(0o755)
    objects = []
    for name in ("k1rt", "k1rt_hosted"):
        output = work / (name + ".o")
        run(cc, "-O2", "-fPIC", "-c", libs / (name + ".c"), "-o", output)
        objects.append(output)
    archive = libs / "libk1rt-intel-macos.a"
    with tempfile.TemporaryDirectory(dir=libs) as temp:
        fresh = Path(temp) / archive.name
        run("ar", "rcs", fresh, *objects)
        fresh.replace(archive)
    run("lipo", "-verify_arch", "x86_64", archive)
    return dict(
        os.environ,
        K1_HOME=str(source),
        CC=str(cc),
        MACOSX_DEPLOYMENT_TARGET="15.0",
        PATH=f"{source}/target/debug:{native}:{os.environ['PATH']}",
    )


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


def verify(exe):
    run("lipo", "-verify_arch", "x86_64", exe)
    for item in query("otool", "-L", exe).splitlines()[1:]:
        if not item.strip().startswith(("/usr/lib/", "/System/Library/")):
            raise ValueError(f"Unexpected dependency {item}")
    run("codesign", "--verify", "--strict", exe)


def build(work):
    if (platform.system(), platform.machine()) != ("Darwin", "arm64"):
        raise ValueError("The cross-compiler requires an Apple Silicon Mac")
    work.mkdir(parents=True, exist_ok=True)
    source = compiler(work)
    env = runtime(work, source)
    out = ROOT / "bin/intel-macos"
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="build-", dir=work) as tmp:
        root = Path(tmp) / "red-k1"
        stage(root)
        for desktop in (False, True):
            flags = ["-Ddesktop"] if desktop else []
            run(
                "k1",
                "build",
                ".",
                "--optimize",
                "--target",
                "intel64-macos",
                *flags,
                cwd=root,
                env=env,
            )
            if desktop:
                app = out / "Red K1.app"
                bundle = app / "Contents"
                dest = bundle / "MacOS/red-k1-desktop"
                (bundle / "Resources").mkdir(parents=True, exist_ok=True)
                shutil.copy2(ROOT / "desktop/Info.plist", bundle)
                shutil.copy2(ROOT / "desktop/RedK1.icns", bundle / "Resources")
            else:
                dest = out / "red-k1"
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(root / ".k1-out/red-k1", dest)
            run("codesign", "--force", "--sign", "-", app if desktop else dest)
            verify(dest)
            print(f"Checked x86_64 architecture and local signature of {dest}")
    print(
        "Cross-build only. Run the terminal and desktop checks on an Intel-compatible host."
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", type=Path, default=ROOT / ".cache/intel-macos")
    args = parser.parse_args()
    build(args.work.resolve())
