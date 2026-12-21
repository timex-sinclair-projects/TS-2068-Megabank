#!/usr/bin/env python3
"""Write the project symbol library, hardware/lib/megabank.kicad_sym, and the PSRAM footprint.

  TS2068_Edge        the 2068 edge connector, copied from v3's gen_edge_symbol.py.
                     Pin numbers A1..A32 / B1..B32 (no A6/B6, the keying slot),
                     names per the TS2068 Technical Manual table 2.4.1-1. All pins
                     passive so ERC judges the nets by what is attached on the card.
  IS66WVE4M16EBLL    64 Mbit asynchronous PSRAM, 48-ball TFBGA (ISSI datasheet Rev. D2,
                     ball assignment on page 3). The memory sheet uses it as 4M x 8:
                     LB# low, UB# high, DQ8-DQ15 unused, ZZ# high.
Also writes the PSRAM's footprint, lib/megabank.pretty/TFBGA-48_6x8mm_Layout6x8_P0.75mm.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gen_board import SIDE_A, SIDE_B, HW  # noqa: E402

PITCH = 2.54
PIN_LEN = 5.08
FONT = '(effects (font (size 1.27 1.27)))'


def _props(ref, name, fp, descr, kw, top, bottom):
    return [f'    (property "Reference" "{ref}" (at 0 {top:.2f} 0) {FONT})',
            f'    (property "Value" "{name}" (at 0 {bottom:.2f} 0) {FONT})',
            f'    (property "Footprint" "{fp}" (at 0 0 0) (effects (font (size 1.27 1.27)) (hide yes)))',
            '    (property "Datasheet" "" (at 0 0 0) (effects (font (size 1.27 1.27)) (hide yes)))',
            f'    (property "Description" "{descr}" (at 0 0 0) (effects (font (size 1.27 1.27)) (hide yes)))',
            f'    (property "ki_keywords" "{kw}" (at 0 0 0) (effects (font (size 1.27 1.27)) (hide yes)))']


def _pin(kind, x, y, ang, name, num):
    return (f'      (pin {kind} line (at {x:.2f} {y:.2f} {ang}) (length {PIN_LEN}) '
            f'(name "{name}" {FONT}) (number "{num}" {FONT}))')


def edge_symbol():
    name, w, rows = "TS2068_Edge", 25.4, 32
    top = (rows - 1) * PITCH / 2
    lines = [f'  (symbol "{name}" (pin_names (offset 1.016)) (exclude_from_sim no) (in_bom yes) (on_board yes)']
    lines += _props("P", name, "megabank:TS2068_EdgeConnector_2x32",
                    "TS2068 rear expansion connector, 2x32 card edge, slot at position 6",
                    "TS2068 Timex Sinclair edge connector", top + 3.81, -top - 3.81)
    lines += [f'    (symbol "{name}_0_1"',
              f'      (rectangle (start {-w/2:.2f} {top + 1.27:.2f}) (end {w/2:.2f} {-top - 1.27:.2f}) (stroke (width 0.254) (type default)) (fill (type background)))',
              '    )', f'    (symbol "{name}_1_1"']
    for i in range(rows):
        pos = i + 1
        if pos == 6:
            continue
        y = top - i * PITCH
        lines.append(_pin("passive", -w/2 - PIN_LEN, y, 0, SIDE_A[i], f"A{pos}"))
        lines.append(_pin("passive", w/2 + PIN_LEN, y, 180, SIDE_B[i], f"B{pos}"))
    lines += ['    )', '  )']
    return lines


# IS66WVE4M16EBLL 48-ball TFBGA, ball -> name. ISSI datasheet IS66/67WVE4M16EALL/BLL/CLL
# Rev. D2 (August 2018), "48Ball TFBGA Ball Assignment", top view (balls down): rows A-H,
# columns 1-6. Checked against the figure, not only the extracted text.
PSRAM_BALLS = {
    "A1": "~{LB}", "A2": "~{OE}", "A3": "A0", "A4": "A1", "A5": "A2", "A6": "~{ZZ}",
    "B1": "DQ8", "B2": "~{UB}", "B3": "A3", "B4": "A4", "B5": "~{CE}", "B6": "DQ0",
    "C1": "DQ9", "C2": "DQ10", "C3": "A5", "C4": "A6", "C5": "DQ1", "C6": "DQ2",
    "D1": "VSSQ", "D2": "DQ11", "D3": "A17", "D4": "A7", "D5": "DQ3", "D6": "VDD",
    "E1": "VDDQ", "E2": "DQ12", "E3": "A21", "E4": "A16", "E5": "DQ4", "E6": "VSS",
    "F1": "DQ14", "F2": "DQ13", "F3": "A14", "F4": "A15", "F5": "DQ5", "F6": "DQ6",
    "G1": "DQ15", "G2": "A19", "G3": "A12", "G4": "A13", "G5": "~{WE}", "G6": "DQ7",
    "H1": "A18", "H2": "A8", "H3": "A9", "H4": "A10", "H5": "A11", "H6": "A20",
}
PSRAM_FP = "megabank:TFBGA-48_6x8mm_Layout6x8_P0.75mm"


def psram_symbol():
    name, w = "IS66WVE4M16EBLL", 20.32
    by = {v: k for k, v in PSRAM_BALLS.items()}
    left = [f"A{i}" for i in range(22)]
    right = [f"DQ{i}" for i in range(16)]
    ctl = ["~{CE}", "~{OE}", "~{WE}", "~{LB}", "~{UB}", "~{ZZ}"]
    rows = max(len(left), len(right) + 1 + len(ctl))
    top = (rows - 1) * PITCH / 2
    top = round(top / 1.27) * 1.27
    lines = [f'  (symbol "{name}" (pin_names (offset 1.016)) (exclude_from_sim no) (in_bom yes) (on_board yes)']
    lines += _props("U", name, PSRAM_FP,
                    "64 Mbit (4M x 16) asynchronous/page pseudo-SRAM, 2.7-3.6 V, 70 ns, 48-ball TFBGA 6x8 mm",
                    "PSRAM pseudo SRAM CellularRAM ISSI", top + 6.35, -top - 6.35)
    bot = top - (rows - 1) * PITCH
    lines += [f'    (symbol "{name}_0_1"',
              f'      (rectangle (start {-w/2:.2f} {top + 1.27:.2f}) (end {w/2:.2f} {bot - 1.27:.2f}) (stroke (width 0.254) (type default)) (fill (type background)))',
              '    )', f'    (symbol "{name}_1_1"']
    for i, n in enumerate(left):
        lines.append(_pin("input", -w/2 - PIN_LEN, top - i * PITCH, 0, n, by[n]))
    for i, n in enumerate(right):
        lines.append(_pin("bidirectional", w/2 + PIN_LEN, top - i * PITCH, 180, n, by[n]))
    for i, n in enumerate(ctl):
        lines.append(_pin("input", w/2 + PIN_LEN, top - (len(right) + 1 + i) * PITCH, 180, n, by[n]))
    # power on the top and bottom edges, the I/O rail beside the core rail
    lines.append(_pin("power_in", -2.54, top + 1.27 + PIN_LEN, 270, "VDD", by["VDD"]))
    lines.append(_pin("power_in", 2.54, top + 1.27 + PIN_LEN, 270, "VDDQ", by["VDDQ"]))
    lines.append(_pin("power_in", -2.54, bot - 1.27 - PIN_LEN, 90, "VSS", by["VSS"]))
    lines.append(_pin("power_in", 2.54, bot - 1.27 - PIN_LEN, 90, "VSSQ", by["VSSQ"]))
    lines += ['    )', '  )']
    return lines


def psram_footprint():
    """TFBGA-48, 6 x 8 mm body, 6 x 8 balls at 0.75 mm (ISSI's 48L 6x8mm TF-BGA outline,
    JEDEC MO-207: ball 0.35 nominal, E 6.00 across columns 1-6, D 8.00 along rows A-H).
    Lands 0.30 mm NSMD (about 85% of the ball), so a 0.5/0.25 via fits on the diagonal
    between four balls with 0.13 mm to copper and 0.255 mm hole to copper."""
    name, pitch, pad = "TFBGA-48_6x8mm_Layout6x8_P0.75mm", 0.75, 0.30
    bw, bh = 6.0, 8.0
    out = [f'(footprint "{name}"', '  (version 20241229) (generator "gen_symbols.py") (generator_version "1")',
           '  (layer "F.Cu")',
           '  (descr "TFBGA-48, NSMD, 6.0x8.0mm body, 6x8 balls, 0.75mm pitch (ISSI 48L 6x8mm TF-BGA, JEDEC MO-207); 0.30mm lands")',
           '  (tags "BGA 48 0.75 TFBGA PSRAM")',
           f'  (property "Reference" "REF**" (at 0 {-bh/2 - 1:.2f} 0) (layer "F.SilkS") (effects (font (size 0.8 0.8) (thickness 0.12))))',
           f'  (property "Value" "{name}" (at 0 {bh/2 + 1:.2f} 0) (layer "F.Fab") (effects (font (size 0.8 0.8) (thickness 0.12))))',
           '  (attr smd)']
    hx, hy = bw / 2, bh / 2
    s = 0.11
    # silk: a corner mark at A1 and the outline's other three corners
    out.append(f'  (fp_line (start {-hx - s:.2f} {-hy + 1:.2f}) (end {-hx - s:.2f} {-hy - s:.2f}) (stroke (width 0.12) (type solid)) (layer "F.SilkS"))')
    out.append(f'  (fp_line (start {-hx - s:.2f} {-hy - s:.2f}) (end {-hx + 1:.2f} {-hy - s:.2f}) (stroke (width 0.12) (type solid)) (layer "F.SilkS"))')
    out.append(f'  (fp_circle (center {-hx - 0.5:.2f} {-hy - 0.5:.2f}) (end {-hx - 0.4:.2f} {-hy - 0.5:.2f}) (stroke (width 0.2) (type solid)) (fill yes) (layer "F.SilkS"))')
    for sx, sy in ((1, -1), (1, 1), (-1, 1)):
        x, y = sx * (hx + s), sy * (hy + s)
        out.append(f'  (fp_line (start {x:.2f} {y:.2f}) (end {x - sx * 1:.2f} {y:.2f}) (stroke (width 0.12) (type solid)) (layer "F.SilkS"))')
        out.append(f'  (fp_line (start {x:.2f} {y:.2f}) (end {x:.2f} {y - sy * 1:.2f}) (stroke (width 0.12) (type solid)) (layer "F.SilkS"))')
    out.append(f'  (fp_poly (pts (xy {-hx + 1:.2f} {-hy:.2f}) (xy {hx:.2f} {-hy:.2f}) (xy {hx:.2f} {hy:.2f}) (xy {-hx:.2f} {hy:.2f}) (xy {-hx:.2f} {-hy + 1:.2f})) (stroke (width 0.1) (type solid)) (fill no) (layer "F.Fab"))')
    out.append(f'  (fp_rect (start {-hx - 0.25:.2f} {-hy - 0.25:.2f}) (end {hx + 0.25:.2f} {hy + 0.25:.2f}) (stroke (width 0.05) (type solid)) (fill no) (layer "F.CrtYd"))')
    out.append('  (fp_text user "${REFERENCE}" (at 0 0 0) (layer "F.Fab") (effects (font (size 0.8 0.8) (thickness 0.12))))')
    for r, row in enumerate("ABCDEFGH"):
        for c in range(6):
            x, y = (c - 2.5) * pitch, (r - 3.5) * pitch
            out.append(f'  (pad "{row}{c + 1}" smd circle (at {x:.4f} {y:.4f}) (size {pad} {pad}) (property pad_prop_bga) (layers "F.Cu" "F.Mask" "F.Paste"))')
    out.append(')')
    path = os.path.join(HW, "lib", "megabank.pretty", name + ".kicad_mod")
    with open(path, "w") as f:
        f.write("\n".join(out) + "\n")
    print("wrote", path)


def main():
    lines = ['(kicad_symbol_lib (version 20241209) (generator "gen_symbols.py") (generator_version "1")']
    lines += edge_symbol() + psram_symbol() + [')']
    path = os.path.join(HW, "lib", "megabank.kicad_sym")
    with open(path, "w") as f:
        f.write("\n".join(lines) + "\n")
    print("wrote", path)
    psram_footprint()


if __name__ == "__main__":
    main()
