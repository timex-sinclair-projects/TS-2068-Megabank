# Megabank controller firmware

The board's real firmware (docs/spec.md, "The board", "Registers", "The
controller"), first version. It answers ports FCh/FDh, keeps the registers,
and maps the board's 4 MB into the 2068's memory 8K at a time.

## How it works

The bytes never go through the RP2350B: on a memory cycle the SRAM and the
Z80 talk through U3, whose direction follows /RD. The controller decides,
per cycle, whether to answer and which page the SRAM sees.

| Program | Where | Does |
|---|---|---|
| `be` | PIO0, offset 0 | On each memory cycle that isn't a refresh, jumps through an 8-entry chunk table on A15-A13. For a chunk the board owns: /BE and U3 on until /MREQ rises. |
| `page` | PIO1 (GPIO base 16) | On the same cycles, pushes the address of the chunk's page-table entry; a DMA chain reads it back and it goes out on GP28-GP38 (both /CE1s, PA13-PA20, WINH). Idle: all high. |
| `io` | PIO0, offset 16 | Hands every I/O cycle to core 1, which answers with a handler: drive a reply byte (IN FCh/FDh), capture the data (OUT FCh/FDh), or nothing. |
| core 1 | RAM | The registers; rewrites the `be` table and the page table on each register write, and on /RESET; follows the write-protect switch. |
| core 0 | | A USB console. |

`be` and `io` fill PIO0's 32 instructions. If core 1 finds `io` waiting at
its `pull` with nothing in either FIFO, it lost that request (with the 2068
off, the dead bus looks like an I/O cycle whose /MREQ is low) and answers
`done`. Clock: 250 MHz, as the v3 card
runs; the flash divider goes from 2 to 3 first (83 MHz), from RAM, since the
boot divider would run the GD25Q128E at 125 MHz. The core runs from the
board's 1.2 V LDO, so there's no regulator to raise.

PIO2 holds a logic analyser for the board's own timing (console `c`): `la`
samples GP16-GP47 into a 16 KB DMA ring every 8 ns, `trig` flags a write to
an owned chunk, and core 0 stops the ring 8 us later and prints that cycle
(and the last mapped read in the ring) as a waveform and a list of edges.
`C` triggers on a mapped read instead and moves the window to GP0-GP31, so
it shows the data lines on the SRAM's side of U3 (SD0-SD7) and A7-A0, but
not WINH or the bus's /BE.

**Chunks 0 and 1 are unlocked** at start-up (`VERSION` 4 on; before, they
were locked until `k`). The TS-Pico serves HOME and EXROM there with its own
/BE; its firmware has to yield chunks the board owns (TS-Pico main
`d5be583`), and then they map cleanly (Results). The TS-Pico's Megabank ROM
does its board I/O through chunk 0 (`OWN0`/`SUB0`), so with the lock on every
read-back from the RAM disk's channels fails (`hwcheck.py
--megabank-channels`: 14 passed, 20 failed; 40 and 0 with it off). `k` turns
the lock on, until the next restart, for a card on older firmware: OWN0/OWN1
then read back what was written and the board never answers there.

**Settings.** `BASE` and `SIZE` (spec, "Bank numbers"; open question 11)
live in the last 4K sector of the controller's flash (offset `0xFFF000`),
set over USB with `S`: BASE 1, 65, 129 or 193, SIZE 8, 16, 32 or 64. With
nothing valid there they are 1 and 64; `r` says which. Core 1 stops while
the sector is written (tens of ms), so an I/O cycle then goes unanswered:
change them with the 2068 off or idle. The SDK's flash write ends by
re-running the boot XIP setup, which puts the flash back on the boot
divider (125 MHz at 250 MHz), so the write runs `flash_slow()` again, from
RAM, before anything runs from flash.

**Board revisions.** At start the firmware reads GPIO41 before driving it:
pulled down, it is revision 1's BAT_EN (two SRAMs, a battery); pulled up (R55),
it is revision 2 (one PSRAM, no battery). On revision 2, GP28 is the PSRAM's
CE# and GP29 is page bit 8 (A21) instead of two /CE1s, the battery monitor is
skipped, and `STATUS` bit 2 is set. The help text names the revision (spec,
"Revision 2: one PSRAM, no battery").

**Battery (revision 1).** Measured at boot, every hour after, and on `v`;
`STATUS` bit 1 is set below 2.5 V (spec, "Battery monitor").

`VERSION` (register 16h) is 5: 3 added the settings in flash, the hourly
battery check and the memory test; 4 starts with chunks 0-1 unlocked; 5 runs
on revision 2 as well and adds `STATUS` bit 2.

## Build and flash

**From a browser:** the [web installer](../../installer/README.md)
(<https://timex-sinclair-projects.github.io/TS-2068-Megabank/>) installs the
latest release over USB from Chrome or Edge. **By hand:** each
[release](https://github.com/timex-sinclair-projects/TS-2068-Megabank/releases)
(tag `controller-vN`, N = `VERSION`) has `megabank.uf2`: hold BOOTSEL, press
RUN, drag it onto the RP2350 drive (or `u` on the console instead of the
buttons). Pushing a `controller-vN` tag builds and publishes the release
(`.github/workflows/firmware.yml`).

To build it yourself:

```bash
export PICO_SDK_PATH=~/pico/pico-sdk
export PICO_TOOLCHAIN_PATH=~/pico/arm-gnu-toolchain-13.3.rel1-darwin-arm64-arm-none-eabi
cmake -S . -B build -Dpicotool_DIR=/opt/homebrew/lib/cmake/picotool
make -C build -j8
picotool load -f -x build/megabank.uf2
```

## Console

`screen /dev/cu.usbmodem101`, then a key: `r` registers and counters, `l`
the last 64 register writes, `d` diagnostics (the state machines, the DMA
chain, the page table, which page pins moved in 50 ms), `v` battery, `k` the
chunk 0-1 lock, `c` capture a mapped write, `C` a mapped read with the data lines, `B` an
opcode fetch from a mapped chunk and the 2 us after it, `A` the same for any
fetch, `a` which cycles find /BE low (by type and chunk), `b` /BE's release
after owned cycles, `p` and `P` (with the 2068 held in reset) /BE by hand,
read directly and through the capture, `mCB` OWN of chunk C = bank B, `S`
the settings (`BASE`, `SIZE`), `u` reboot to BOOTSEL.

## From BASIC

Detection: `OUT 253,18: PRINT IN 252: OUT 253,19: PRINT IN 252` prints 165
and 90.

Two banks in chunk 5 (A000h), with RAMTOP below it:

```
10 CLEAR 40959
20 OUT 253,5: OUT 252,1: POKE 40960,111
30 OUT 253,5: OUT 252,2: POKE 40960,222
40 OUT 253,5: OUT 252,1: PRINT PEEK 40960
50 OUT 253,5: OUT 252,2: PRINT PEEK 40960
60 OUT 253,5: OUT 252,0: PRINT PEEK 40960
```

That prints 111, 222, 222: the last is the leak. With the chunk in DOCK
(the v3 card's DOCK serving off, or its firmware yielding owned chunks):

```
10 CLEAR 40959
20 POKE 40960,77
30 OUT 244,32
40 OUT 253,5: OUT 252,1: POKE 40960,111
50 OUT 253,5: OUT 252,2: POKE 40960,222
60 OUT 253,5: OUT 252,1: PRINT PEEK 40960
70 OUT 253,5: OUT 252,2: PRINT PEEK 40960
80 OUT 253,5: OUT 252,0: OUT 244,0
90 PRINT PEEK 40960
```

prints 111, 222, 77. It is `basic/mbdock.bas`; `zmakebas -a 10 -n MBDOCK -o
build/MBDOCK.TAP basic/mbdock.bas` makes a TAP for the v3 card's SD card.

## The ROM's mover (phase 4)

`basic/mbph4.bas` checks ROM 2.5's side of the board on hardware: detection,
the state after boot, and that a `SAVE`, `LOAD` or `VERIFY` to `r:` never
writes the 2068's own RAM under the mover's window and puts back a program's
page mapped there. Each SAVE asks to start the tape: press a key. Its last
line counts the failures; all 11 checks pass on the board (2026-11-20).

```bash
zmakebas -a 10 -n MBPH4 -o build/MBPH4.TAP basic/mbph4.bas
```

## The Timex bank API (phase 8)

`banktest/` checks ROM 2.5's bank API with the board on hardware:
`BANK_ENABLE` without writes reaching the 2068's own RAM, a mapped page kept
through interrupts and a `tpi:` command, `GET_STATUS`, `GET_NUMBER`,
`PUT_WORD`/`GET_WORD`, `XFER_BYTES` (direct and buffered) and
`SAVE_STATUS`/`RESTORE_STATUS`. `python3 firmware/controller/banktest/build.py`
makes `mbbank.tap` (sjasmplus and zmakebas); `LOAD "tpi:mbbank.tap"`, then
`LOAD ""`. All 18 checks pass on the board (2026-11-20) and in ZEsarUX.

## Memory test

`memtest/` is the spec's hardware test 2, run from the 2068: every page of
every bank, written through one chunk (4-7) and read back through another
(2, 4-7), with a pattern and then its complement. The first bytes of each
256-byte block hold its own bank, 8K and block number, so aliasing shows as
a wrong address. About 3 minutes for 64 banks, interrupts off, the border
showing progress. It erases the board (the RAM disk too) and the 2068's RAM
from 32768 up, and asks first. Chunks 0-1 (`basic/mbrom.bas`) and 3 (where
it runs) aren't tested; chunk 2 is only read.

```bash
python3 firmware/controller/memtest/build.py
```

makes `memtest/mbmem.tap` (sjasmplus and zmakebas). From the v3 card's
SD card: `LOAD "tpi:mbmem.tap"`, then `LOAD ""`. It prints
PASS, or the number of bad pages and the first one's details, and saves the
13 result bytes as `mbmemres` for tspico-firmware-build's
`tools/hwcheck.py --megabank`, which carries a copy of the TAP. In ZEsarUX's
Megabank model it passes, and a planted fault (the bank written where the
8K number belongs) gives the 1010 bad pages it should.

## Results

**Board 1, 2026-11-18** (TS2068_Extender: v3 card in slot 1, this board in
slot 2, SW2 closed):

- Detection: 165, 90. Every I/O cycle answered in time (about 250,000 over
  the session, none dropped).
- Register writes arrive as written (the console's log).
- Two banks: 111, 222, 222. Reads come from the board's SRAM, the banks are
  separate, and **writes also land in the 2068's own RAM** under the
  mapped chunk (the last line: the 2068's RAM holds 222). Spec, open
  question 2.
- At 250 MHz (v2): still 111, 222, 222. The capture (`c`, with
  `80 POKE 40960,PEEK 40960: GO TO 80` running), in ns from /MREQ falling:
  BE_REQ on at +40, /CE1_0 at +80, /WR low at +280, /MREQ and /WR high at
  +560 (that capture's /BE and WINH rows weren't real: see below; /BE is
  in fact low at +32 to +40). /BE is down well before /WR, so the
  write leak is the 2068's: its HOME RAM takes a write even with /BE low.
- With the chunk in DOCK as well (`OUT 244,32`), writes reach the SRAM and
  the 2068's RAM keeps its byte, but reads came back wrong: the v3 card
  serves DOCK, and the firmware it ran then (2026-11-09) didn't yield owned chunks.
  With the v3 card's DOCK serving off (`tsbus.dock(False)` at its REPL),
  everything passes: 111, 222, 77 (the 2068's RAM untouched), 33. So a
  mapped chunk needs its HSR bit set (spec, "Sharing the bus").
- With the v3 card on TS-Pico main `d5be583`, which yields chunks the
  board owns, and its DOCK serving on: 111, 222, 77 (`mbdock.tap`, loaded
  from its SD card). Its `tsbus.stats()` showed `mb_owned` 32 with chunk 5
  mapped.
- Chunk 5 in EXROM (`basic/mbexrom.bas`: FFh bit 7 as well as F4h bit 5):
  111, 222, 77. /BE keeps the 2068's EXROM off the reads.
- Chunks 0 and 1, over the ROM (`basic/mbrom.bas`, `k` to unlock; machine
  code at 50000 with interrupts off): in each, bank 1 and bank 2 kept 111
  and 222, a CALL to a RET in the bank returned (an opcode fetch from the
  board), and after unmapping the address read the ROM's byte again,
  matching PEEK. The v3 card yielded its HOME ROM chunks as well as DOCK.
- A first try of that gave 14 or 78 for both reads: the board had stopped
  answering anything. With the 2068 off and the board on USB, every bus
  line reads low; `io` pushed that as an I/O cycle, core 1 took the word for
  stray capture data (/MREQ low) and never answered, and `io` waited at its
  `pull` from then on. Nothing drove the chunk's reads. Core 1 now sends
  `done` when it finds `io` waiting there with both FIFOs empty (`r`:
  "unstuck"); after that, power cycles of the 2068 leave the board working.
- **/BE timing, board 2 (2026-11-19, slot 1, the v3 card in slot 2):** the
  capture had never sampled GP32-GP47 (the SDK moves a PIO's GPIO window
  only with no programs loaded; `la_setup` now unloads them first), so the
  /BE and WINH rows of every earlier capture were GP0-GP15, the "slow
  rise" included. Measured properly (`b`, `mbloop.tap` running): /BE low
  32-40 ns after /MREQ falls, BE_REQ off 16-24 ns after it rises, /BE high
  64-96 ns after it rises; at least 56 ns before the next cycle (a refresh)
  and 192 ns before the next owned one. With nothing mapped (`a`), /BE is
  low only on chunk 0-1 reads (the v3 card's ROM). `p` and `P`, with the
  2068 held in reset, check the readback and the capture.
- **Boards swapped** (board 1, then board 2, in slot 1; the v3 card in slot
  2, SW2 closed): DOCK, EXROM and chunks 0-1 all pass on both.
- First run, before a fix: the DMA chain never ran (an endless transfer
  count of 0; the RP2350 needs a non-zero count with the endless mode), so
  the SRAM was never selected and mapped reads returned whatever the data
  lines last carried.
