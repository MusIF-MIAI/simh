#!/usr/bin/env python3
"""Boot FERMI with persistent qcow2 overlays exported as raw files on Linux."""
import argparse
import fcntl
import json
import os
from pathlib import Path
import stat
import subprocess
import tempfile
import time

REPO = Path(__file__).resolve().parents[2]
ORIGINALS = REPO.parent / "Alphaserver 1000 (4-266) - Fisica"
PROFILE = REPO / "alpha" / "mikasa-fermi-rw.ini"


def write_profile(mounts):
    profile = PROFILE.read_text()
    guard = "echo Run this profile through alpha/tools/mikasa_work_disks.py.\nexit 1\n"
    marker = "; Attach the writable overlays here."
    if profile.count(guard) != 1 or profile.count(marker) != 1:
        raise ValueError(f"Cannot prepare writable profile from {PROFILE}")
    attach = "\n".join(
        f'attach -e dka{unit} "{mounts}/disco{number}.img"'
        for number, unit in enumerate((0, 100, 200, 300), start=1)
    )
    launch = mounts / "mikasa-fermi-rw.ini"
    launch.write_text(profile.replace(guard, "").replace(marker, attach))
    return launch


def mount_disks(work, mounts, processes):
    for number in range(1, 5):
        base = ORIGINALS / f"disco{number}.img"
        overlay = work / f"disco{number}.qcow2"
        if not overlay.exists() and not overlay.is_symlink():
            subprocess.run(["qemu-img", "create", "-q", "-f", "qcow2", "-F", "raw",
                            "-b", base, overlay], check=True)
        attributes = overlay.lstat()
        if not stat.S_ISREG(attributes.st_mode) or attributes.st_nlink != 1:
            raise ValueError(f"Expected an independent regular file at {overlay}")

        info = json.loads(subprocess.check_output(
            ["qemu-img", "info", "-f", "qcow2", "--output=json", overlay]))
        details = info["format-specific"]["data"]
        if (info["format"] != "qcow2" or info.get("backing-filename-format") != "raw"
                or info.get("full-backing-filename") != str(base)
                or info["virtual-size"] != base.stat().st_size
                or "data-file" in details or details.get("corrupt")):
            raise ValueError(f"Unexpected metadata for {overlay}")
        target = mounts / base.name
        target.touch()
        backing = {
            "driver": "raw", "read-only": True,
            "file": {"driver": "file", "filename": str(base), "read-only": True},
        }
        node = {
            "driver": "qcow2", "node-name": "disk", "backing": backing,
            "file": {"driver": "file", "filename": str(overlay)},
        }
        proc = subprocess.Popen(
            ["qemu-storage-daemon", "--blockdev", json.dumps(node), "--export",
             f"type=fuse,id=exp,node-name=disk,mountpoint={target},writable=on,allow-other=off"],
            start_new_session=True,
        )
        processes.append(proc)
        for _ in range(100):
            if target.stat().st_size == info["virtual-size"]:
                break
            if proc.poll() is not None:
                raise RuntimeError(f"Could not mount {overlay}")
            time.sleep(0.05)
        else:
            raise TimeoutError(f"Timed out mounting {overlay}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="persistent overlay directory")
    parser.add_argument("--check", action="store_true", help="verify files and exit before boot")
    args = parser.parse_args()
    work = args.directory.resolve()
    if work == ORIGINALS or ORIGINALS in work.parents:
        parser.error("The overlay directory must be separate from the original images")
    work.mkdir(mode=0o700, exist_ok=True)
    # Serialize creation as well as use of the four related images.
    lock_fd = os.open(work / ".lock", os.O_RDONLY | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    with os.fdopen(lock_fd) as lock, tempfile.TemporaryDirectory(prefix="fermi-", dir="/tmp") as tmp:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        procs = []
        try:
            mount_disks(work, Path(tmp), procs)
            if args.check:
                for image in sorted(Path(tmp).glob("*.img")):
                    with image.open("rb") as disk:
                        print(image.name, image.stat().st_size, disk.read(512)[38:50])
                return
            launch = write_profile(Path(tmp))
            subprocess.run(["BIN/alpha", launch], cwd=REPO, check=True)
        finally:
            for proc in procs:
                if proc.poll() is None:
                    proc.terminate()
            for proc in procs:
                proc.wait()


if __name__ == "__main__":
    main()
