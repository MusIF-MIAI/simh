#!/bin/sh
# Use the platform compiler unless the matrix selects a specific toolchain.
set -eu
uname -a
cc=${1:-cc}
if ! command -v "$cc" >/dev/null; then
    test "$#" -eq 0
    cc=gcc
fi
"$cc" --version
make=make
if command -v gmake >/dev/null; then
    make=gmake
fi
"$make" --version
mode=${2:-headless}
standard=${3:-}
set -- alpha "GCC=$cc"
if [ "$(uname -s)" = Haiku ]; then
    set -- "$@" --trace SHELL=/bin/bash
fi
if [ "$mode" = headless ]; then
    set -- "$@" NONETWORK=1 NOVIDEO=1
fi
if [ -n "$standard" ]; then
    set -- "$@" "CC_STD=-std=$standard"
fi
"$make" "$@" </dev/null
sh .github/alpha-test.sh BIN/alpha
