#!/bin/sh
# These tests run without firmware, installation media or a network interface.
set -eu
exe=$1
"$exe" RegisterSanityCheck </dev/null
for test in mikasa-cpu-model m300x-tc m400-tc es40-ev6 es40-scsi-dma; do
    "$exe" -q "alpha/tests/$test.ini" </dev/null
done
"$exe" -q alpha/tests/es40-cache.ini PLAIN </dev/null
"$exe" -q alpha/tests/es40-cache.ini CACHE </dev/null
if [ "$(uname -s)" = Linux ] && [ "$(uname -m)" = x86_64 ]; then
    "$exe" -q alpha/tests/es40-cache.ini JIT </dev/null
fi
