#!/bin/sh
set -eu
mkdir -p libs
: "${CC:=cc}"
if [ "$(uname -s)" = Darwin ]; then export MACOSX_DEPLOYMENT_TARGET=15.0; fi
"$CC" -O2 -std=c11 -DUTF8PROC_STATIC -c vendor/utf8proc/utf8proc.c -o libs/utf8proc.o
"$CC" -O2 -std=c11 -Wall -Wextra -Werror -c native/posix.c -o libs/posix.o
"$CC" -O2 -std=c11 -Wall -Wextra -Werror -c native/files.c -o libs/files.o
ar rcs libs/librk.a libs/utf8proc.o libs/posix.o libs/files.o
