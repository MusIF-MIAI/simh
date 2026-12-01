"""Check WTINT, event delivery and busy-loop behavior without a guest disk."""
import re
import subprocess
import tempfile
from pathlib import Path


WTINT = """dep -l 1000 3e
dep -l 1004 c3fffffe
dep PC 1000"""

# Enter VMS PAL via SWPPAL, map one instruction page, and run a relocated
# SCH$IDLE tail with a populated idle mask and a hook that simply returns.
SCHEDULER = """dep mikasa PALDAPB 1
dep -l 800 a
dep R17 1200
dep R18 4000
dep PC 800
step 1
dep tlb IMINI[0] 0
dep tlb IMINI[2] 0
dep tlb IMINI[3] ffff
dep cpu DMAPEN 0
dep -l 1000 c3e0007f
dep -l 1100 6bfa8001
dep -l 1200 a2ee1750
dep -l 1204 47ff0419
dep -l 1208 46e50011
dep -l 120c e6200031
dep -l 1210 a74d0048
dep -l 1214 a76d0050
dep -l 1218 6b5a4000
dep -l 121c c3ffff78
dep -l 1750 1
dep -q 48 1100
dep R5 1
dep PC 1000"""


def run(setting, program):
    sim = Path(__file__).resolve().parents[2] / "BIN/alpha"
    # Permit immediate idling on the 100 Hz board clock. The run limit also
    # checks that idle never skips the stop event.
    commands = f"""set cpu mikasa
set cpu {setting}
dep int-clock idle_stable 0
dep mikasa PALOS 1
{program}
set runlimit 1000000 instructions
go
show clocks
exit 0
"""
    with tempfile.TemporaryDirectory() as work:
        script = Path(work) / "idle.ini"
        script.write_text(commands)
        result = subprocess.run([sim, script], capture_output=True, text=True,
                                timeout=30, check=True)
    report = result.stdout
    assert "Run time limit exhausted" in report, report
    ticks = re.search(r"^  Ticks:\s+(\d+)", report, re.MULTILINE)
    assert ticks and int(ticks[1]) > 1, report
    return "Total Time Idled:" in report


if __name__ == "__main__":
    assert run("idle", WTINT)
    assert not run("noidle", WTINT)
    assert run("idle", SCHEDULER)
    # Changing the destination of a discarded register move preserves the
    # loop behavior but invalidates its scheduler signature.
    assert not run("idle", SCHEDULER.replace("47ff0419", "47ff0418"))
    print("PASS Mikasa WTINT, scheduler idle signature, timer and busy loop")
