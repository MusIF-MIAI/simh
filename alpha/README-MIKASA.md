# AlphaServer 1000 "Mikasa" bring-up notes

This directory now contains the first SIMH bring-up slice for an
AlphaServer 1000 4/266, DEC platform name Mikasa.

## Installing OpenVMS Alpha V7.3

Run these commands from the SIMH checkout. The profile uses the Mikasa SRM
payload at `../firmware/as1000/mksrmrom.payload.bin`. Give the installation
its own directory and a fresh 2 GiB target. Run the first command only once.

```sh
mkdir ../vms73-work && truncate -s 2G ../vms73-work/system.img
make alpha
BIN/alpha alpha/mikasa-v73-install.ini /path/to/AG-QSBZE-BE.iso ../vms73-work/system.img
```

At `>>>`, enter `BOOT DKA100`. This is the RRD42 containing the OpenVMS
Alpha distribution CD (volume `ALPHA073`). Enter the date and time if asked.
Choose option **1** to install, **INITIALIZE**, then **DKA0:** for the new
system disk. Check the target name before confirming initialization. Select
a SYSTEM password and answer the cluster and software questions for your site.

When installation completes, shut down the standalone environment with option
**8**. At the SIMH `sim>` prompt, `BOOT CPU` returns to SRM. Enter
`BOOT DKA0` to start the installed system. Its first startup runs AUTOGEN
and requests a reboot. If SIMH stops at `sim>` again, repeat `BOOT CPU`
and `BOOT DKA0`. After `SYSTEM job terminated`, press Return for the console
login. Use the same disk and its adjacent `.rtc` file on subsequent starts.

## Sound playback on FERMI

Add `SET WSS ENABLED` before `BOOT CPU` and use a SIMH build with SDL2
audio. WSS exposes an AD1848-compatible ISA playback device at ports
0x604–0x60b. The usual 0x530 address overlaps the Mikasa operator panel.
The codec supports programmed I/O and primary 8237 playback DMA. Recording
and FM synthesis are unimplemented.

To play the DEC sample on OpenVMS Alpha V6.2, transfer
`alpha/tools/wssplay.c` as text to a writable guest directory. In that
directory, run these commands from an account authorized for PFNMAP:

```text
$ CC WSSPLAY.C
$ LINK/NOUSERLIBRARY WSSPLAY.OBJ
$ SET PROCESS/PRIVILEGE=PFNMAP
$ RUN WSSPLAY
```

WSSPLAY reads `SYS$EXAMPLES:SOUND_SAMPLE.SND` by default (8 kHz signed
16-bit little-endian stereo). It also plays mono or stereo 8 kHz mu-law
Sun AU files. To supply a filename from the same directory:

```text
$ WSSPLAY :== $'F$ENVIRONMENT("DEFAULT")'WSSPLAY.EXE
$ WSSPLAY SYS$COMMON:[SYSHLP.EXAMPLES.DECW]BIKE-HORN.AU
```

This diagnostic accesses the codec directly and needs exclusive use of
the board. On a FERMI V6.2 test boot, the full 225,942-frame DEC sample
reached SDL in order. The capture included 0.768 seconds of extra silence
across the 28-second clip. Programmed I/O depends on guest scheduling.

For applications that use a device driver, `CLUE CONFIG` in SDA showed
only the motherboard in EISA slot 0. Autoconfiguration did not create
`AUA0:`. Manually connecting `SYS$MSBDRIVER` left it offline. OpenVMS
versions before V7.1 also omit the ISA option ID from EISA bus structures,
which complicates automatic driver selection. See the [OpenVMS System
Manager's Manual](https://www.zx.net.nz/mirror/h30266.www3.hp.com/odl/vax/opsys/vmsos73/vmsos73/6017/6017pro_027.html).

FERMI's original Motif DECsound uses the older `SOA0:` interface. Its
`-play` command returned `%DIVA-E-ASSNFAIL` on the same test system.
The host-side regression runs with `python3 alpha/tests/mikasa_wss.py` and
checks the PCM delivered to SDL, DMA terminal count and the PIC interrupt.

## Reproducing the FERMI boot

Build with `make alpha` and run `BIN/alpha RegisterSanityCheck`. Start the
simulator with your four writable working disk images attached to DKA0,
DKA100, DKA200 and DKA300. At the SRM prompt enter `BOOT DKA0`. For verbose
OpenVMS bootstrap messages use `BOOT DKA0 -FL 0,10000`. Both commands take
their effective flags from SRM. The debug profile
`BIN/alpha alpha/mikasa-fermi-debug.ini` attaches the original images read-only.

For a local profile named `fermi.ini`, run `BIN/alpha fermi.ini` in a
VT-compatible terminal. Enter `BOOT DKA0` at `>>>`. Once OpenVMS prints
`SYSTEM job terminated at` and the accounting summary, press Return on
OPA0 for `Username:`. The recovered site's interactive DCL prompt is
`$Fermi: `. Its login procedures query the terminal type.

To release host CPU while the guest is idle, add `SET CPU IDLE` before
`BOOT CPU` in the local profile. At the SIMH prompt, `SHOW CPU IDLE`
reports the setting and `SHOW CLOCKS` reports accumulated idle time.
`SET CPU NOIDLE` restores the default. Mikasa recognizes PAL WTINT and the
OpenVMS Alpha V6.2 and V7.3 scheduler idle loops after timer calibration. A guest
with runnable background processes can keep a host core busy at the DCL prompt.

The debug and writable profiles select `SET MIKASA REFERENCEBOOT` before
`BOOT CPU`. SRM starts APB, which prepares the file cache, passes its virtual
address to SYSBOOT, and keeps that mapping across the transfer. The comparison
disables selected SYSBOOT pre-instruction, memory translation, file and
instruction-fetch assists. Host PAL and firmware callbacks still run.

In the reference boot, SYSBOOT allocates NPAGEVIR, loads SYS$PUBLIC_VECTORS
and SYS$BASE_IMAGE, and initializes the primary CPU database and kernel stack.
SYSBOOT scans the remapped directory cache, loads SYS$CNBTDRIVER.EXE and
transfers control to EXEC_INIT. OpenVMS V6.2 builds its PFN database,
deletes the bootstrap VA space and initializes the boot driver. The guest
retains its relocated SWRPB and loads EXCEPTION.EXE and subsequent executive
images. On the four FERMI disks, SRM supplies the EISA slot header at physical
address 0x349D0. The reference path preserves its HWRPB pointer and advertises
the header page as console-owned so OpenVMS can read it during IOCONFIG.

SRM START enters APB with the OpenVMS bootstrap PS of 0x1F00. The guest
initializes its serial interrupt callbacks before IRQ4 is delivered. INITIODB
loads SYS$TTDRIVER, SYS$PKEDRIVER and SYS$DKDRIVER, disconnects the primary
boot driver, and returns to EXEC_INIT. The scheduler starts SWAPPER. After
`%SWAPPER-I-SYSDISK`, the guest waits for the volume-valid bit in DKA0's
unit control block at FFFFFFFF8105B280. An earlier boot with flags zero stayed
in this loop with status 08000110 (online and busy). The driver had queued
its initialization callback at IPL 8. A translation miss partway through a
PAL INSQUEL/D left the backward link partially written and the callback
became unreachable. Absolute longword queue operations now translate every
destination with write access before updating any link. Run
`BIN/alpha alpha/tests/mikasa-absolute-queue.ini` to check fault and retry
for both direct and deferred insertion and removal.
On FERMI V6.2, DKDRIVER submits request FFFFFFFF8105C480 at FFFFFFFF8017A4F8
and returns with R0=1. At the disk wait, the queue headed at FFFFFFFF81824820
still contains one entry, the DKA0 UCB. Its forward and backward links point
to the head, and UCB+0x18 holds the request pointer. A watchpoint on the head (physical
0x4A4820 in this capture) shows the guest consuming it at FFFFFFFF800204A4
and reinserting it through INSQUEL/D at FFFFFFFF8001EEA0 during the wait. The PKEDRIVER call at FFFFFFFF8016EB2C
passes a different request (FFFFFFFF8105C2C0). On the DKA0 retry path,
PKEDRIVER tests bit 0 of the longword at FFFFFFFF8105BE60. When clear,
the branch at FFFFFFFF8016AB2C leads to a return status of 0x84.
FERMI programs RTC registers A/B to 0x26/0x46. The periodic service runs
at 1024 Hz with this setting, while the UART poll and PIT stay at 100 Hz.
During a longer boot, the PKEDRIVER call at FFFFFFFF8017241C returns with
R0=1. At FFFFFFFF8017246C the driver writes 0x101 to its controller flags.
With the live SCRIPTS descriptor base, a FERMI boot transfers the 36-byte
INQUIRY response in two segments (16 bytes to 0x01020B10 and 20 bytes to
0x01020B20). The former DATA IN interrupt fallback returned DSPS=9. PKEDRIVER rejected
this at FFFFFFFF80175C9C with bugcheck 0x19C (INCONSTATE). Resuming SCRIPTS
after the last DMA segment delivers the script's INT operand (0x10 in
the FERMI trace). After READ CAPACITY, the driver issues MODE SENSE.
A short reply switches the bus from DATA IN to STATUS. Masked CMP must
leave ISTAT.SIP clear so the enabled phase-mismatch interrupt is delivered.
For MODE SENSE(10) page 1 the target returns 28 bytes, even though FERMI
requests 1024. Stop at the second DATA MOVE so the mismatch reports DSP
0x0100054C, DSA 0x01018D08, and 228 bytes remaining in that MOVE.
The FERMI driver then resumes SCRIPTS and requests the changeable mode page
(1A 00 41 00 FF 00).
With the former fixed recovery byte (0x80), FERMI inspects bits 7, 5, 2,
and 1 of page 01h and returns status 0x8C on its initialization path.
Mikasa now uses the existing SIMH disk recovery page (0x26). FERMI
reads format and geometry pages and issues two 8192-byte READ(10)
commands. Read-only and writable boots reach SWAPPER-I-POOL and
SWAPPER-I-INIT. During SWAPPER-I-INIT the return address at FFFFFFFF83F95F48 is
backed by physical 0x55F48. An interrupt-time PAL refill formerly mapped
the stack to 0x14E17F48 via an assisted-bootstrap image alias. On a
reference boot the guest page tables govern this address. The restored R26
is FFFFFFFF840A1580. Keep the same alias restriction on instruction
refills: the first paged call at FFFFFFFF8009C764 targets FFFFFFFF83F98960.
FERMI reaches SWAPPER-I-CREPRC and SWAPPER-I-MAINLOOP on both read-only
disks and disposable writable copies. SWPCTX selects PCBB 0x988080 and a
READ(10) returns the SYSINIT.EXE;1 file header from DKA0 LBN 0x3FF2E9.
The PAL AST enable mask must be visible to the EV4 interrupt evaluator:
otherwise the kernel AST remains pending and the guest waits on a zero
completion word at 0x7FF91938. With delivery enabled, the guest reads the
first image blocks at LBNs 0x459939 and 0x45993A. At PC FFFFFFFF84044674 the loader executes
`LDL R2,40(R23)` in executive mode with R23 = 0x80000. At PTBR
0x996000 the level-two entry is 0x100. A kernel-only identity refill
used to turn this missing translation into an immediate access violation.
The loader had also stored a section PTE at VA FFFFFFFF818C0200
through the assisted bootstrap's fixed nonpaged-pool mapping. With physical
address 0x12EC0200 used for that store, OpenVMS later saw an empty leaf
table and SYSINIT exited with PROCGONE. In a reference boot the guest
now pages in the table on demand. The data TLB entry for the store is
0x4E240101319 in the FERMI trace, and the load at FFFFFFFF84044674
completes with R2 = 4. The SRM serial PUTS callback raises the UART transmit-empty interrupt
and returns the number of bytes sent. GETC consumes the same UART receive
buffer as the serial device. SYSINIT now prints its progress and asks for
the date and time. On disposable writable disks it accepts input in
`DD-MMM-YYYY HH:MM` format and initializes the page and swap files.
XQP initialization previously stopped with bugcheck 0x5B4 after PROBER
at FFFFFFFF800A4100 rejected VA 0x7EF6E000. Its leaf PTE is 0x1100,
which grants kernel read and write access to a nonresident page.
PROBER and PROBEW now test the leaf access bits independently of validity.
During the system disk mount, XQP uses INSQTIL at FFFFFFFF84007840.
The OpenVMS interlocked insert returns 1 for the first entry, 0 for a
subsequent entry and -1 for a busy secondary interlock. Returning 0 on
the first insert left SYSINIT waiting for the queued request. On writable
overlays, FERMI now mounts DKA0, defines SYS$TOPSYS, starts the STARTUP
process and prints `%SYSINIT-I-FINISH`. Run
`BIN/alpha alpha/tests/mikasa-queue-insert.ini` to check these results
for head and tail insertion with both link widths and the resident forms.
The test also retries a faulting insert after its successor becomes
accessible. A fault must leave the original queue unlocked.

During STARTUP, INSQUEL/D at FFFFFFFF800248D8 spans multiple pages.
Previously, each retry evicted one of the translations for 7FF72540
and 7FF74064. The Mikasa data TLB now advances its replacement pointer
on a lookup only when the selected entry needs protection, and leaves it
alone on hits in round-robin mode.

A mode change must also validate its destination stack before replacing
R30. An earlier trace shows a user-mode load at FFFFFFFF80000120 with
R30 still pointing at the executive stack (7FF95FC0).
`BIN/alpha alpha/tests/mikasa-chme-stack.ini` checks the fault path,
then takes CHME on a valid executive stack and returns through REI.
On four fresh writable overlays FERMI mounted the system disk and the
FERMI_USR, FERMI_USR1 and SPOOL volumes. OpenVMS completed site startup
and enabled 64 interactive logins. After the SYSTEM startup job ended,
Return on OPA0 produced the university banner and an interactive
`Username:` prompt. A later flags-zero boot also accepted the SYSTEM
login, mounted all four disks, wrote and reread a scratch file and
logged out. Continuous operation over longer intervals remains untested.

A stall immediately after `Start DECnet phase IV` was traced to an
OPA0 write. STARTUP had created NETACP and was waiting on event flag 29
to print its PID. IRQ4 was unmasked with the UART request still high and
no edge latched in the PIC. The SRM console callbacks now rearm the
UART interrupt enables as the firmware COM driver does. Run
`BIN/alpha alpha/tests/mikasa-console-interrupt.ini` for the callback,
CTB and PIC regression.

To test Ethernet on loopback, bind a UDP peer on 127.0.0.1 and run
`attach tulip udp:40000:127.0.0.1:40001` before boot, substituting
the peer's port for 40001 and a free simulator port for 40000.
`show tulip` confirms the attachment. In the FERMI boot SRM detected
the 21040 in PCI slot 11. Earlier builds advertised PCI revision 0x02.
With or without UDP, DECnet reported DEVOFFLINE for EWA-0 and MultiNet
failed to read the se0 MAC.
Through MultiNet initialization the UDP peer saw only SIMH's initial
reflection probe. Breakpoints on the emulated CSR byte-read and
longword-write handlers recorded no calls during network startup. With
the corrected station PROM, slot 11 INTA routing and PCI revision 0x23,
the FERMI driver selected 10BaseT and DECnet reported EWA-0 circuit up
in a loopback UDP boot. Communication with a peer node remains untested.

The VMS PAL path delivers RTC interrupts at SCB vector 0x600 and IPL 22.
Software interrupts at vectors 0x580 and 0x570 also reach the guest.
The absolute queue removal PAL calls return the removed entry in R1.
Use `MIKASA_TRACE_PAL_FRAME=1` to inspect interrupt vectors and saved PCs.

Run `BIN/alpha alpha/tests/ncr-relative-wait.ini` to test the NCR without
a disk image. It starts SCRIPTS through the PCI memory BAR, wakes a relative
WAIT RESELECT with SIGP, checks the read-to-clear CTEST2 latch from SCRIPTS,
and acknowledges the resulting interrupt through DSTAT. It also checks
that RETURN uses the target in TEMP after SCRIPTS rewrites it.
`BIN/alpha alpha/tests/ncr-select-dsa.ini` changes the descriptor table base
from SCRIPTS before SELECT FROM and checks the selection timeout for an
unattached target. `alpha/tests/ncr-inquiry-dma.ini` checks a 36-byte
INQUIRY split across two DMA buffers and the subsequent INT operand in DSPS.
It checks that masked Function Complete sets SIST0.CMP without asserting
ISTAT.SIP, and starts a second command after WAIT DISCONNECT. A missing
DATA IN MOVE must leave unrelated DMA buffers intact.

Run `BIN/alpha alpha/tests/signed-compare.ini` for CPU comparisons and
`BIN/alpha alpha/tests/high-insert.ini` for aligned and unaligned byte
insertion across quadword boundaries. For the previous assisted
configuration, enter `DO alpha/mikasa-fermi-debug.ini historical`
at the simulator prompt. Capture console output and CPU history separately.

For persistent writes use
`python3 alpha/tools/mikasa_work_disks.py /path/to/fermi-overlays` on Linux.
The helper uses QEMU and FUSE to expose four persistent qcow2 overlays backed
by the original captures. Add `--check` to check that the mounts work and exit.
At the SRM prompt, enter `BOOT DKA0`. Mikasa supplies the host's local date
and time through the RTC. On the first boot of the historical disk, OpenVMS
can ask you to confirm the date. Keep the same writable overlays on subsequent
boots so OpenVMS retains its updated time reference.

On FERMI, use `SHOW TIME` to check the guest clock. OPCOM timestamps each
message separately from the DECnet event inside it. The recovered Phase IV
`EVL.EXE` rejects November 2026 in its date converter (file offset
`0x95f4`). Its caller still copies the three output fields. In one boot,
those fields decoded as January 1977, 1991 and 2000 while OPCOM continued
to report November 2026. Diagnose an EWA-0 circuit fault using the event
code and reason.

## Selecting an AlphaServer 1000 processor

Select the CPU module before `BOOT CPU`. The three EV4-family modules use the
Mikasa APECS system board and the same EV4 SRM payload. `SHOW CPU MODEL`
reports the selection. Existing profiles using `SET CPU MIKASA` select the
4/266.

| SIMH command | Processor | Nominal clock |
| --- | --- | --- |
| `SET CPU MIKASA-4/200` | DECchip 21064 (EV4) | 200 MHz |
| `SET CPU MIKASA-4/233` | DECchip 21064A (EV45) | 233 MHz |
| `SET CPU MIKASA-4/266` | DECchip 21064A (EV45) | 266 MHz |

FERMI's original system disk contains a hardware restart parameter block
at byte offset `0x9d93c400`. Its processor slot identifies a 21064A-2
(`0x0000000200000006`), its cycle counter frequency is 266666666 Hz, and
its firmware system name is `AlphaServer 1000 4/266`. Select the 4/266 to
reproduce this configuration. In OpenVMS, enter
`WRITE SYS$OUTPUT F$GETSYI("HW_NAME")` to read the guest's model name.

## Current scope

Implemented:

- `SET CPU 1G`
  - Added because the recovered Fisica dump was tested with 1024 MB under SRM.
- SRM-style raw disk devices:
  - `DKA0`
  - `DKA100`
  - `DKA200`
  - `DKA300`
  - `DKA400`, `DKA500`, `DKA600` (ID 7 belongs to the controller)
- Mikasa platform hardware shell:
  - APECS/DECchip 21071 now exposes the Comanche `0x180000000` register
    block and the EPIC `0x1A0000000` register block through the same system
    DIB.
  - APECS PCI config cycles decode across the full 512 MB sparse aperture at
    `0x1E0000000`, so type-1 probes outside bus 0 return normal absent-device
    config data instead of falling through as unhandled host-bridge I/O.
  - The default Cirrus GD5446-compatible VGA probe shell is present at PCI slot 2. It
    exposes the expected PCI identity and writable BAR/command fields, handles
    legacy VGA indexed I/O ports, and absorbs legacy VGA memory plus option-ROM
    probes through both the PCI option-ROM BAR and low `0xA0000..0xCFFFF`
    ranges without latching false `EPIC.NDEV` errors.
  - EPIC sparse PCI memory accesses now use `HAXR1` for high-address
    extension, and EPIC DMA window registers preserve the documented writable
    fields used by the PCI DMA mapper.
  - Sparse PCI memory HAXR1 extension is suppressed for the low 16 MB legacy
    region, matching the APECS `REG1` behavior used by FreeBSD. This keeps
    SRM legacy probes such as `0xC0000` in low ISA/VGA space even if HAXR1
    still contains high PCI address bits from a previous BAR probe.
  - Sparse-memory device BAR decode now compares against the full
    `HAXR1`-extended PCI address, which lets firmware-assigned `0x81000000`
    NCR/Tulip BARs reach the emulated register windows.
  - EPIC now models `HAXR0`, `HAXR2`, `PMLT`, the eight TLB tag/data entries,
    `TBIA`, direct PCI DMA windows, and SGMAP DMA windows backed by the
    programmed TBASE scatter/gather table.
  - Comanche and EPIC status/error register writes are masked to documented
    fields, with write-one-to-clear behavior for error latches.
  - Comanche control, tag-enable, video-frame, bank base/config, and timing
    register writes are also masked to documented fields; presence-detect
    registers are read-only.
  - Absent PCI sparse/dense memory accesses latch EPIC `DCSR.NDEV` with
    PEAR/SEAR error addresses.
  - ISA legacy DMA controller registers, ISA DMA page registers, and a minimal
    floppy-controller shell are present so standard I/O probes do not fall
    through to unhandled ports.
  - The 8042 controller connects a PS/2 keyboard and a three-button mouse.
    DECwindows uses the SRM raw keyboard and mouse channels, OPA2 and OPA3.
    The serial console on OPA0 remains available during a graphics session.
- Mikasa SRM firmware loader:
  - `SET MIKASA ROM=<path>` accepts the AlphaServer 1000 LFU SRM image
    `mksrmrom.exe` and AXPbox-style `decompressed.rom` files.
  - LFU images are not treated as raw ROM bytes. The loader validates the LFU
    header, skips the `0x240` byte wrapper, and starts the embedded SRM payload
    at `0x00900000`.
  - `SET MIKASA ROMPAYLOAD=<path>` loads a payload already extracted from the
    LFU wrapper. This is the preferred config path for repeatable local boots.
  - `BOOT CPU` starts the loaded SRM image, matching the VAX SIMH convention
    where CPU boot enters the platform firmware.
  - The real `mksrmrom.exe` now runs through ROM copy/decompression, probes
    PCI/EISA, passes the Mikasa ICU presence check, detects the on-board
    `pka` NCR 53C810 SCSI function, and prints the DEC/MIKASA SRM banner:

    ```text
    EPICbus 0, slot  6 -- pka -- NCR 53C810
    V5.4-101, built on Mar 24 1999 at 13:58:27
    ```

  - COM1 receive interrupts are now delivered through the SRM-programmed 8259
    path. SRM enables COM1 `IER=0x0B`, unmasks PIC IRQ4, the APECS PCI IACK
    cycle returns vector `0x04`, and the firmware reads the UART receive
    buffer.
  - COM1 transmit-empty interrupt handling is present. The post-banner SRM
    console driver depends on the 16550 THRE interrupt advertised through IIR;
    without it, the firmware reaches its console loop but leaves the `>>>`
    prompt queued.
  - The 8259 pair now honors ELCR edge-vs-level triggering: reserved ELCR bits
    read as zero, edge IRQs latch only on rising edges, level IRQs track the
    asserted input line, and active level IRQs can reassert after EOI.
  - The ISA 8254 PIT is modeled with count/status latches, read-back,
    low/high-byte reloads, channel countdown, and IRQ0 pulses through the PIC.
    Channel 2 gate/output is reflected through port `0x61`, one-shot/strobe
    modes are handled as one-shot timers, and the platform service timer is
    calibrated at 100 Hz to drive RTC and UART polling.
  - The RTC model latches MC146818 periodic/update/alarm flags independently
    from interrupt enables, recomputes IRQF from status B, and coalesces
    higher periodic rates onto the 100 Hz platform tick.
  - The 8042 model can raise keyboard and auxiliary mouse output-buffer
    interrupts through PIC IRQ1/IRQ12 when enabled by the controller command
    byte.
  - Ctrl-P on the serial console is also latched as an OCP Halt request while
    the byte remains visible to the UART receive path.
  - The OCP/LCD shell keeps display DDRAM state separate from the Ctrl-P halt
    latch, and reports the LCD status register as busy clear instead of
    echoing command-address bits as a permanent busy state. Command and data
    writes also raise a short synthetic LCD busy transition for SRM polling
    loops.
  - The DECchip 21040/Tulip shell can raise the platform ICU IRQ 0 (PCI slot 11 INTA) when
    masked CSR5 status bits are enabled in CSR7.
  - `DEP MIKASA SCCSCALE <n>` can be used as a debug accelerator for SRM
    delay loops. The default is `1`, which preserves the normal PAL `RSCC`
    counter behavior.
  - `SET MIKASA NVRAM=<path>` loads or creates a 128-byte MC146818-compatible
    RTC/NVRAM image. RTC writes are persisted immediately when this is set.
  - For FERMI's on-board Cirrus GD5422, add these lines before `BOOT CPU`:

    ```text
    SET MIKASA VGA=CIRRUS5422
    SET MIKASA VGAROM=../firmware/as1000/cirrus-gd5422-v100d.rom
    SET MIKASA EISANVRAM=fermi-eisa.bin
    ```

    The last command opens an 8192-byte EISA configuration image. A new
    image uses the selected hardware profile. For CIRRUS5422 it contains
    the DEC5000 motherboard in slot 0 with the eight default functions
    from Digital's `!DEC5000.CFG`. The expansion slots start empty.
    Existing images are loaded verbatim, and guest writes persist immediately.
    Without a file, configuration survives SIMH resets within one session.
    The RTC uses its own 128-byte image.

    Supply a separate ISA GD5422 video BIOS in linear byte order. SRM reads
    it at C0000 and runs its initialization code before booting OpenVMS.
    FERMI V6.2 probes the chip ID through extended register CR27, which is
    locked at power-on. The tested 32 KiB v1.00d ROM has SHA-256
    `d341111018be78ef290463d05201883d12e502f5ac1e2128f6c12582c3d1dbc0`.
    The [Boca Research card dump](https://www.wafflenet.com/bios.html)
    stores even bytes in the first half and odd bytes in the second.
    Interleave the halves before loading it. `SHOW MIKASA VGA` reports the
    selected adapter. `VGA=ENABLED` selects the PCI probe device in slot 2,
    and `VGA=DISABLED` disables video.
  - The GD5422 models 512 KiB of video RAM, linear and banked packed-pixel
    access, and a 256-entry DAC. In an SDL build a window opens when the
    guest programs 800×600 at 8 bits per pixel and enables the display.
    The GD5422 hardware cursor is drawn over the framebuffer. Text and
    planar graphics modes are not implemented.
    At the serial SRM prompt, enter `BOOT DKA0`. During a normal FERMI V6.2
    startup, `SYS$GQEDRIVER` brings `GQA0:` online and DECwindows draws
    its login dialog in the simulator window. Left-click inside the window
    to capture the keyboard and mouse. Press Ctrl and the right Shift key
    together to release them.
    To test a full session, sign in, open a DECterm and enter `SHOW TIME`.
    A gray screen after authentication previously left `DECW$LOGINOUT`
    retrying a kernel load from an absent process page. The PAL page-table
    walk now restricts low bootstrap mappings to the SYSBOOT address space.
    To test the registers and framebuffer independently, run
    `python3 alpha/tests/mikasa_cirrus.py BIN/alpha`. Add
    `--screenshot scanout.bmp` in a graphical session to verify SDL output.
    Run `python3 alpha/tests/mikasa_ps2.py BIN/alpha` to check the controller,
    keyboard commands, mouse packets and IRQ routing.
  - `SET MIKASA HALT=IN|OUT` controls the current emulated front-panel Halt
    input for repeatable SRM tests. `HALT=IN` is visible to the current OCP
    status path as bit `0x40`, but SRM still remains in the same post-banner
    polling helper; this proves that bit alone is not the complete
    Halt-to-console behavior.
- OpenVMS Alpha APB direct loader:
  - Reads LBN/count from the primary boot block offsets used by the dump.
  - Loads the primary bootstrap at physical `0x00200000`.
  - Enters it at virtual `0x20000000`, matching `EXE$K_PRIMBOOT`.
  - Builds a minimal HWRPB at physical `0x00380000`, visible at virtual
    `0x10000000`, matching `EXE$K_HWRPB`.
  - Builds bootstrap page tables and preloads EV5 ITB/DTB entries for HWRPB,
    APB, and the bootstrap page-table window.
  - Handles APB bootstrap TLB misses against the minimal boot page tables.
  - Handles the APB unaligned load/store traps reached while parsing ODS-2
    structures.
  - Emulates the APB memory mailbox disk path used before firmware callbacks
    are reached, including the DMA descriptor window used for multi-block
    reads.
  - Handles the VMS queue/probe PAL calls reached by the APB bootstrap path.
  - Exposes CTB/CRB console callback descriptors and generic callback handlers
    for environment variables and DKA-backed open/read/write services.
  - Passes APB flags in `R5`.
  - Passes HWRPB physical address in `R16`.

Not implemented yet:

- Complete real Mikasa 21071 PCI host bridge behavior. The current Comanche
  and EPIC models cover the register and DMA paths reached so far, but error
  cause generation, remaining HAE/config details, and PCI corner cases are
  still incomplete.
- Full NCR/Symbios 53C810 SCRIPTS/DMA execution. The current frontend handles
  simple script walking, `SEL_ABS`/`SEL_TBL`, table-indirect command/data/status
  moves, controller interrupt status, common SCSI-2 disk commands, and per-target
  REQUEST SENSE state. The integrated controller's PCI interrupt line is
  initialized to ICU IRQ 12, matching the AlphaServer 1000 platform route. Data
  payloads can now span multiple data-phase MOVE segments, but the frontend is
  still not a complete SCRIPTS processor. The 256-byte I/O and memory BAR
  windows mirror the operating registers through both `0x00..0x7f` and
  `0x80..0xff`, matching the documented 53C810 register aliases.
  `DIEN`, `SIEN0`, and `SIEN1` now mask IRQ assertion while `DSTAT`/`SIST`
  status bits remain latched until read.
  Handled SCRIPTS fetches and command/data/status/message MOVE transfers now
  update visible `DBC`, `DNAD`, `DSP`, and `DSPS` progress registers.
  SCRIPTS `INT` completion interrupts now prefer the real second-word value
  from the script in `DSPS`, falling back to synthetic phase markers only when
  the current frontend cannot find a matching script interrupt. `DSTAT` causes
  are preserved until the CPU reads the status register, and unhandled
  fetch/DMA script paths raise `DSTAT.BF` instead of failing silently.
  `DSTAT`, `SIST0`, and `SIST1` now have a second-level interrupt stack, with
  the stacked `DSPS` value preserved for DMA interrupt causes.
  Zero-byte direct Block Move and Memory Move instructions raise `DSTAT.IID`,
  SCRIPTS Load/Store memory accesses into the controller's own memory-mapped
  register window also raise `DSTAT.IID`, and select timeouts clear the
  expected-disconnect bit.
  Transfer Control phase compares now use the documented phase field in bits
  `26..24`, and non-SELECT control scripts can execute to a halting `INT` or
  wait state instead of being treated as a bus fault.
  `INTFLY` is treated as non-halting and sets `ISTAT.INTF`, with CPU
  write-one clearing, while auxiliary script scans suppress `INTFLY` side
  effects and no longer clobber visible `DBC`/`DSP`/`DSPS` fetch-progress
  registers. Auxiliary scans also suppress SCRIPTS register-op, load/store,
  and memory-copy writes while preserving local SFBR/carry state for
  conditions.
  `SELECT`, direct/table MOVE discovery, scatter/gather MOVE collection, and
  completion `INT` lookup now use a shared SCRIPTS scan pass so conditional
  flow and non-side-effect state stay consistent across the high-level NCR
  frontend.
  SCRIPTS `SET`/`CLR` now implement the documented carry, ACK, ATN, and
  target-mode side effects in `SOCL`, `SBCL`, and `SCNTL0`.
  SCRIPTS `SELECT` now latches the destination ID, table-indirect `SXFER` and
  `SCNTL3` values, and select-with-ATN state into the visible controller
  registers. `WAIT DISCONNECT` now clears connected state as a legal bus-free
  transition, sets `SSTAT2.LDSC`, and clears `SCNTL2.SDU`. `WAIT RESELECT`
  now records an explicit wait state; real reselect events are still not
  generated, but `ISTAT.SIGP` aborts the wait by jumping to the alternate
  address and `CTEST2` mirrors/clears the visible `SIGP` bit on read. `TEMP`
  is updated for SCRIPTS `CALL`/`RETURN`, host ID defaults are exposed through
  `SCID`/`RESPID`, and SCRIPTS register writes use the same writable masks for
  visible controller registers. SCRIPTS Load/Store is decoded separately from
  Memory Move using the documented three-bit instruction type, retains its
  two-longword length, enforces the documented alignment/count limits, rejects
  chip register-window target addresses with `DSTAT.IID`, and does not load
  `SFBR`; Memory Move can access the NCR register windows and loads visible
  `TEMP`. Script tracing uses the same three-bit instruction type for
  Load/Store versus Memory Move. `ADDER` is preserved as read-only and
  updated by `CTEST5.ADCK`/`CTEST5.BBCK` pulse writes, which also update
  `DNAD`/`DBC` and auto-clear the pulse bits. `SIEN1` is masked to the
  documented `STO`, `GEN`, and `HTH` enable bits.
  Additional driver-probed registers now use
  writable masks (`CTEST2/5`, `DMODE`, `DCNTL`, `MACNTL`, `STIME1`,
  `STEST1/2/3`, and `SIEN1`), `DCNTL.PFF` auto-clears after the emulated
  prefetch flush, and `DCNTL.IRQD` suppresses IRQ output without clearing
  latched status. `STIME1` now masks reserved bits and preserves only
  `GEN[3:0]`. `MESSAGE OUT` buffers are now parsed before command
  execution: `IDENTIFY` records the LUN, queue tags are retained, extended
  messages are skipped cleanly, and ATN is cleared after the handshake.
  Standard INQUIRY responses now transfer only the bytes advertised by the
  additional-length field, so allocation lengths larger than the response do
  not make the target pad DATA IN to the initiator's full request.
  `CTEST3` now preserves the 53C810 revision nibble and handles FIFO
  clear/flush writes against the local FIFO-empty model. `DFIFO.BO[6:0]`
  mirrors the low seven bits of `DBC`, so documented FIFO residual
  calculations report an empty FIFO. `SFBR`, `SIDL`, and
  `SBDL` are updated from handled input phases, with DATA IN leaving the last
  transferred byte visible, while command/data/message output phases update
  `SODL`/`SBDL`. Host and SCRIPTS
  writes preserve read-only `SSID`, `SBCL`, `SIDL`, and `SBDL`; writes to
  `SODL` update the output and bus data latches. `SCNTL3`, `SCID`, `SDID`,
  `GPREG`, `GPCNTL`, and `STEST3` writes are masked to documented 53C810
  fields, and `STEST3.CSF` clears the local SCSI FIFO/latch-full status as a
  self-clearing bit. SCRIPTS selection attempts now expose the
  won-arbitration status bit in `SSTAT0`.
  `DMODE.MAN`
  manual-start mode is honored, so `DSP` writes only auto-start SCRIPTS when
  manual-start is clear; `DCNTL.SSM` single-step mode also requires
  `DCNTL.STD` instead of auto-starting from `DSP`, and a single-step start now
  executes one visible SCRIPTS instruction before raising `DSTAT.SSI`.
  SCRIPTS execution can now be started through `DCNTL.STD` as well as by
  writing `DSP`. Low-level `SCNTL0.START` manual selection and `SCNTL1.RST`
  SCSI bus reset side effects are modeled for drivers that use programmed I/O
  control paths.
  CPU writes no longer overwrite read-only NCR status registers, and completed
  MOVE phases are reflected in `SOCL`, `SBCL`, and `SSTAT1`. The high-level
  NCR path also exposes connected state through `SCNTL1.ISCON` and `ISTAT.CON`
  from successful select through status/message completion, and clears it on
  timeout, reset, and abort. The low-level `SBCL` bus lines now assert `BSY`
  while connected and clear bus-control lines when the bus becomes free.
  Pending status/message completion is retained in an explicit NCR transaction
  state with target, `DSP`, `DSA`, data phase, and status byte. When a command
  has a pending DATA phase but the target moves directly to STATUS,
  `SIST0.MIA` is latched with the expected and sampled phases visible through
  the SCSI phase registers. The next script restart now runs the firmware's
  own STATUS/MESSAGE control script with STATUS as the current phase, then
  transitions to MESSAGE IN after the status byte and lets the script reach
  its own completion `INT`.
  The local SCSI disk path also handles extended probe/read commands such as
  `READ(12)`, `WRITE(12)`, `REPORT LUNS`, `READ CAPACITY(16)`, `READ(16)`,
  `WRITE(16)`, `WRITE AND VERIFY(16)`, `VERIFY(16)`, and basic INQUIRY EVPD
  pages 0x00/0x80/0x83. It reports formatted 512-byte media for `READ FORMAT
  CAPACITIES`, empty defect lists for `READ DEFECT DATA(10/12)`, zeroed
  diagnostic/read-buffer style replies, and harmless `FORMAT UNIT` and cache
  sync completions.
  CDBs now drive explicit DATA IN, DATA OUT, or no-data phase selection, and
  harmless DATA OUT parameter lists are consumed instead of leaving stale DMA
  progress. MODE SENSE replies include a direct-access block descriptor unless
  the CDB sets DBD, and include common disconnect/reconnect, format-device, and
  control pages. Changeable-page MODE SENSE probes (`PC=1`) keep the page
  layouts but return zeroed value fields.
  The DKA targets are now also registered as SIMH `sim_scsi` disk devices and
  attach through the common `sim_disk` backend. The NCR frontend routes only
  conservative no-data status commands through a Mikasa `sim_scsi` bus while
  keeping SRM/VMS-sensitive INQUIRY, READ CAPACITY, READ/WRITE, MODE SENSE,
  VPD, and REQUEST SENSE behavior in the local shim until the common backend
  can match it.
- Full SIA/media behavior, additional VGA modes, full NVRAM, and multiprocessor
  support remain under development. The DECchip 21040 supports descriptor DMA,
  filtering, and frame exchange via the SIMH Ethernet backend. Run
  `python3 alpha/tests/mikasa_tulip.py` to test it with two local UDP endpoints.
  Verification with the OpenVMS network driver and DECnet on the LAN is pending.
- A complete SRM-compatible firmware execution environment. The real SRM image
  now reaches the SRM `>>>` prompt and accepts serial input. Further firmware
  commands and OS boot still need validation.

So this is not yet a complete OpenVMS boot. It is a controlled first point:
SIMH can identify the machine profile, attach all four recovered disks, enter
the real Mikasa SRM console, and start issuing firmware commands against the
emulated hardware.

Current verified SRM progress:

```text
Loaded Mikasa SRM ROM payload from ../firmware/as1000/mksrmrom.payload.bin: 475648 bytes at 00900000, PC=00900000 PALBASE=00900000
ff.fe.fd.fc.fb.fa.f9.f8.f7.f6.f5.f3.f2.f1.f0.ef.df.ee.f4.
probing hose 0, PCI
bus 0, slot  2 -- vga -- Cirrus CL-GD5434
bus 0, slot  6 -- pka -- NCR 53C810
bus 0, slot 11 -- ewa -- DECchip 21040-AA
probing hose 1, EISA
ed.ec.eb.....ea.e9.e8.e7.e6.e5.e4.e3.e2.e1.e0.
V5.4-101, built on Mar 24 1999 at 13:58:27
>>>
```

Earlier SRM stops fixed during bring-up:

- HALT at `0x900304`, caused by preserving `PCALG` in branch link registers.
  The CPU core now stores aligned return addresses for `BSR`/`BR`/`JMP` links.
- FPDIS while executing ROM PALmode code. Mikasa now decodes the EV4/21064
  IPR layout for `HW_MFPR`/`HW_MTPR`, including ICCSR/HWE.
- `*** Error, incorrect console for AlphaServer 1000A`. The firmware checks
  the AlphaServer 1000 ICU at ISA port `0x536` and expects bit `0x8000` to be
  visible in the 16-bit readback.
- Infinite `LDQ_L`/`STQ_C` retry loop. The common Alpha CPU core now writes
  success value `1` back to the source register on successful `STL_C`/`STQ_C`.

Earlier direct-APB diagnostic stop:

```text
Loaded OpenVMS Alpha APB from DKA0: LBN 4455271, 1049 blocks, 537088 bytes at 00200000
%APB-I-FILENOTLOC, Unable to locate SYSBOOT.EXE
%APB-I-LOADFAIL, Failed to load secondary bootstrap, status = 0910
HALT instruction, PC: 200039E0
```

That stop was self-inflicted: `mikasa_apb_patch_sysroot()` rewrote APB's
`SYS%%%%%%%%%%%%%%%%%%%%%%%%%%%%` template to `SYS0` padded with spaces. APB
uses that template as part of its own boot/system-root resolution, so the
rewrite corrupted the directory traversal. With the rewrite removed, APB reads
past `SYS0.DIR`, fetches `SYSEXE.DIR`, then reads blocks belonging to
`VMS$LPBEGIN-050_STARTUP.COM` instead of halting with `%APB-I-FILENOTLOC`.

Earlier stops were `R0=0x124` (`SS$_INSFMEM`) while mapping bootstrap memory
around the `0x40000000` boot page-table window, unsupported PAL calls such as
`PROBER` and `INSQUEQ`, `%APB-F-MOUNT`, `%APB-F-BADSYSROOT`, and the forced
`SYSBOOT.EXE` lookup failure above. The active blocker now needs a fresh trace
from the post-`SYS0.DIR` path; do not reintroduce sysroot string patching to
force a specific root.

## Fisica dump quick start

From the repository root:

```text
make alpha
BIN/alpha alpha/mikasa-fermi.ini
```

The main config loads the real AlphaServer 1000 SRM firmware and starts it with
`BOOT CPU`. Once the SRM prompt is reached, the expected firmware command is:

```text
BOOT DKA0
```

The real SRM contains long delay loops. For debug runs where wall-clock speed
matters more than cycle precision, add this before `BOOT CPU`:

```text
DEP MIKASA SCCSCALE 65536
```

Do not use that setting when checking timing-sensitive behavior; it exists to
make firmware bring-up interactive.

The config also attaches the four extracted dump images read-only:

```text
DKA0    AXPVMSSYS   system disk
DKA100  FERMI_USR
DKA200  FERMI_USR1
DKA300  SPOOL
```

The installed operating system appears to be OpenVMS Alpha V6.2. Evidence in
`disco1.img` includes a DECshare startup/configuration record for
`AlphaServer 1000 4/266` with `OpenVMS Version: V6.2`, installation text for
`OpenVMS Operating System, Version V6.2`, and SDA text for `OpenVMS (TM) Alpha
Operating System, Version V6.2` dated 2-DEC-1996.

For the old direct APB bypass, use:

```text
BIN/alpha alpha/mikasa-fermi-apb.ini
```

For conversational OpenVMS boot, set APB bit 0 before booting:

```text
SET DKA0 OSFLAGS=1
BOOT DKA0
```

Useful status counters after a boot attempt:

```text
EX MIKASA CALLBACKS
EX MIKASA GETENVS
EX MIKASA IOREADS
EX MIKASA IOWRITES
```

## Persistent Debug Console

The debug config puts the SIMH remote console on a telnet socket. A small proxy
keeps that telnet connection open, so local clients can connect, disconnect,
inject commands, and reconnect without ending the SIMH-side session.

SIMH remote master mode also requires the simulator console to be telnet or
serial. `mikasa-fermi-debug.ini` therefore opens a buffered simulator console
on `23232`; normal debugging uses the remote console on `23230` through the
proxy on `23231`.

Start the proxy first:

```text
python3 alpha/tools/simh-console-proxy.py --simh-port 23230 --listen-port 23231
```

Start SIMH with the debug config:

```text
BIN/alpha alpha/mikasa-fermi-debug.ini
```

Then connect to the stable raw proxy port:

```text
nc 127.0.0.1 23231
```

The remote console accepts single commands directly. For one-shot command
injection:

```text
printf 'show cpu history\n' | nc 127.0.0.1 23231
```

Send Ctrl-E through the proxy to enter multi-command mode on the persistent
remote connection.

When disassembling the APB, remember that SIMH `EX -M` takes physical
addresses. APB virtual `0x200030A0` is physical `0x002030A0`, not
`0x200030A0`.

For real SRM firmware disassembly, use the decompressed AXPbox-format memory
image and SIMH's firmware PC values:

```text
alpha/tools/disassemble-srm-rom.py ../firmware/as1000/mksrmrom.decompressed.rom --pc 0x5A030 --bytes 0x80
```

The tool strips the 16-byte AXPbox `decompressed.rom` header before invoking
`alpha-linux-gnu-objdump`, so branch targets line up with SIMH PC values.
During the post-banner investigation, PCs around `0x5A030`, `0x585xx`, and
`0x120578` looked like timer/OCP polling and initially suggested a SCSI or OCP
blocker. The actual prompt blocker was COM1 transmit-empty interrupt delivery:
SRM had entered its console driver, enabled `IER=0x0B`, and waited for normal
16550 THRE/IIR behavior before flushing the visible `>>>` prompt. The current
PTY smoke test reaches `>>>`, injects `show dev`, and receives DKA output.

The OCP-focused trace is still useful background. The firmware polls OCP
status from the sparse-I/O wrapper returning at `0x9777C`; the model keeps the
LCD address counter internal and returns only busy/Halt status bits from port
`0x531`. A test-only front-panel Halt mapping to OCP status bit `0x40` was
visible to SRM but did not by itself force console entry. AXPbox does not
settle this for Mikasa: its telnet BREAK path opens the emulator menu, and its
`HaltA`/`HaltB` state belongs to ES40 TIG registers rather than this OCP/DPR
interface.

The FreeBSD Alpha hardware notes also call out the AlphaServer 1000/800
console selection as firmware-sensitive: those systems require SRM
`SET CONSOLE SERIAL` for serial operation. That makes the real SRM
environment/NVRAM store, not a patched APB path, the next high-value target
for the post-banner prompt blocker.

Use a PTY or the remote-console proxy for this class of debug. Injecting WRU
through a plain stdin pipe is not reliable enough to recover `sim>` state after
`BOOT CPU`.

Do not use SRM `ls` or `cat` with OpenVMS filespecs as an ODS-2 filesystem
test. On the Mikasa V5.4-101 firmware, commands such as
`ls -l dka0:[SYS0.SYSCOMMON.SYSEXE]` resolve only to the raw device object
`dka0.0.0.6.0`. A traced `cat dka0:[000000]SYS0.DIR;1` issued READ(10) CDBs
for sequential raw LBNs `0, 4, 8, ...`, and the output matched the disk boot
block, not `SYS0.DIR`. The OpenVMS FAQ documents SRM `ls` for FAT floppy
access (`fat:.../dva0`), so this behavior is not evidence that 53C810 DMA
rewrites file reads to LBN 0. It only proves raw disk reads through SRM.

APB console output is not yet routed through the SIMH console callback path.
For the current stop, the useful history extraction is:

```text
timeout 120 bash -lc "printf 'set cpu history=20000\ndo alpha/mikasa-fermi.ini\nshow cpu history\nexit\n' | BIN/alpha > /tmp/mikasa_boot_history.txt"
python3 alpha/tools/extract-apb-console.py /tmp/mikasa_boot_history.txt
```

The old de-duplicated failure message was:

```text
%APB-I-FILENOTLOC, Unable to locate SYSBOOT.EXE
%APB-I-LOADFAIL, Failed to load secondary bootstrap, status = 0910
```

After removing the APB sysroot rewrite, this message should no longer appear in
the direct-APB smoke test. A timeout is expected until the next blocker is
identified, but the trace should show reads beyond `SYS0.DIR`, including
`SYSEXE.DIR` and blocks from `VMS$LPBEGIN-050_STARTUP.COM`.

## SRM Firmware Images

The downloaded AlphaServer 1000 firmware set is outside this repository:

```text
../firmware/as1000/
```

For the recovered AlphaServer 1000 4/266, the SRM candidate is:

```text
../firmware/as1000/mksrmrom.exe  DEC/MIKASA/SRM v5.4-101
```

Extract the LFU wrapper once:

```text
alpha/tools/extract-lfu-rom.py ../firmware/as1000/mksrmrom.exe ../firmware/as1000/mksrmrom.payload.bin
```

The current extracted payload is:

```text
../firmware/as1000/mksrmrom.payload.bin
size:   0x74200
sha256: b4c3b18a0417a4d5714358cb85462747e1ac195d6ee421b6da07b6787cad9eb3
```

SIMH then loads the extracted payload:

```text
SET MIKASA ROMPAYLOAD=../firmware/as1000/mksrmrom.payload.bin
BOOT CPU
```

For quick experiments, `SET MIKASA ROM=../firmware/as1000/mksrmrom.exe` still
performs the same LFU stripping in memory, but the payload file is clearer for
the main config.

`alpha/tools/extract-axpbox-srm-rom.py` can parse DEC LFU ROM headers and can
drive AXPbox's ES40 self-decompression path. This is useful for the known ES40
ROM format:

```text
alpha/tools/extract-axpbox-srm-rom.py ../axpbox/cl67srmrom.exe /tmp/cl67.decompressed.rom
```

The same AXPbox EV68 path does not currently complete for `mksrmrom.exe`; with
debug tracing, the PC cycles inside the ROM decompressor around `0x900301` and
`0x902009`. The tool intentionally rejects chunk-limited output so partial
`decompressed.rom` files are not mistaken for usable SRM images.

`SET MIKASA DEBUG=PCI` now includes firmware `PC`, return-address `RA`,
wrapper-frame return-address `FRA`, and parent-frame return-address `PRA`
values on NCR register reads/writes and prints full controller snapshots around
SCSI CDB dispatch, completion, SIP/DIP signalling, phase mismatches, and select
timeouts. `PC` often lands in the SRM MMIO wrapper, `RA` in the sparse-access
wrapper, and `FRA` in a byte/long helper; use `PRA` to find the firmware caller
to disassemble.

## Next implementation steps

1. Validate firmware commands from the real SRM `>>>` prompt and attempt
   `BOOT DKA0 -FL 0,10000`.
   The real `mksrmrom.exe` now prints the DEC/MIKASA SRM V5.4-101 banner,
   reaches `>>>`, and accepts serial input. The 53C810 path decodes absolute
   and table-indirect selectors, follows simple unconditional script control
   flow, handles table-indirect command/data/status moves, and returns SCSI-2
   sense data for common disk commands. Continue replacing the scanner with a
   real SCRIPTS executor as firmware or OS boot exposes missing behavior.

2. Continue direct-APB boot tracing after the fixed `SYSBOOT.EXE` lookup
   regression. The APB now resolves past the system-root directory search and
   reads later `SYSCOMMON/SYSEXE` metadata. Capture the next stop without
   relying on the old `%APB-I-FILENOTLOC` failure.

3. Keep tightening the remaining SRM boot memory/page-table context.
   HWRPB VPTB/processor-slot `PTBR`/`PT_VA`, the MDDT cluster layout, and APB
   page-table behavior around `EXE$K_BOOTPT` remain useful checks. Dynamic TLB
   misses are handled for bring-up, but this is not complete SRM PALcode.

4. Tighten the remaining HWRPB/SRM fields.
   CTB/CRB and callback descriptors exist, but PAL revision fields, DSR data,
   and SWRPB/boot context are still minimal.

5. Add more Mikasa platform I/O.
   The current model implements APECS sparse ISA I/O, Comanche/EPIC register
   storage, HAXR1 sparse-memory addressing, EPIC HAXR0/HAXR2/PMLT/TLB/TBIA,
   direct and SGMAP PCI DMA window translation, PCI configuration cycles, the
   raw-IDSEL `7` Intel 82375EB PCI/EISA bridge, the raw-IDSEL `6` NCR 53C810
   PCI configuration/register window, ISA DMA/page-register storage, an FDC
   shell, a raw-IDSEL `11` DECchip 21040 PCI/CSR shell with basic
   reset/status/run-state handling, legacy Address ROM reads, CSR9
   EEPROM/SROM reads, and setup-frame transmit-descriptor completion,
   ELCR/PIC initialization and auto-EOI handling, and a minimal 8259 PIC/COM1
   receive interrupt path.

6. Continue the NCR/Symbios 53C810 frontend.
   SIMH has a common SCSI backend, but no complete 53C810 PCI DMA frontend in
   this tree. The implementation must be written cleanly for SIMH licensing; do
   not copy GPL code from AXPbox. The immediate missing pieces are completing
   instruction-by-instruction SCRIPTS execution, resolving the repeated SRM
   INQUIRY discovery loop, and wiring more of the transfer layer to SIMH
   `sim_scsi` where practical.

7. Wire the 53C810 frontend to the four DKA images.
   Once APB switches from firmware disk reads to OS disk I/O, the current raw
   loader path is not enough. OpenVMS will need the real SCSI controller model.

8. Add regression tests that do not require redistributing the disk dump.
   A small synthetic OpenVMS-style boot block can verify LBN/count parsing and
   APB placement.
