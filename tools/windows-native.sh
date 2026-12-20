#!/bin/sh
# The Windows cross build uses its own target libraries and compiler flags.
set -eu
: "${CC:?Windows C compiler required}"
: "${AR:?Windows archiver required}"
[ "${RED_K1_TARGET:-}" = windows ] || exit 1
mkdir -p libs
python3 tools/sources.py
sh tools/patterns.sh
"$RC" -F pe-x86-64 -i desktop/red-k1.rc -o libs/red-k1-res.o
"$CC" -O2 -std=c11 -DUTF8PROC_STATIC -c vendor/utf8proc/utf8proc.c -o libs/utf8proc.o
"$CC" -O2 -std=c17 -c vendor/tomlc17/src/tomlc17.c -o libs/toml.o
frontend=$1
set -- libs/utf8proc.o libs/toml.o
if [ "$frontend" = desktop ]; then
    "$CC" -O2 -std=c17 -Wall -Wextra -Werror -D_WIN32_WINNT=0x0A00 -c desktop/window-win.c -o libs/window.o
    "$CC" -O2 -std=c17 -Wall -Wextra -Werror -D_WIN32_WINNT=0x0A00 -c desktop/font-win.c -o libs/font.o
    set -- "$@" libs/window.o libs/font.o
fi
for file in native/config.c native/lua_vm.c native/windows/*.c; do
    if [ "$file" = native/windows/runtime.c ]; then continue; fi
    base=${file##*/}
    obj="libs/${base%.c}.o"
    "$CC" -O2 -std=c17 -Ilibs -Wall -Wextra -Werror -DUTF8PROC_STATIC -D_WIN32_WINNT=0x0A00 -c "$file" -o "$obj"
    set -- "$@" "$obj"
done
"$AR" rcs libs/librk.next.a "$@"
mv libs/librk.next.a libs/librk.a
