"""Stage and validate local distribution archives without changing desktop defaults."""

import argparse
import hashlib
import os
from pathlib import Path
import platform
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parents[1]
BIN = ROOT / "bin"
APP = "Red K1.app"
GUI = "red-k1-desktop"
RESOURCE = ROOT / "packaging"
TARGETS = {
    ("Darwin", "arm64"): "aarch64-apple-darwin",
    ("Linux", "x86_64"): "x86_64-unknown-linux-gnu",
}


def copy(source, dest):
    dest.parent.mkdir(exist_ok=True, parents=True)
    return Path(shutil.copy2(source, dest))


def notices(dest):
    for path in (
        "LICENSE",
        "THIRD-PARTY.md",
        "docs/compatibility.md",
        "examples/config.toml",
        "runtime/themes/THIRD_PARTY.md",
        "runtime/queries/felix/README.md",
        "runtime/queries/felix/LICENSE",
        "vendor/sources.json",
    ):
        copy(ROOT / path, dest / path)
    for path in ("licenses", "runtime/themes/licenses"):
        shutil.copytree(ROOT / path, dest / path, dirs_exist_ok=True)


def command(*args):
    subprocess.run(args, check=True, cwd=ROOT)


def self_check(exe, tmp, intel=False):
    if intel:
        command("lipo", "-verify_arch", "x86_64", exe)
        command("codesign", "--verify", "--strict", exe)
        if platform.machine() != "x86_64":
            print(f"Verified Intel binary {exe} without executing it on this ARM host")
            return False
    env = {
        "HOME": str(tmp),
        "XDG_CONFIG_HOME": str(tmp),
        "XDG_STATE_HOME": str(tmp),
        "PATH": "/usr/bin:/bin",
    }
    subprocess.run([exe, "--self-check"], cwd=tmp, env=env, check=True, timeout=60)
    return True


def tar(root, output):
    with tarfile.open(output, "w:gz", compresslevel=6) as archive:
        archive.add(root, arcname=root.name)
    with tarfile.open(output, "r:gz") as archive:
        for item in archive:
            if item.isdir():
                continue
            if not item.isfile():
                raise ValueError(f"Unexpected link in stage {item.name}")
            staged = root.parent / item.name
            if staged.read_bytes() != archive.extractfile(item).read():
                raise ValueError(f"Archive changed {staged}")
            if item.mode & 0o777 != stat.S_IMODE(staged.stat().st_mode):
                raise ValueError(f"Archive permissions changed for {staged}")


def linux_desktop(stage, output):
    root = stage / GUI
    prefix = root / "usr"
    exe = copy(BIN / GUI, prefix / "bin" / GUI)
    notices(prefix / "share/doc/red-k1")
    self_check(exe, stage)
    copy(RESOURCE / "red-k1.desktop", prefix / "share/applications/red-k1.desktop")
    icons = prefix / "share/icons/hicolor"
    for size in (16, 24, 32, 48, 64, 96, 128, 256, 512, 1024):
        copy(
            RESOURCE / f"icons/red-k1-{size}.png",
            icons / f"{size}x{size}/apps/red-k1.png",
        )
    copy(RESOURCE / "icons/red-k1.svg", icons / "scalable/apps/red-k1.svg")
    tar(root, output)


def verify_app(app, stage, intel):
    command("codesign", "--verify", "--strict", app)
    executable = app / "Contents/MacOS" / GUI
    if not self_check(executable, stage, intel):
        return
    with tempfile.TemporaryDirectory(dir=stage) as home:
        root = Path(home)
        source = root / "sample.txt"
        source.write_text("Test the packaged editor.\n")
        image = root / "capture.png"
        subprocess.run(
            [executable, "--desktop-test", image, source],
            env={
                "HOME": home,
                "XDG_CONFIG_HOME": home,
                "XDG_STATE_HOME": home,
                "PATH": "/usr/bin:/bin",
            },
            cwd=root,
            timeout=60,
            check=True,
        )
        if not image.read_bytes().startswith(b"\x89PNG\r\n\x1a\n"):
            raise ValueError(f"Desktop capture failed in {app}")


def mac_desktop(stage, name, binaries, intel):
    app = stage / APP
    shutil.copytree(binaries / APP, app)
    command("codesign", "--verify", "--strict", app)
    notices(app / "Contents/Resources/Notices")
    # This target produces local test packages. Developer ID releases require
    # a separate, explicitly authorized signing and notarization process.
    command("codesign", "--force", "--sign", "-", app)
    verify_app(app, stage, intel)
    archive = stage / f"{name}.zip"
    command("ditto", "-c", "-k", "--keepParent", app, archive)
    command("ditto", "-x", "-k", archive, stage / "unpacked")
    verify_app(stage / "unpacked" / APP, stage, intel)

    # Finder chooses the logical size from the paired standard and Retina files.
    for suffix, scale in (("", 1), ("@2x", 2)):
        command(
            "sips",
            "-z",
            str(344 * scale),
            str(640 * scale),
            RESOURCE / "woodblock.png",
            "--out",
            stage / f"paper{suffix}.png",
        )
    image = stage / f"{name}.dmg"
    command(
        sys.executable,
        "-m",
        "dmgbuild",
        "-s",
        RESOURCE / "dmg.py",
        f"-Dapp={app}",
        "-Dbackground=" + str(stage / "paper.png"),
        "Red K1",
        image,
    )
    command("codesign", "--force", "--sign", "-", image)
    command("codesign", "--verify", "--strict", image)
    command("hdiutil", "verify", image)
    mount = stage / "mounted"
    mount.mkdir()
    command(
        "hdiutil",
        "attach",
        "-readonly",
        "-nobrowse",
        "-noautoopen",
        "-mountpoint",
        mount,
        image,
    )
    try:
        if os.readlink(mount / "Applications") != "/Applications":
            raise ValueError("Unexpected Applications link")
        for path in (".DS_Store", ".background.tiff"):
            if not (mount / path).stat().st_size:
                raise ValueError(f"Missing disk image resource {path}")
        verify_app(mount / APP, stage, intel)
        command("diff", "-r", app / "Contents", mount / APP / "Contents")
    finally:
        command("hdiutil", "detach", mount)
    return [archive, image]


def package(out, kind, intel):
    host = (platform.system(), platform.machine())
    if intel and host[0] != "Darwin":
        raise ValueError("Intel Mac packaging requires macOS")
    if host not in TARGETS and not intel:
        raise ValueError(f"Unverified package target {host}")
    target = "x86_64-apple-darwin" if intel else TARGETS[host]
    binaries = BIN / "intel-macos" if intel else BIN
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".stage-", dir=out) as tmp:
        stage = Path(tmp)
        artifacts = []
        if kind != "desktop":
            terminal = stage / "red-k1"
            exe = copy(binaries / "red-k1", terminal / "bin/red-k1")
            self_check(exe, stage, intel)
            notices(terminal)
            output = stage / f"red-k1-{target}.tar.gz"
            tar(terminal, output)
            artifacts.append(output)
        if kind != "terminal":
            name = f"{GUI}-{target}"
            if host[0] == "Darwin":
                artifacts.extend(mac_desktop(stage, name, binaries, intel))
            else:
                output = stage / f"{name}.tar.gz"
                linux_desktop(stage, output)
                artifacts.append(output)
        for path in artifacts:
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            line = f"{digest}  {path.name}\n"
            print(line, end="")
            checksum = stage / (path.name + ".sha256")
            checksum.write_text(line)
            path.replace(out / path.name)
            checksum.replace(out / checksum.name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=BIN / "packages")
    parser.add_argument(
        "--kind", choices=["desktop", "terminal", "both"], default="both"
    )
    parser.add_argument(
        "--intel-macos",
        action="store_true",
        help="Package the separate Intel cross-build",
    )
    args = parser.parse_args()
    package(args.out.resolve(), args.kind, args.intel_macos)
