#!/usr/bin/env python3
"""Generate memory.kicad_sch: the 4 MB of PSRAM (revision 2).

  U10       IS66WVE4M16EBLL-70BLI (64 Mbit asynchronous PSRAM, 4M x 16, 48-ball TFBGA 6x8 mm),
            used as 4M x 8: LB# to ground and UB# to +3V3, so only DQ0-DQ7 are ever driven or
            stored; DQ8-DQ15 are left open. That is 4 MB of the chip's 8 MB: the upper byte of
            every word is unused, which keeps the board at 512 pages (docs/spec.md, Revision 2). It has an SRAM's interface and refreshes itself.
            A0-A12   <- BA0-BA12, the buffered Z80 address
            A13-A20  <- PA13-PA20, the page bits from the controller
            A21      <- PA21, the page's 9th bit (on revision 1 it picked one of two chips)
            DQ0-7   <-> SD0-SD7, the data buffer's memory side (and the controller's GPIO0-7)
            CE#      <- nCE from the controller, qualified by /MREQ
            OE#      <- nRD_L;  WE# <- nSWE from U12
            ZZ#      <- +3V3: sleep modes unused, so the configuration register keeps its
                        power-up default 0070h (full-array refresh, page mode off)
            VDD, VDDQ <- +3V3. No battery: the contents last while the board has power.
  U12       SN74LVC1G32: nSWE = nWR_L OR WINH (the controller's per-chunk write inhibit)
  R10       nCE pull-up: the PSRAM must see CE# high for 150 us after power-up
            (datasheet tPU), and stays deselected until the controller's firmware runs
  R12       WINH pull-up: Z80 writes cannot reach the PSRAM until the firmware runs
PSRAM address and data lines may be permuted at layout (the Z80 and the page bits always see
the same permutation; page mode is off, and the configuration register's software access
uses the all-ones address), except that SDn must stay the controller's GPIOn: the
controller answers IN FCh/FDh on the same bus.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from schlib import Sheet  # noqa: E402
from gen_symbols import PSRAM_BALLS  # noqa: E402

# pin by name -> ball number: names such as "A3" are also ball numbers, so never pass a name
BALL = {name: ball for ball, name in PSRAM_BALLS.items()}

BGA48 = "megabank:TFBGA-48_6x8mm_Layout6x8_P0.75mm"
SOT23_5 = "Package_TO_SOT_SMD:SOT-23-5"
R0603 = "Resistor_SMD:R_0603_1608Metric"
C0603 = "Capacitor_SMD:C_0603_1608Metric"

OUT, IN, BI = "output", "input", "bidirectional"


def main():
    s = Sheet("megabank.kicad_sch", "memory.kicad_sch", "Megabank: PSRAM")
    s.text("4 MB: one IS66WVE4M16EBLL PSRAM as 4M x 8. Address = page x 8K + A12..A0; the page's 9th bit is A21.", 20, 285, 2.5)
    s.text("Not battery-backed: contents are lost at power-off. Keep the RAM disk with tpi:ram backup / restore.", 20, 290, 2.0)

    s.power("+3V3", 330, 30, "#PWR03", flag=False)
    s.power("GND", 360, 40, "#PWR04", flag=False)

    U = s.place("megabank:IS66WVE4M16EBLL", "U10", "IS66WVE4M16EBLL-70BLI", BGA48, 110, 130)
    for i in range(13):
        s.glabel(f"BA{i}", U.pin(BALL[f"A{i}"]), IN)
    for i in range(13, 22):
        s.glabel(f"PA{i}", U.pin(BALL[f"A{i}"]), IN)
    for i in range(8):
        s.glabel(f"SD{i}", U.pin(BALL[f"DQ{i}"]), BI)
    for i in range(8, 16):
        s.nc(U.pin(BALL[f"DQ{i}"]))
    s.glabel("nCE", U.pin(BALL["~{CE}"]), IN)
    s.glabel("nRD_L", U.pin(BALL["~{OE}"]), IN)
    s.label("nSWE", U.pin(BALL["~{WE}"]))
    s.label("GND", U.pin(BALL["~{LB}"]))
    s.label("+3V3", U.pin(BALL["~{UB}"]))
    s.label("+3V3", U.pin(BALL["~{ZZ}"]))
    s.label("+3V3", U.pin(BALL["VDD"])); s.label("+3V3", U.pin(BALL["VDDQ"]))
    s.label("GND", U.pin(BALL["VSS"])); s.label("GND", U.pin(BALL["VSSQ"]))
    s.text("U10: LB# low and UB# high make it 4M x 8 on DQ0-DQ7 (4 MB of its 8 MB). ZZ# high: no sleep modes, CR stays at its default.", 60, 215, 1.5)

    # ---- /WE gate ---------------------------------------------------------------
    U12 = s.place("74xGxx:74LVC1G32", "U12", "SN74LVC1G32DBVR", SOT23_5, 320, 120)
    s.glabel("nWR_L", U12.pin("1"), IN); s.glabel("WINH", U12.pin("2"), IN); s.label("nSWE", U12.pin("4"))
    s.label("+3V3", U12.pin("5")); s.label("GND", U12.pin("3"))
    s.text("U12: ~WE = nWR_L OR WINH. WINH is set per chunk from WPROT and the switch, and pulled up (R12).", 290, 135, 1.5)

    # ---- pulls ----------------------------------------------------------------------
    for k, (ref, net) in enumerate((("R10", "nCE"), ("R12", "WINH"))):
        R = s.place("Device:R", ref, "10k", R0603, 300 + 15 * k, 170)
        s.glabel(net, R.pin("1"), IN)
        s.label("+3V3", R.pin("2"))
    s.text("R10: CE# held high through the PSRAM's 150 us power-up and until the firmware runs. R12: writes blocked until then.", 290, 185, 1.5)

    # ---- decoupling: 100 nF at VDD and at VDDQ, 1 uF bulk, 100 nF at U12 ------------
    for k, (ref, val) in enumerate((("C10", "100n"), ("C11", "100n"), ("C13", "1u"), ("C12", "100n"))):
        C = s.place("Device:C", ref, val, C0603, 40 + 9 * k, 255)
        s.label("+3V3", C.pin("1"))
        s.label("GND", C.pin("2"))

    s.write()
    print("wrote memory.kicad_sch")


if __name__ == "__main__":
    main()
