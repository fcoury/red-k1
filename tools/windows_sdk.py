"""Stage only the target headers, import libraries and startup objects for Win64."""

import hashlib
import io
from pathlib import Path
import subprocess
import tarfile
import tempfile

from cross import run

# Debian 12.15 main/binary-amd64. Clang runs on the host. No executable
# from these packages runs during the build or ships with the editor.
PACKAGES = {
    "m/mingw-w64/mingw-w64-common_10.0.0-3_all.deb": "1317a00bbbc3866a6d23ff177bc3f6c92ccbfc9489f8d5314bfac76cf60ffc19",
    "m/mingw-w64/mingw-w64-x86-64-dev_10.0.0-3_all.deb": "6dc1360a4e643670c59b6056647af4ff9a3c254def43fc80e7922a25297fe7a1",
    "g/gcc-mingw-w64/gcc-mingw-w64-x86-64-win32_12.2.0-14+deb12u1+25.2+b1_amd64.deb": "1097a1968ea51df95fc5f065c0eed5e8fac805dbf3be40a3dd28a0adf9cdebd8",
}
TARGET = "usr/x86_64-w64-mingw32"
GCC = "usr/lib/gcc/x86_64-w64-mingw32/12-win32"
HEADERS = (".h", ".hxx", ".def", ".idl", ".inl", ".ver", ".inc", ".rc")


def fetch(cache, package, digest):
    path = cache / Path(package).name
    if path.is_file():
        if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise ValueError(f"Cached SDK checksum mismatch for {path}")
        return path
    with tempfile.TemporaryDirectory(dir=cache) as temp:
        fresh = Path(temp) / path.name
        url = f"https://deb.debian.org/debian/pool/main/{package}"
        run("curl", "-fsSL", "--retry", "3", "-o", fresh, url)
        if hashlib.sha256(fresh.read_bytes()).hexdigest() != digest:
            raise ValueError(f"SDK checksum mismatch for {path.name}")
        fresh.replace(path)
    return path


def unpack(archive, root):
    compressed = subprocess.check_output(["tar", "-xOf", archive, "data.tar.xz"])
    with tarfile.open(fileobj=io.BytesIO(compressed), mode="r:xz") as files:
        for member in files:
            name = member.name.removeprefix("./")
            if name.startswith((f"{TARGET}/include/", "usr/share/mingw-w64/include/")):
                if not name.endswith(HEADERS):
                    continue
            elif name.startswith((f"{TARGET}/lib/", f"{GCC}/")):
                if not name.endswith((".a", ".o")):
                    continue
            else:
                continue
            path = root / name
            if not path.resolve().is_relative_to(root):
                raise ValueError(f"Unexpected SDK member {name}")
            path.parent.mkdir(parents=True, exist_ok=True)
            if member.issym():
                # The architecture-specific headers point back into the
                # common header directory. Preserve those relative symlinks.
                link = Path(member.linkname)
                if link.is_absolute() or not (
                    path.parent / link
                ).resolve().is_relative_to(root):
                    raise ValueError(f"Unexpected SDK link from {name} to {link}")
                path.symlink_to(link)
            elif member.isfile() or member.islnk():
                with files.extractfile(member) as source:
                    path.write_bytes(source.read())


def prepare(work):
    cache = work / "debs"
    cache.mkdir(exist_ok=True)
    version = hashlib.sha256("".join(PACKAGES.values()).encode()).hexdigest()[:16]
    sdk = work / f"mingw-{version}"
    if not sdk.exists():
        with tempfile.TemporaryDirectory(dir=work) as temp:
            fresh = Path(temp) / "sdk"
            for package, digest in PACKAGES.items():
                unpack(fetch(cache, package, digest), fresh)
            fresh.rename(sdk)
    return sdk / TARGET, sdk / GCC
