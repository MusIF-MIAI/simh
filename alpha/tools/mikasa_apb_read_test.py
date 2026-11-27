#!/usr/bin/env python3
"""Smoke-test Mikasa APB/IOBOX disk reads against the attached disk image."""

from __future__ import annotations

import argparse
import os
import re
import select
import signal
import socket
import subprocess
import time
from pathlib import Path


CTRL_E = b"\x05"
READ_RE = re.compile(r"MIKASA APB (?:READ|IOBOX READ) .*lbn=(\d+)")
STATUS_RE = re.compile(r"MIKASA APB READ status=([0-9A-Fa-f]+)")
BOOT_BLOCKER_RE = re.compile(r"MIKASA PAL unhandled bootstrap exception ([^\n]+)")


def strip_telnet(data: bytes) -> bytes:
    out = bytearray()
    i = 0
    while i < len(data):
        byte = data[i]
        if byte != 255:
            out.append(byte)
            i += 1
            continue
        if i + 1 >= len(data):
            break
        cmd = data[i + 1]
        if cmd in (251, 252, 253, 254):
            i += 3
        elif cmd == 250:
            end = data.find(bytes([255, 240]), i + 2)
            i = len(data) if end < 0 else end + 2
        else:
            i += 2
    return bytes(out)


def recv_until(sock: socket.socket, needles: tuple[bytes, ...], timeout: float) -> bytes:
    end = time.monotonic() + timeout
    data = bytearray()
    while time.monotonic() < end:
        sock.settimeout(max(0.1, end - time.monotonic()))
        try:
            chunk = sock.recv(65536)
        except socket.timeout:
            continue
        if not chunk:
            break
        data.extend(strip_telnet(chunk))
        if any(needle in data for needle in needles):
            return bytes(data)
    return bytes(data)


def send_remote(port: int, command: bytes, wait: float = 0.2) -> bytes:
    with socket.create_connection(("127.0.0.1", port), timeout=5) as sock:
        sock.sendall(command)
        time.sleep(wait)
        return recv_until(sock, (b"sim>", b">>>", b"APB"), 1.0)


def ensure_no_alpha_process() -> None:
    out = subprocess.run(["ps", "-eo", "pid=,args="], text=True, capture_output=True)
    hits = []
    for line in out.stdout.splitlines():
        line = line.strip()
        if not line:
            continue
        pid_s, _, args = line.partition(" ")
        if "BIN/alpha" in args and "mikasa_apb_read_test.py" not in args:
            hits.append(pid_s)
    if hits:
        raise AssertionError(f"leftover BIN/alpha process(es): {' '.join(hits)}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--sim", required=True)
    parser.add_argument("--ini", required=True)
    parser.add_argument("--image", default="../Alphaserver 1000 (4-266) - Fisica/disco1.img")
    parser.add_argument("--remote-port", type=int, default=23230)
    parser.add_argument("--console-port", type=int, default=23232)
    parser.add_argument("--timeout", type=float, default=90.0)
    args = parser.parse_args()

    ensure_no_alpha_process()
    sim = subprocess.Popen(
        [args.sim, args.ini],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        start_new_session=True,
    )
    log = []
    try:
        deadline = time.monotonic() + args.timeout
        while time.monotonic() < deadline:
            try:
                with socket.create_connection(("127.0.0.1", args.console_port), timeout=1) as cons:
                    banner = recv_until(cons, (b">>>",), 45)
                    if b">>>" not in banner:
                        continue
                    log.append(banner.decode("latin1", "replace"))
                    cons.sendall(b"boot dka0 -fl 0,20000\r")
                    break
            except OSError:
                if sim.poll() is not None:
                    raise AssertionError(f"SIMH exited early with {sim.returncode}")
                time.sleep(0.5)
        else:
            raise AssertionError("console did not become reachable")

        time.sleep(10)
        if sim.stdout is not None:
            end = time.monotonic() + 20
            while time.monotonic() < end:
                ready, _, _ = select.select([sim.stdout], [], [], 0.25)
                if ready:
                    chunk = os.read(sim.stdout.fileno(), 65536)
                    if not chunk:
                        break
                    log.append(chunk.decode("latin1", "replace"))
        remote = b""
        try:
            send_remote(args.remote_port, CTRL_E, wait=0.5)
            remote = send_remote(args.remote_port, b"show mikasa\r", wait=0.5)
            remote += send_remote(args.remote_port, b"ex -m 2000000-20003ff\r", wait=0.5)
        except OSError as exc:
            log.append(f"\n[remote unavailable: {exc}]\n")
        text = "".join(log) + remote.decode("latin1", "replace")
        if "map/write fail" in text:
            raise AssertionError("APB read reported map/write fail")
        if STATUS_RE.search(text) and "8000000000000000" in text:
            raise AssertionError("APB read reported failure status")

        reads = READ_RE.findall(text)
        if not reads:
            raise AssertionError("no APB/IOBOX disk-read trace was captured\n" + text[-4000:])

        blocker = BOOT_BLOCKER_RE.search(text)
        if blocker:
            print(
                f"ok: captured {len(reads)} APB/IOBOX read trace line(s); "
                f"boot blocker: {blocker.group(1)}"
            )
        else:
            print(f"ok: captured {len(reads)} APB/IOBOX read trace line(s)")
    finally:
        if sim.poll() is None:
            os.killpg(sim.pid, signal.SIGTERM)
            try:
                sim.wait(timeout=5)
            except subprocess.TimeoutExpired:
                os.killpg(sim.pid, signal.SIGKILL)
                sim.wait(timeout=5)
        ensure_no_alpha_process()


if __name__ == "__main__":
    main()
