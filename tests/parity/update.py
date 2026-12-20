"""Exercise a signed update with a disposable installation and real release candidates."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import cross
import package

sys.path.insert(0, str(ROOT / "tests"))
from terminal_test import Editor


def run(args, cwd, env=None, expect=0):
    proc = subprocess.run(
        args,
        cwd=cwd,
        env=env,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=240,
    )
    if proc.returncode != expect:
        raise AssertionError(
            f"{args} returned {proc.returncode}\n{proc.stdout}\n{proc.stderr}"
        )
    return proc.stdout + proc.stderr


def build(source, destination):
    env = dict(os.environ, K1_HOME=str(ROOT / ".toolchain" / cross.VERSION))
    run([source / "tools/k1", "build", ".", "--optimize"], source, env)
    shutil.copy2(source / ".k1-out/red-k1", destination)


def exercise(root, minisign):
    tools = root / "tools"
    tools.mkdir()
    (tools / "minisign").symlink_to(minisign)
    (tools / "curl").write_text("#!" + sys.executable + "\n" + r"""
from pathlib import Path
import sys
root = Path(__file__).resolve().parent.parent
url = sys.argv[-1]
with (root / "requests").open("a") as log:
    print(url, file=log)
if url == "https://api.github.com/repos/fcoury/red-k1/releases/latest":
    payload = root / "latest"
elif url.startswith("https://github.com/fcoury/red-k1/releases/download/v0.1.1/"):
    payload = root / url.rsplit("/", 1)[-1]
else:
    raise ValueError(url)
sys.stdout.buffer.write(payload.read_bytes())
""")
    (tools / "curl").chmod(0o755)
    source = root / "red-k1"
    cross.stage(source)
    public = root / "fixture.pub"
    secret = root / "fixture.key"
    # The temporary test pair is never accepted by the normal editor.
    run([minisign, "-G", "-E", "-W", "-p", public, "-s", secret], root)
    (source / "packaging/release-keys.txt").write_text(
        public.read_text().splitlines()[1] + "\n"
    )
    installed = root / "installed"
    installed.mkdir()
    exe = installed / "red-k1"
    build(source, exe)
    print("Built the old version with an isolated test key", flush=True)
    version = source / "services/release.k1"
    version.write_text(
        version.read_text().replace(
            'VERSION: string = "0.1.0"', 'VERSION: string = "0.1.1"'
        )
    )
    fresh = root / "new"
    build(source, fresh)
    env = dict(
        HOME=str(root),
        XDG_CONFIG_HOME=str(root / "config"),
        XDG_STATE_HOME=str(root / "state"),
        PATH=f"{tools}:/usr/bin:/bin",
    )
    assert run([exe, "--version"], root, env).strip() == "red-k1 0.1.0"
    assert run([fresh, "--version"], root, env).strip() == "red-k1 0.1.1"
    old = exe.read_bytes()
    target = package.TARGETS[platform.system(), platform.machine()]
    archive = root / f"red-k1-{target}.tar.gz"
    sums = root / "SHA256SUMS.txt"
    sig = root / "SHA256SUMS.txt.minisig"
    receipt = installed / ".red-k1-install.toml"

    def bundle(binary):
        with tarfile.open(archive, "w:gz") as tar:
            tar.add(binary, arcname="red-k1/bin/red-k1")

    def sign(tag="v0.1.1"):
        sums.write_text(
            f"{hashlib.sha256(archive.read_bytes()).hexdigest()}  {archive.name}\n"
        )
        run(
            [
                minisign,
                "-S",
                "-s",
                secret,
                "-m",
                sums,
                "-x",
                sig,
                "-t",
                f"red-k1 {tag} SHA256SUMS.txt",
            ],
            root,
        )

    def publish(tag="v0.1.1"):
        assets = [
            dict(name=path.name, size=path.stat().st_size)
            for path in (sums, sig, archive)
        ]
        (root / "latest").write_text(
            json.dumps(dict(tag_name=tag, draft=False, prerelease=False, assets=assets))
        )

    def reject(why):
        output = run([exe, "update"], root, env, 1)
        if why not in output:
            raise AssertionError(f"Expected {why}, got {output}")
        assert exe.read_bytes() == old
        assert not list(installed.glob(".red-k1-stage-*"))
        print("Preserved installation:", why, flush=True)

    bundle(fresh)
    sign()
    publish()
    reject("not managed")
    assert not (root / "requests").exists()
    receipt.write_text('schema_version = 1\nsource = "standalone"\ntarget = "wrong"\n')
    reject("receipt")
    receipt.write_text(
        f'schema_version = 1\nsource = "standalone"\ntarget = "{target}"\n'
    )
    assert "0.1.1" in run([exe, "update", "--check"], root, env)
    assert (root / "requests").read_text().count("\n") == 1
    publish("v0.1.0")
    assert "up to date" in run([exe, "update"], root, env)
    publish("v0.1.1-preview")
    reject("stable")
    sign("v0.1.2")
    publish()
    reject("different release")
    sig.write_bytes(b"x" * sig.stat().st_size)
    reject("not trusted")
    sign()
    publish()
    contents = archive.read_bytes()
    archive.write_bytes(contents[:-1] + bytes([contents[-1] ^ 1]))
    reject("checksum mismatch")
    with tarfile.open(archive, "w:gz") as tar:
        link = tarfile.TarInfo("red-k1/bin/red-k1")
        link.type = tarfile.SYMTYPE
        link.linkname = "other"
        tar.addfile(link)
    sign()
    publish()
    reject("regular")
    with tarfile.open(archive, "w:gz") as tar:
        for _ in range(2):
            entry = tarfile.TarInfo("red-k1/bin/red-k1")
            tar.addfile(entry)
    sign()
    publish()
    reject("regular")
    bundle(exe)
    sign()
    publish()
    reject("Unexpected executable version")
    # A valid signature and version are insufficient when an embedded
    # asset is damaged. Build both failure cases from the staged sources.
    broken = root / "broken"
    theme = source / "runtime/themes/red-light.json"
    original = theme.read_bytes()
    theme.write_text("{")
    build(source, broken)
    theme.write_bytes(original)
    bundle(broken)
    sign()
    publish()
    reject("failed to parse bundled theme red-light.json")
    plugin = source / "runtime/plugins/indent_guides.lua"
    plugin.write_text(
        plugin.read_text().replace(
            "function M.initialize_guides()",
            'function M.initialize_guides()\n    error("activation failed")',
        )
    )
    build(source, broken)
    bundle(broken)
    sign()
    publish()
    reject("activation failed")
    bundle(fresh)
    sign()
    publish()
    owner = subprocess.Popen(
        [exe, "--core-session", "managed"],
        cwd=root,
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
    )
    try:
        end = time.monotonic() + 12
        while not (root / "state/red-k1/run/managed.pid").is_file():
            if owner.poll() is not None or time.monotonic() > end:
                raise AssertionError("The managed session did not start")
            time.sleep(0.05)
        reject("detached")
        assert "deferred" in run([exe, "update", "--auto"], root, env)
        run([exe, "--stop", "managed"], root, env)
        assert owner.wait(timeout=10) == 0
    finally:
        if owner.poll() is None:
            owner.terminate()
            owner.wait(timeout=10)
    # Exercise product startup and the command palette's worker in
    # separately managed copies. A running process keeps its old version.
    def editor_update(mode):
        workspace = root / f"editor-{mode}"
        workspace.mkdir()
        editor_exe = workspace / "red-k1"
        shutil.copy2(exe, editor_exe)
        shutil.copy2(receipt, workspace / receipt.name)
        document = workspace / "draft.txt"
        document.write_text("text\n")
        cache = str(workspace / "cache")
        options = ["-c", f"updates.mode={mode}", "-c", "disable_ai=true", "draft.txt"]
        child_env = dict(PATH=env["PATH"], XDG_CACHE_HOME=cache)
        editor = Editor(workspace, options, child_env, binary=editor_exe)
        try:
            editor.sees("text")
            editor.send("idraft ")
            editor.send("\x1b")
            if mode == "notify":
                editor.wait(lambda: "0.1.1 is available" in editor.screen, timeout=15)
                assert editor_exe.read_bytes() == old
                editor.send(":update\r")
            editor.wait(lambda: "Updated Red K1" in editor.screen, timeout=60)
            assert editor_exe.read_bytes() == fresh.read_bytes()
            assert document.read_bytes() == b"text\n"
            if mode == "notify":
                editor.send(":jobs\r")
                editor.sees("Updated Red K1")
                editor.send("\x1b")
            editor.send(":version\r")
            editor.sees("red-k1 0.1.0")
            assert run([editor_exe, "--version"], workspace, child_env).strip() == "red-k1 0.1.1"
            editor.quit(":wq\r")
            assert document.read_bytes() == b"draft text\n"
            assert len(list(Path(cache).rglob("*.stamp"))) == 1
        finally:
            editor.close()
        print(f"{mode} mode upgraded the CLI without closing or saving the open draft", flush=True)

    editor_update("notify")
    editor_update("auto")
    print(run([exe, "update"], root, env).strip())
    assert not list(installed.glob(".red-k1-stage-*"))
    assert exe.read_bytes() == fresh.read_bytes()
    assert run([exe, "--version"], root, env).strip() == "red-k1 0.1.1"
    run([exe, "--self-check"], root, env)
    print("Signed upgrade, exact binary, version and self-check passed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--minisign", type=Path, help="Minisign 2 executable")
    args = parser.parse_args()
    binary = args.minisign or shutil.which("minisign")
    if not binary:
        parser.error("Supply Minisign 2 with --minisign")
    with tempfile.TemporaryDirectory(prefix="red-update-") as working:
        exercise(Path(working).resolve(), Path(binary).resolve())
