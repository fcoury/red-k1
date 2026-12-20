"""Build Win64 terminal and desktop programs from an Apple Silicon Mac."""

import argparse
import os
from pathlib import Path
import platform
import re
import shlex
import shutil
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import windows_sdk
from cross import ROOT, VERSION, compiler, query, run, stage

PATCH = ROOT / "packaging/k1-windows.patch"
SYSTEM_LIBRARIES = {
    "advapi32",
    "bcrypt",
    "comdlg32",
    "dwrite",
    "gdi32",
    "imm32",
    "kernel32",
    "msvcrt",
    "ole32",
    "shell32",
    "shlwapi",
    "user32",
}


def runtime(work, source, llvm):
    native = ROOT / ".toolchain" / VERSION
    if not (native / "k1bindgen").is_file():
        raise ValueError("Run make bootstrap for the native compiler tools")
    libs = source / "modules/core/libs"
    # The setup program still runs on macOS. Only the application links
    # the separate target runtime, including the VirtualAlloc arena hooks.
    for name in ("libk1rt.a", "libk1rt.dylib"):
        shutil.copy2(native / "modules/core/libs" / name, libs / name)
    sysroot, gcc = windows_sdk.prepare(work)
    args = [
        str(llvm / "clang"),
        "--target=x86_64-w64-windows-gnu",
        "-fuse-ld=lld",
        f"--sysroot={sysroot}",
        "-Qunused-arguments",
        f"-L{gcc}",
        "-static",
    ]
    cc = work / "windows-cc"
    cc.write_text(
        "#!/bin/sh\nset -eu\nunset NO_COLOR\nexec " + shlex.join(args) + ' "$@"\n'
    )
    cc.chmod(0o755)
    ar = llvm / "llvm-ar"
    with tempfile.TemporaryDirectory(dir=libs) as tmp:
        obj = Path(tmp)
        run(cc, "-O2", "-c", libs / "k1rt.c", "-o", obj / "k1rt.o")
        run(
            cc,
            "-O2",
            "-std=c11",
            "-Wall",
            "-Wextra",
            "-Werror",
            "-c",
            ROOT / "native/windows/runtime.c",
            "-o",
            obj / "windows.o",
        )
        archive = obj / "libk1rt-windows.a"
        run(ar, "rcs", archive, obj / "k1rt.o", obj / "windows.o")
        archive.replace(libs / archive.name)
    return dict(
        os.environ,
        K1_HOME=str(source),
        RED_K1_TARGET="windows",
        CC=str(cc),
        AR=str(ar),
        RANLIB=str(llvm / "llvm-ranlib"),
        RC=str(llvm / "llvm-windres"),
        PATH=f"{source}/target/debug:{llvm}:{os.environ['PATH']}",
    )


def verify(exe, llvm, desktop):
    inspect = llvm / "llvm-readobj"
    headers = query(inspect, "--file-headers", "--coff-imports", exe)
    subsystem = "GUI" if desktop else "CUI"
    if "Machine: IMAGE_FILE_MACHINE_AMD64" not in headers or (
        f"Subsystem: IMAGE_SUBSYSTEM_WINDOWS_{subsystem}" not in headers
    ):
        raise ValueError(f"Wrong architecture or subsystem in {exe}")
    imports = {
        name.lower() for name in re.findall(r"(?mi)^  Name: (.+)\.dll$", headers)
    }
    if "kernel32" not in imports or not imports <= SYSTEM_LIBRARIES:
        raise ValueError(f"Unexpected imports in {exe}: {sorted(imports)}")
    resources = query(inspect, "--coff-resources", exe)
    for key in ("ICON", "GROUP_ICON", "MANIFEST", "VERSIONINFO"):
        if f"Type: {key} " not in resources:
            raise ValueError(f"Missing {key} in {exe}")
    print(f"Checked Win64 {subsystem}, system DLLs and resources in {exe.name}")


def probes(root, cc, out):
    flags = ["-O2", "-std=c17", "-Wall", "-Wextra", "-Werror", "-D_WIN32_WINNT=0x0A00"]
    run(cc, *flags, root / "tests/windows_console.c", "-o", out / "console.exe")
    run(
        cc,
        *flags,
        root / "tests/windows_io.c",
        root / "libs/librk.a",
        "-lbcrypt",
        "-ladvapi32",
        "-luser32",
        "-lshell32",
        "-lshlwapi",
        "-lole32",
        "-o",
        out / "io.exe",
    )


def build(work, shared_llvm):
    if (platform.system(), platform.machine()) != ("Darwin", "arm64"):
        raise ValueError("The cross-compiler requires an Apple Silicon Mac")
    work.mkdir(parents=True, exist_ok=True)
    source = compiler(work / "k1", PATCH, shared_llvm)
    llvm = (shared_llvm or source) / "llvm/install-llvm/bin"
    env = runtime(work, source, llvm)
    out = ROOT / "bin/windows"
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=work) as tmp:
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
                "intel64-windows",
                "-Dwindows",
                *flags,
                cwd=root,
                env=env,
            )
            exe = root / ".k1-out/red-k1.exe"
            name = "red-k1-desktop.exe" if desktop else "red-k1.exe"
            copy = Path(tmp) / name
            shutil.copy2(exe, copy)
            verify(copy, llvm, desktop)
        probes(root, env["CC"], Path(tmp))
        for name in ("red-k1.exe", "red-k1-desktop.exe", "console.exe", "io.exe"):
            shutil.copy2(Path(tmp) / name, out)
    print(f"Win64 builds and isolated test programs in {out}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", type=Path, default=ROOT / ".cache/windows")
    parser.add_argument(
        "--llvm-root",
        type=Path,
        help="Reuse the pinned LLVM tree from an Intel Mac build",
    )
    args = parser.parse_args()
    build(args.work.resolve(), args.llvm_root.resolve() if args.llvm_root else None)
