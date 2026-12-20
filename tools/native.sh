#!/bin/sh
set -eu
mkdir -p libs
: "${CC:=cc}"
if [ "$(uname -s)" = Darwin ]; then export MACOSX_DEPLOYMENT_TARGET=15.0; fi
python3 tools/sources.py
sh tools/patterns.sh
"$CC" -O2 -std=c11 -DUTF8PROC_STATIC -c vendor/utf8proc/utf8proc.c -o libs/utf8proc.o
"$CC" -O2 -std=c11 -Wall -Wextra -Werror -c native/posix.c -o libs/posix.o
"$CC" -O2 -std=c11 -Wall -Wextra -Werror -c native/files.c -o libs/files.o
"$CC" -O2 -std=c17 -c vendor/tomlc17/src/tomlc17.c -o libs/toml.o
"$CC" -O2 -std=c17 -Wall -Wextra -Werror -c native/config.c -o libs/config.o
"$CC" -O2 -std=c11 -Wall -Wextra -Werror -c native/child.c -o libs/child.o
"$CC" -O2 -std=c11 -Ilibs -Wall -Wextra -Werror -c native/lua_vm.c -o libs/lua_vm.o
"$CC" -O2 -std=c11 -Wall -Wextra -Werror -c native/grammar.c -o libs/grammar.o
"$CC" -O2 -std=c11 -Wall -Wextra -Werror -c native/endpoint.c -o libs/endpoint.o
if [ "$1" = desktop ]; then
  if [ "$(uname -s)" = Darwin ]; then
    "$CC" -O2 -fobjc-arc -Wall -Wextra -Werror -c desktop/window.m -o libs/window.o
  else
    gtk_flags=$(pkg-config --cflags gtk+-3.0)
    # pkg-config returns one or more compiler options.
    # shellcheck disable=SC2086
    "$CC" -O2 -std=c11 -Wall -Wextra -Werror $gtk_flags -c desktop/window.c -o libs/window.o
  fi
  set -- libs/window.o
else
  set --
fi
# A new archive keeps a previous desktop build from leaking window.o into a terminal build.
ar rcs libs/librk.next.a "$@" libs/endpoint.o libs/grammar.o libs/lua_vm.o libs/utf8proc.o libs/posix.o libs/files.o libs/toml.o libs/config.o libs/child.o
mv libs/librk.next.a libs/librk.a
