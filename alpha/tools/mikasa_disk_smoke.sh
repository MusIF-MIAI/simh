#!/bin/sh
set -eu

python3 alpha/tools/mikasa_disk_golden.py \
    --image "../Alphaserver 1000 (4-266) - Fisica/disco1.img"
python3 alpha/tools/mikasa_apb_read_test.py \
    --sim BIN/alpha \
    --ini alpha/mikasa-fermi-debug.ini
