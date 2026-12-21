#!/usr/bin/env python3
"""Generate power.kicad_sch: the supplies (revision 2: no battery).

  D1, D2   SS34: +5V_EDGE (edge pin B4) and USB VBUS diode-ORed into +5V, as on v3, so
           the board can be flashed and set up from USB alone on the bench
  U30      TLV1117LV33: +3V3 for the controller, buffers and gates
Revision 1's battery backup is gone with its SRAM: the CR2032 (BT1), the LM66200 rail
switch (U32), the TPS3839 supervisor that drove CE2 (U31, R50, C52) and the battery
monitor (Q1, Q2, R51-R54, C55). The PSRAM runs from +3V3.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from schlib import Sheet  # noqa: E402

C0603 = "Capacitor_SMD:C_0603_1608Metric"
R0603 = "Resistor_SMD:R_0603_1608Metric"
D_SMA = "Diode_SMD:D_SMA"
SOT223 = "Package_TO_SOT_SMD:SOT-223-3_TabPin2"

OUT, IN, BI = "output", "input", "bidirectional"


def main():
    s = Sheet("megabank.kicad_sch", "power.kicad_sch", "Megabank: Power")
    s.text("+5V = diode-OR of the edge +5V (B4) and USB VBUS. +3V3 from U30 feeds everything, the PSRAM included.", 20, 285, 2.5)
    s.text("No battery (revision 2): the PSRAM loses its contents at power-off.", 20, 290, 2.0)

    s.power("+5V", 60, 40, "#PWR10")
    s.power("+3V3", 120, 40, "#PWR11", flag=False)   # driven by U30
    s.power("GND", 180, 50, "#PWR12")

    # ---- inputs -----------------------------------------------------------------
    D1 = s.place("Device:D_Schottky", "D1", "SS34", D_SMA, 80, 90)
    s.glabel("+5V_EDGE", D1.pin("A"), IN); s.label("+5V", D1.pin("K"))
    D2 = s.place("Device:D_Schottky", "D2", "SS34", D_SMA, 80, 110)
    s.glabel("VBUS", D2.pin("A"), IN); s.label("+5V", D2.pin("K"))
    F1 = s.place("power:PWR_FLAG", "#FLG13", "PWR_FLAG", "", 50, 90)
    s.glabel("+5V_EDGE", F1.pin("1"), IN)
    F2 = s.place("power:PWR_FLAG", "#FLG14", "PWR_FLAG", "", 50, 110)
    s.glabel("VBUS", F2.pin("1"), IN)

    # ---- U30 3.3 V LDO --------------------------------------------------------------
    U30 = s.place("Regulator_Linear:TLV1117-33", "U30", "TLV1117LV33", SOT223, 140, 90)
    s.label("+5V", U30.pin("VI")); s.label("+3V3", U30.pin("VO")); s.label("GND", U30.pin("GND"))
    for k, (ref, net) in enumerate((("C50", "+5V"), ("C51", "+3V3"))):
        C = s.place("Device:C", ref, "10u", C0603, 125 + 30 * k, 110)
        s.label(net, C.pin("1")); s.label("GND", C.pin("2"))
    s.text("Load: the RP2350B, the PSRAM (30 mA max active) and the logic, about 100 mA.", 115, 125, 1.5)

    s.write()
    print("wrote power.kicad_sch")


if __name__ == "__main__":
    main()
