"""
Build hardware/kicad/handheld.kicad_sch from circuit.py.

Every part becomes a symbol (KiCad's Device:R / Device:C for passives, a
generated pin-named box for everything else); every connected pin gets a short
wire and a net label, every unused pin a no-connect flag.  Symbol UUIDs are
derived from the reference, the same way gen_pcb.py derives footprint paths,
so the schematic and the board stay linked.

Plain Python 3 (no KiCad import needed).
"""

import json
import pathlib
import re
import uuid

import circuit

HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE / "kicad" / "handheld.kicad_sch"
KISYM = "/Applications/KiCad/KiCad.app/Contents/SharedSupport/symbols"
NS = uuid.UUID("7d3a5f1e-1c1b-4a51-9a52-6a0d1d2f3b40")
ROOT = str(uuid.uuid5(NS, "root-sheet"))
G = 2.54


def uid(*parts):
    return str(uuid.uuid5(NS, "/".join(parts)))


def sym_uuid(ref):
    return uid("symbol", ref)


# ---------------------------------------------------------------- pin names from JLC's symbols
def lcsc_pin_names():
    s = (HERE / "lib" / "lcsc.kicad_sym").read_text()
    out = {}
    for blk in re.split(r'\n  \(symbol "', s)[1:]:
        m = re.search(r'\(property "LCSC Part" "([^"]+)"', blk)
        if not m:
            continue
        pins = re.findall(r'\(pin \w+ \w+.*?\(name "([^"]*)".*?\(number "([^"]*)"', blk, re.S)
        out[m[1]] = {num: name for name, num in pins}
    return out


PIN_NAMES = lcsc_pin_names()


def footprint_pads(lib, name):
    """unique, non-empty pad numbers of a footprint, in file order"""
    txt = pathlib.Path(lib, name + ".kicad_mod").read_text()
    seen = []
    for num in re.findall(r'\(pad "?([^" ]*)"? (?:smd|thru_hole|np_thru_hole|connect)', txt):
        if num and num not in seen:
            seen.append(num)
    return seen


def extract_kicad_symbol(lib, name):
    """Copy a symbol definition out of a KiCad library, renamed to lib:name."""
    s = pathlib.Path(f"{KISYM}/{lib}.kicad_sym").read_text()
    i = s.index(f'(symbol "{name}"')
    depth, j = 0, i
    while True:
        c = s[j]
        if c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
            if depth == 0:
                break
        j += 1
    return s[i:j + 1].replace(f'(symbol "{name}"', f'(symbol "{lib}:{name}"', 1)


# ---------------------------------------------------------------- generated box symbols
def box_symbol(lib_id, pins, ref_prefix):
    """pins: list of (number, name). Half go left, half right. Returns (sexpr, pin positions)."""
    n = len(pins)
    left, right = pins[: (n + 1) // 2], pins[(n + 1) // 2:]
    rows = max(len(left), len(right))
    w = 7.62 + 1.27 * max([len(nm) for _, nm in pins] + [4]) * 0.9
    w = round(w / G) * G
    h = (rows + 1) * G
    top = h / 2
    pos = {}
    body = [f'(rectangle (start {-w / 2:.2f} {top:.2f}) (end {w / 2:.2f} {-top:.2f}) '
            f'(stroke (width 0.254) (type default)) (fill (type background)))']
    for side, group in ((-1, left), (1, right)):
        for k, (num, nm) in enumerate(group):
            y = top - G * (k + 1)
            x = side * (w / 2 + G)
            ang = 0 if side < 0 else 180
            pos[num] = (x, y, side)
            body.append(f'(pin passive line (at {x:.2f} {y:.2f} {ang}) (length {G}) '
                        f'(name "{nm}" (effects (font (size 1.0 1.0)))) '
                        f'(number "{num}" (effects (font (size 1.0 1.0)))))')
    short = lib_id.split(":")[1]
    sexpr = (f'(symbol "{lib_id}" (pin_names (offset 0.5)) (exclude_from_sim no) (in_bom yes) (on_board yes)\n'
             f'  (property "Reference" "{ref_prefix}" (at 0 {top + 1.5:.2f} 0) (effects (font (size 1.27 1.27))))\n'
             f'  (property "Value" "{short}" (at 0 {-top - 1.5:.2f} 0) (effects (font (size 1.27 1.27))))\n'
             f'  (property "Footprint" "" (at 0 0 0) (effects (font (size 1.27 1.27)) hide))\n'
             f'  (property "Datasheet" "" (at 0 0 0) (effects (font (size 1.27 1.27)) hide))\n'
             f'  (symbol "{short}_1_1"\n    ' + "\n    ".join(body) + "))")
    return sexpr, pos, h


def fp_nick(lib):
    return "lcsc" if lib.endswith("lcsc.pretty") else pathlib.Path(lib).stem


# ---------------------------------------------------------------- build
def main():
    pin_map = json.loads((HERE / "kicad" / "fpc_pin_map.json").read_text())
    lib_syms, items = {}, []

    # R / C from KiCad's library: pins 1 (top, y=+3.81) and 2 (bottom, y=-3.81)
    for lib, nm in (("Device", "R"), ("Device", "C")):
        lib_syms[f"{lib}:{nm}"] = (extract_kicad_symbol(lib, nm), {"1": (0, 3.81, 0), "2": (0, -3.81, 0)}, 10.16)

    def pins_for(p):
        if p["ref"] == "J2":
            nets = dict(p["pads"])
            for disp_pin, pad in pin_map.items():
                nets[pad] = circuit.LCD_PINS[int(disp_pin) - 1]
            names = {str(i): f"P{i}" for i in range(1, 13)}
            for disp_pin, pad in pin_map.items():
                names[pad] = ["SCLK", "SI", "SCS", "EXTCOMIN", "DISP", "VDDA", "VDD", "EXTMODE", "VSS", "VSSA"][int(disp_pin) - 1]
            names["11"], names["12"] = "MNT", "MNT"
            return [(str(i), names[str(i)]) for i in range(1, 13)], nets
        names = PIN_NAMES.get(p["lcsc"], {})
        # every pad on the footprint gets a pin, so schematic and board always match
        nums = sorted(set(footprint_pads(p["lib"], p["fp"])) | {k for k in p["pads"] if k},
                      key=lambda s: (not s.isdigit(), int(s) if s.isdigit() else 0, s))
        return [(n, (names.get(n) or n).replace("~{", "").replace("}", "")) for n in nums], p["pads"]

    x, y, col_w, row_h = 30.48, 30.48, 0, 0
    placed = []
    for p in circuit.PARTS:
        ref = p["ref"]
        if ref[0] in "RC" and ref[1:].isdigit():
            lib_id = f"Device:{'R' if ref[0] == 'R' else 'C'}"
            nets = p["pads"]
            h = lib_syms[lib_id][2]
        else:
            lib_id = f"handheld:{p['value'].replace(' ', '_')}_{ref}"
            pins, nets = pins_for(p)
            sexpr, pos, h = box_symbol(lib_id, pins, re.sub(r"\d+$", "", ref))
            lib_syms[lib_id] = (sexpr, pos, h)
        _, pos, h = lib_syms[lib_id]
        w = 45.72 if lib_id.startswith("handheld:") else 20.32
        if y + h > 270:
            x, y = x + col_w, 30.48
            col_w = 0
        cy = round((y + h / 2) / G) * G
        placed.append((p, lib_id, x, cy, nets))
        y += h + 12.7
        col_w = max(col_w, w + 25.4)

    out = [f'(kicad_sch (version 20231120) (generator "memlcd-gen_sch") (generator_version "1.0")',
           f'  (uuid "{ROOT}") (paper "A2")',
           '  (title_block (title "memlcd handheld") (comment 1 "Generated from hardware/circuit.py -- edit that, not this file"))',
           "  (lib_symbols"]
    out += ["    " + s for s, _, _ in lib_syms.values()]
    out.append("  )")

    for p, lib_id, sx, sy, nets in placed:
        ref = p["ref"]
        su = sym_uuid(ref)
        fp = f'{fp_nick(p["lib"])}:{p["fp"]}'
        props = [("Reference", ref, -8.0 if lib_id.startswith("Device") else -1), ("Value", p["value"], 8.0),
                 ("Footprint", fp, None), ("Datasheet", "", None), ("LCSC", p["lcsc"], None),
                 ("Description", p["desc"], None)]
        h = lib_syms[lib_id][2]
        s = [f'  (symbol (lib_id "{lib_id}") (at {sx:.2f} {sy:.2f} 0) (unit 1) (exclude_from_sim no) '
             f'(in_bom {"no" if p["hand"] else "yes"}) (on_board yes) (dnp no) (uuid "{su}")']
        for k, (name, val, dy) in enumerate(props):
            if dy is None:
                s.append(f'    (property "{name}" "{val}" (at {sx:.2f} {sy:.2f} 0) (effects (font (size 1.27 1.27)) hide))')
            else:
                yy = sy + (dy if dy != -1 else -(h / 2 + 1.5))
                s.append(f'    (property "{name}" "{val}" (at {sx + (2.5 if lib_id.startswith("Device") else 0):.2f} {yy:.2f} 0) (effects (font (size 1.27 1.27))))')
        for num in lib_syms[lib_id][1]:
            s.append(f'    (pin "{num}" (uuid "{uid(ref, "pin", num)}"))')
        s.append(f'    (instances (project "handheld" (path "/{ROOT}" (reference "{ref}") (unit 1)))))')
        out += s

        # wires + labels / no-connects
        for num, (px, py, side) in lib_syms[lib_id][1].items():
            ax, ay = sx + px, sy - py               # pin connection point (schematic y is down)
            net = nets.get(num, "")
            if not net:
                out.append(f'  (no_connect (at {ax:.2f} {ay:.2f}) (uuid "{uid(ref, "nc", num)}"))')
                continue
            if side == 0:                            # R/C: vertical pins
                dy = -G if py > 0 else G
                bx, by, ang, just = ax, ay + dy, (90 if py > 0 else 270), "left"
            else:
                bx, by = ax + side * G, ay
                ang, just = (180, "right") if side < 0 else (0, "left")
            out.append(f'  (wire (pts (xy {ax:.2f} {ay:.2f}) (xy {bx:.2f} {by:.2f})) '
                       f'(stroke (width 0) (type default)) (uuid "{uid(ref, "w", num)}"))')
            # global labels -> net names without a sheet prefix, matching the board
            out.append(f'  (global_label "{net}" (shape passive) (at {bx:.2f} {by:.2f} {ang}) (fields_autoplaced yes) '
                       f'(effects (font (size 1.27 1.27)) (justify {just})) (uuid "{uid(ref, "l", num)}") '
                       f'(property "Intersheetrefs" "${{INTERSHEET_REFS}}" (at {bx:.2f} {by:.2f} 0) '
                       f'(effects (font (size 1.27 1.27)) hide)))')

    # also save the generated symbols as a project library so KiCad is happy
    lib = ['(kicad_symbol_lib (version 20231120) (generator "memlcd-gen_sch")']
    for lib_id, (sx_, _, _) in lib_syms.items():
        if lib_id.startswith("handheld:"):
            lib.append("  " + sx_.replace(f'(symbol "{lib_id}"', f'(symbol "{lib_id.split(":")[1]}"', 1))
    lib.append(")")
    (HERE / "kicad" / "handheld.kicad_sym").write_text("\n".join(lib) + "\n")
    (HERE / "kicad" / "sym-lib-table").write_text(
        '(sym_lib_table\n  (version 7)\n  (lib (name "handheld")(type "KiCad")(uri "${KIPRJMOD}/handheld.kicad_sym")(options "")(descr "generated"))\n)\n')
    out.append('  (sheet_instances (path "/" (page "1")))')
    out.append(")")
    OUT.write_text("\n".join(out) + "\n")
    print(f"wrote {OUT}: {len(placed)} symbols")


if __name__ == "__main__":
    main()
