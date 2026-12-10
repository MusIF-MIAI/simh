"""Compare native integer blocks with the Alpha interpreter on Linux x86-64."""
import os
import platform
import re
import subprocess
import sys
import tempfile
from pathlib import Path

SIM = Path(__file__).resolve().parents[2] / "BIN" / "alpha"


def execute(script):
    with tempfile.TemporaryDirectory() as work:
        path = Path(work) / "jit.ini"
        path.write_text(script)
        output = subprocess.check_output(
            [SIM, path], cwd=work, stdin=subprocess.DEVNULL,
            env={**os.environ, "SDL_VIDEODRIVER": "dummy"},
            stderr=subprocess.STDOUT, text=True, timeout=30)
    assert "%SIM-ERROR" not in output, output
    return output


def alu(op, fn, src, operand, dst, literal=False):
    rhs = ((operand << 13) | 0x1000) if literal else operand << 16
    return op << 26 | src << 21 | rhs | fn << 5 | dst


def test(enabled):
    words = [
        0x24318000,  # LDAH R1,-32768(R17)
        0x2042FFFF,  # LDA R2,-1(R2)
        alu(0x10, 0x20, 2, 1, 3), alu(0x10, 0x29, 3, 255, 4, True),
        alu(0x11, 0x00, 4, 3, 5), alu(0x11, 0x20, 5, 128, 6, True),
        alu(0x11, 0x40, 6, 1, 7), alu(0x10, 0x20, 7, 17, 31),
        alu(0x11, 0x40, 7, 127, 7, True), alu(0x10, 0x29, 1, 2, 20),
        alu(0x10, 0x20, 20, 129, 21, True), alu(0x11, 0x20, 4, 21, 22),
        alu(0x11, 0x00, 22, 254, 23, True),
    ]
    words.append(0xC3E00000 | ((-len(words) - 1) & 0x1FFFFF))  # BR back to start
    script = ["set on", "on error exit 1", "set cpu 500au",
              "set cpu " + ("jit" if enabled else "nojit"),
              "dep tlb IMINI[0] 0", "dep tlb IMINI[2] 0",
              "dep tlb IMINI[3] FFFF", "dep cpu PALMODE 0",
              "dep R17 1234567887654321", "dep PC 1000"]
    script.extend(f"dep -l {0x1000+i*4:X} {word:X}" for i, word in enumerate(words))
    state = "ex PC,IR,R1,R2,R3,R4,R5,R6,R7,R20,R21,R22,R23,R31,PCQP,PCCL"

    def run(count):
        script.extend([f"set runlimit {count} instructions", "set noon",
                       "go", "set on", state, "ex JITINS"])

    run(2003)  # Stop in the middle of a cached sequence.
    # PA 0x5008 and 0x1000 hash to the same cache slot. One cold visit
    # must leave the resident 13-instruction translation available. Start
    # each probe with an interpreted branch to allow for an initial event.
    script.extend(["dep tlb IMINI[2] 2", "dep -l 5008 20420001",
                   "dep -l 500c 20420002", "dep -l 5004 C3E00000", "dep PC 1004"])
    run(3)
    script.extend(["dep tlb IMINI[2] 0", "dep -l 0ffc C3E00000", "dep PC 0ffc"])
    run(14)
    script.extend(["dep -l 1004 20420020", "dep PC 1000"])
    run(1000)  # Modify the second word without changing the block address.
    script.extend(["dep tlb IMINI[2] 1", "dep -l 3000 20420008",
                   "dep -l 3004 20420009", "dep -l 3008 C3FFFFFD", "dep PC 1000"])
    run(302)   # Same VA, different physical code.
    script.extend(["dep -l 3ff0 43ff001f", "dep -l 3ff4 43ff001f",
                   "dep -l 3ff8 20420001", "dep -l 3ffc 20420002",
                   "dep -l 4000 20420004", "dep PC 1ff0"])
    for _ in range(7):  # Warm the page tail without fetching the unmapped next page.
        script.extend(["set runlimit 4 instructions", "set noon", "go", "set on",
                       "dep PC 1ff0"])
    run(4)
    script.extend(["dep PC 1ff0"])
    run(4)     # Revisit the page tail with a warm block.
    script.extend(["dep -l 3004 43ff001f", "dep PC 1000"])
    run(60)    # A single eligible instruction is too short to compile.
    script.extend(["dep -l 3004 20420020", "dep PC 1000"])
    run(60)    # A formerly rejected block is now eligible.
    script.extend(["set norunlimit", "dep PC 1000", "set noon", "step 2", "set on",
                   state, "ex JITINS", "dep PC 1000", "break 1004",
                   "set noon", "go", "set on", state, "ex JITINS", "exit 0"])
    output = execute("\n".join(script) + "\n")
    states = re.findall(r"^(PC|IR|R\d+|PCQP|PCCL):\s*([0-9A-F]+)$", output, re.M)
    counters = [int(x) for x in re.findall(r"^JITINS:\s*(\d+)$", output, re.M)]
    assert len(counters) == 11 and len(states) >= 60, output
    if enabled:
        assert counters[1] == counters[0] and counters[2] == counters[1] + 13, counters
        counters = counters[2:]
        assert counters[0] > 0 and counters[2] > counters[1], counters
        assert counters[4] > counters[3] and counters[5] == counters[4], counters
        assert counters[6] > counters[5] and counters[8] == counters[7] == counters[6], counters
    else:
        assert not any(counters), counters
    return states


if __name__ == "__main__":
    if not sys.platform.startswith("linux") or platform.machine() != "x86_64":
        sys.exit("This test requires Linux x86-64")
    assert test(False) == test(True), "JIT and interpreter CPU states differ"
    print("JIT arithmetic, event boundaries, code writes, remapping and stepping passed")
