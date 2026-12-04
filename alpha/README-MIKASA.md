# AlphaServer 1000

Build with `make alpha`, then run `BIN/alpha`. The simulator starts with the
AlphaStation 500au selected. Select a Mikasa processor before booting the
AlphaServer 1000 firmware.

| SIMH command | Processor |
| --- | --- |
| `SET CPU MIKASA-4/200` | 21064, 200 MHz |
| `SET CPU MIKASA-4/233` | 21064A, 233 MHz |
| `SET CPU MIKASA-4/266` | 21064A, 266 MHz |

## Boot an installed system

Use your own AlphaServer 1000 SRM firmware. To extract the SRM payload from
a DEC LFU firmware image, run:

```sh
python3 alpha/tools/extract-lfu-rom.py mksrmrom.exe mksrmrom.payload.bin
```

The following SIMH commands start a 4/266 with an existing writable system
disk. Supply local filenames for the firmware, NVRAM and disk. Use a copy
of the system disk when testing a historical installation.

```
set cpu mikasa-4/266
set cpu 1g
set cpu conhalt
set cpu idle
set mikasa rompayload=mksrmrom.payload.bin
set mikasa nvram=system.rtc
attach -e dka0 system.img
boot cpu
```

At the SRM prompt (`>>>`), enter `BOOT DKA0`. Keep the same NVRAM file
between sessions. Additional targets are DKA100 through DKA600 in steps of 100. ID 7 is
reserved for the controller. For example, `ATTACH -R DKA600 archive.img`
attaches an existing image read-only at target 6.

## OpenVMS installation media

Set DKA100 to an RRD42 CD-ROM and attach the installation image read-only
before `BOOT CPU`. At SRM enter `BOOT DKA100`. The installer can initialize
DKA0, so use a separate target disk. A scripted configuration is provided
in `alpha/mikasa-v73-install.ini`.

## Experimental integer JIT

On Linux x86-64, add `SET CPU JIT` before `BOOT CPU` to try native execution
of frequently revisited sequences of LDA, LDAH, ADDQ, SUBQ, AND, BIS and XOR.
The interpreter is the default. Use `SHOW CPU JIT` to read the number of guest
instructions executed natively, or `SET CPU NOJIT` to return to the interpreter.
Re-enabling the JIT starts a fresh cache and instruction count.

Blocks stay within one mapped RAM page. PAL, memory operations and branches
use the interpreter. Single-step, execution breakpoints and instruction
history also use the interpreter. Run `python3 alpha/tests/jit.py` to compare
both modes on the same instructions and event boundaries.

## Regression checks

Run these commands from the repository root:

```sh
BIN/alpha RegisterSanityCheck
BIN/alpha alpha/tests/500au-io-isolation.ini
BIN/alpha alpha/tests/mikasa-cpu-model.ini
BIN/alpha alpha/tests/ncr-sg-boundary.ini
python3 alpha/tests/mikasa_idle.py
```

The 500au test checks that switching models changes which hardware responds
at the Mikasa memory controller address. The NCR test checks DMA across a
scatter/gather boundary. The idle test exercises timer and interrupt wakeups.
