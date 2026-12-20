#!/bin/sh
# Build PCRE2 for the same deployment target as K1, including Unicode tables.
set -eu
name=pcre2-10.49
digest=53c156e1ba416a20da8e65395daa132da0d80e76910424caca3fcdae7831d384
cache=.cache/sources
archive="$cache/$name.tar.bz2"
mkdir -p "$cache"
if [ ! -f "$archive" ]; then
  curl -fsSL --retry 3 "https://github.com/PCRE2Project/pcre2/releases/download/$name/$name.tar.bz2" -o "$archive"
fi
python3 -c 'import hashlib,sys
if hashlib.sha256(open(sys.argv[1],"rb").read()).hexdigest()!=sys.argv[2]:
    sys.exit("Incorrect PCRE2 checksum")' "$archive" "$digest"
if [ ! -d "$cache/$name" ]; then tar -xf "$archive" -C "$cache"; fi
# CMake embeds absolute paths. Only .cache/sources is portable across checkouts.
build=".cache/$name"
set --
if [ "${RED_K1_TARGET:-}" = windows ]; then
  set -- -DCMAKE_SYSTEM_NAME=Windows -DCMAKE_SYSTEM_PROCESSOR=x86_64 \
    "-DCMAKE_AR=$AR" "-DCMAKE_RANLIB=$RANLIB" "-DCMAKE_RC_COMPILER=$RC"
fi
cmake -S "$cache/$name" -B "$build" "$@" -DCMAKE_BUILD_TYPE=Release \
  -DPCRE2_BUILD_TESTS=OFF -DPCRE2_BUILD_PCRE2GREP=OFF -DPCRE2_SUPPORT_JIT=OFF \
  -DBUILD_SHARED_LIBS=OFF -DBUILD_STATIC_LIBS=ON >/dev/null
cmake --build "$build" --target pcre2-8-static -j 6 >/dev/null
cp "$build/libpcre2-8.a" libs/libpatterns.a
