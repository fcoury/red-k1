"""Cross-compile the editor for Intel Macs in an isolated K1 checkout.

This target checks the architecture, link dependencies and local signature.
Run the resulting programs on a compatible host to verify runtime behavior.
"""

import argparse
import os
from pathlib import Path
import platform
import shutil
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cross import ROOT, VERSION, run, query, compiler, stage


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
    source = compiler(work / "k1-source", ROOT / "packaging/k1-intel-macos.patch")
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
