#!/usr/bin/env python3
"""Validate known-good ODS-2 blocks in the recovered Mikasa system disk."""

from __future__ import annotations

import argparse
import struct
from pathlib import Path


BLOCK_SIZE = 512
HOME_LBN = 1
ROOT_LBN = 18


def read_block(image: Path, lbn: int) -> bytes:
    with image.open("rb") as disk:
        disk.seek(lbn * BLOCK_SIZE)
        block = disk.read(BLOCK_SIZE)
    if len(block) != BLOCK_SIZE:
        raise AssertionError(f"LBN {lbn}: short read {len(block)} bytes")
    return block


def u16(block: bytes, off: int) -> int:
    return struct.unpack_from("<H", block, off)[0]


def u32(block: bytes, off: int) -> int:
    return struct.unpack_from("<L", block, off)[0]


def text(block: bytes, off: int, size: int) -> str:
    return block[off : off + size].decode("ascii", "replace")


def plausible_nonzero_block(name: str, block: bytes) -> None:
    if not any(block):
        raise AssertionError(f"{name}: block is all zeroes")
    if sum(1 for byte in block if byte) < 8:
        raise AssertionError(f"{name}: block has too little non-zero data")


def validate(image: Path) -> None:
    block0 = read_block(image, 0)
    home = read_block(image, HOME_LBN)
    root = read_block(image, ROOT_LBN)

    plausible_nonzero_block("LBN 0", block0)
    plausible_nonzero_block("LBN 1", home)
    plausible_nonzero_block("LBN 18", root)

    if text(block0, 0x26, 12) != "AXPVMSSYS   ":
        raise AssertionError("LBN 0: boot block volume label is not AXPVMSSYS")

    struclev = home[0x0D]
    if struclev != 2:
        raise AssertionError(f"home block: expected ODS-2 structure level 2, got {struclev}")
    if text(home, 0x1D8, 12) != "AXPVMSSYS   ":
        raise AssertionError("home block: volume name is not AXPVMSSYS")
    if text(home, 0x1F0, 12) != "DECFILE11B  ":
        raise AssertionError("home block: format name is not DECFILE11B")

    ibmaplbn = u32(home, 24)
    ibmapsize = u16(home, 32)
    if ibmaplbn == 0 or ibmapsize == 0:
        raise AssertionError(
            f"home block: invalid IBMAPLBN/IBMAPSIZE {ibmaplbn}/{ibmapsize}"
        )

    derived = {
        "IBMAPLBN": ibmaplbn,
        "INDEXF header": ibmaplbn + ibmapsize,
        "first index header after bitmap": ibmaplbn + ibmapsize + 1,
    }
    for name, lbn in derived.items():
        plausible_nonzero_block(f"{name} LBN {lbn}", read_block(image, lbn))

    if b"000000.DIR" not in root or b"INDEXF.SYS" not in root or b"BITMAP.SYS" not in root:
        raise AssertionError("LBN 18: root directory entries are not plausible")

    print(
        "ok: LBN 0, 1, 18 and derived ODS-2 blocks validated "
        f"(IBMAPLBN={ibmaplbn}, IBMAPSIZE={ibmapsize})"
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--image", required=True, type=Path)
    args = parser.parse_args()
    validate(args.image)


if __name__ == "__main__":
    main()
