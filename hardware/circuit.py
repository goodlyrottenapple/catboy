"""
The circuit: every part, its footprint, JLCPCB part number, board side,
placement, and pad -> net map.  gen_pcb.py and gen_sch.py both read this, so
the board and the schematic always agree.

Placement is in layout.py's board coordinates (mm, front view, y down).
`orient` names a rule that gen_pcb.py uses to rotate/flip the footprint
(see ORIENT in gen_pcb.py); plain parts use `rot` (degrees, front view).
"""

import json
import pathlib

L = json.loads((pathlib.Path(__file__).parent / "layout.json").read_text())

KI = "/Applications/KiCad/KiCad.app/Contents/SharedSupport/footprints"
LC = str(pathlib.Path(__file__).parent / "lib" / "lcsc.pretty")

R0603 = (f"{KI}/Resistor_SMD.pretty", "R_0603_1608Metric")
C0603 = (f"{KI}/Capacitor_SMD.pretty", "C_0603_1608Metric")
C0805 = (f"{KI}/Capacitor_SMD.pretty", "C_0805_2012Metric")
C0402 = (f"{KI}/Capacitor_SMD.pretty", "C_0402_1005Metric")
L0402 = (f"{KI}/Inductor_SMD.pretty", "L_0402_1005Metric")
L0805 = (f"{KI}/Inductor_SMD.pretty", "L_0805_2012Metric")
TP = (f"{KI}/TestPoint.pretty", "TestPoint_Pad_D1.5mm")

LCSC_R = {"10k": "C25804", "5.1k": "C23186", "100k": "C25803", "2.4k": "C22940", "1M": "C22935"}
LCSC_C = {"100nF": "C14663", "1uF": "C15849", "4.7uF": "C19666", "10uF": "C19702"}

PARTS = []


def part(ref, value, fp, lcsc, side, x, y, pads, rot=0, orient=None, hand=False, desc=""):
    PARTS.append(dict(ref=ref, value=value, lib=fp[0], fp=fp[1], lcsc=lcsc, side=side,
                      x=round(x, 3), y=round(y, 3), rot=rot, orient=orient, pads=pads,
                      hand=hand, desc=desc))


def R(ref, value, x, y, a, b, rot=0, side="B"):
    part(ref, value, R0603, LCSC_R[value], side, x, y, {"1": a, "2": b}, rot)


def C(ref, value, x, y, a, b="GND", rot=0, side="B", fp0402=False):
    fp = C0805 if value == "22uF" else (C0402 if value.endswith("pF") or fp0402 else C0603)
    lcsc = "C1525" if (fp0402 and value == "100nF") else LCSC_C[value]
    part(ref, value, fp, lcsc, side, x, y, {"1": a, "2": b}, rot)


AX = L["AXIS_X"]

# ---------------------------------------------------------------- USB-C + ESD
part("J1", "USB-C", (LC, "USB-C_SMD-TYPE-C-31-M-12_1"), "C165948", "B", AX, 0, orient="usb_top",
     pads={"A1B12": "GND", "B1A12": "GND", "A4B9": "VBUS", "B4A9": "VBUS", "A5": "CC1", "B5": "CC2",
           "A6": "USB_DP", "B6": "USB_DP", "A7": "USB_DN", "B7": "USB_DN",
           "1": "GND", "2": "GND", "3": "GND", "4": "GND"},
     desc="USB-C receptacle, centred on the top edge")
R("R1", "5.1k", 37.6, 2.6, "CC1", "GND", rot=90)
R("R2", "5.1k", 49.8, 8.3, "CC2", "GND", rot=90)   # right of the USB-C, next to the CC2 escape via
part("U1", "SRV05-4", (LC, "SOT-23-6_L2.9-W1.6-P0.95-LS2.8-BR"), "C85364", "B", 33.0, 5.0, rot=90,
     pads={"1": "USB_DP", "3": "USB_DN", "2": "GND", "5": "VBUS", "4": "", "6": ""},
     desc="USB ESD protection (JLC preferred part)")

# ---------------------------------------------------------------- charger + power path
C("C1", "4.7uF", 29.6, 2.6, "VBUS", rot=90)
part("U2", "TP4054", (LC, "SOT-23-5_L3.0-W1.7-P0.95-LS2.8-BL"), "C32574", "B", 26.0, 5.0, rot=90,
     pads={"1": "CHG_STAT", "2": "GND", "3": "VBAT", "4": "VBUS", "5": "PROG"},
     desc="Li-ion charger, ~420 mA (R3 = 2.4k; JLC preferred part); CHRG -> GPIO27")
R("R3", "2.4k", 22.6, 2.6, "PROG", "GND", rot=90)
C("C2", "4.7uF", 22.6, 6.6, "VBAT", rot=90)
# power path: top-left, beside the charger (keeps the RP2354's left side free for its escapes)
part("D2", "B5819W", (LC, "SOD-123_L2.7-W1.6-LS3.7-RD-1"), "C8598", "B", 12.6, 2.9,
     pads={"2": "VBUS", "1": "VSYS"}, desc="power path: USB -> system")
part("Q1", "AO3401A", (f"{KI}/Package_TO_SOT_SMD.pretty", "SOT-23"), "C15127", "B", 17.8, 3.4, rot=90,
     pads={"1": "PP_G", "2": "VSYS", "3": "PP_MID"}, desc="power path: battery -> system (off on USB or switched off)")
# Q3: Q1's twin, drain to drain (common-drain back-to-back), so the two body
# diodes face each other and nothing flows either way while the gate is high.
# A single FET can't switch the battery off: its body diode (drain -> source)
# would still feed VSYS from the battery.  Q3's source is the battery, Q1's is
# VSYS; both gates on PP_G (R26 to VBAT = off, the switch via R5 = on, USB via
# D7 = off).  It sits in the battery trunk in the empty strip left of the pack.
part("Q3", "AO3401A", (f"{KI}/Package_TO_SOT_SMD.pretty", "SOT-23"), "C15127", "B", 11.6, 27.0, rot=90,
     pads={"1": "PP_G", "2": "VBAT", "3": "PP_MID"}, desc="power switch: battery side (back-to-back with Q1)")
# Q1's gate: pulled up to the battery (off) by R26, pulled down (on) by R5 only
# while the power switch connects it to ground; USB lifts it through D7 (a
# low-leakage silicon diode: a Schottky's reverse leakage across 1M would turn
# Q1 back on).  The switch carries microamps; charging works with it off.
part("D7", "1N4148W", (LC, "SOD-123_L2.7-W1.6-LS3.7-RD-1"), "C81598", "B", 12.6, 7.0,
     pads={"1": "PP_G", "2": "VBUS"}, rot=270, desc="USB holds the power-path FET off")   # VBUS end down, onto the spine
sw = L["PWR_SW"]
# (high impedance, so they sit well away from the switch, under the speaker driver)
R("R26", "1M", 7.6, 22.5, "PP_G", "VBAT", rot=270)     # VBAT end down, towards Q3's source
R("R5", "100k", 4.6, 22.5, "PP_G", "PWR_SW", rot=90)
part("SW10", "OS102011MA1QN1", (f"{KI}/Button_Switch_THT.pretty", "SW_Slide_SPDT_Angled_CK_OS102011MA1Q"), "", "B",
     sw[0], sw[1], rot=L["PWR_SW_ROT"], hand=True, pads={"1": "GND", "2": "PWR_SW", "3": ""},
     desc="power switch (hand-solder): C&K OS102011MA1QN1, right-angle slide")

# ---------------------------------------------------------------- 3.3 V: two basic XC6206 (200 mA)
# U3: RP2354 + display logic + charge pump.  U4: the Wi-Fi module on its own
# (ESP8266 TX peaks ~170 mA), with plenty of bulk; a Wi-Fi brown-out can't
# reset the MCU.
part("U3", "XC6206P332MR", (LC, "SOT-23-3_L2.9-W1.6-P1.90-LS2.8-BR"), "C5446", "B", 52.0, 33.0, rot=180,
     pads={"1": "GND", "2": "3V3", "3": "VSYS"}, desc="3.3 V LDO (MCU, display logic)")
C("C3", "1uF", 49.9, 35.6, "VSYS", rot=90)
C("C4", "10uF", 54.6, 35.6, "3V3", rot=90)
part("U4", "XC6206P332MR", (LC, "SOT-23-3_L2.9-W1.6-P1.90-LS2.8-BR"), "C5446", "B", 80.6, 20.0, rot=90,
     pads={"1": "GND", "2": "3V3_WIFI", "3": "VSYS"}, desc="3.3 V LDO (Wi-Fi module only)")
C("C5", "1uF", 80.6, 16.4, "VSYS", rot=90)
part("C6", "22uF", C0805, "C45783", "B", 83.6, 20.0, rot=90, pads={"1": "3V3_WIFI", "2": "GND"})
part("C7", "100uF", (f"{KI}/Capacitor_SMD.pretty", "C_1206_3216Metric"), "C15008", "B", 80.8, 24.6,
     pads={"1": "3V3_WIFI", "2": "GND"}, desc="Wi-Fi supply bulk (TX bursts)")

# ---------------------------------------------------------------- RP2354A + Raspberry Pi's reference block
# The chip, its core-regulator parts, decoupling, USB resistors and crystal are
# placed (mirrored onto the back) exactly as on Raspberry Pi's "Minimal" RP2350
# board, together with that board's copper around them: see lib/rp2350_ref.json
# and gen_pcb.place_ref_block().  RP2354A = RP2350A + 2 MB flash in package
# (QSPI pins 55-59 unused).
RPI = str(pathlib.Path(__file__).parent / "lib" / "rpi.pretty")
REF = json.loads((pathlib.Path(__file__).parent / "lib" / "rp2350_ref.json").read_text())
RX, RY = L["RP_C"]
RP = {"1": "3V3", "11": "3V3", "20": "3V3", "30": "3V3", "38": "3V3", "45": "3V3", "44": "3V3",
      "49": "3V3", "53": "3V3", "54": "3V3", "6": "1V1", "23": "1V1", "39": "1V1", "50": "1V1",
      "46": "VREG_AVDD", "47": "GND", "48": "VREG_LX", "51": "USB_DN_MCU", "52": "USB_DP_MCU",
      "21": "XIN", "22": "XOUT", "24": "SWCLK", "25": "SWDIO", "26": "RUN", "60": "QSPI_SS", "61": "GND",
      # display (SPI0 + PWM) on the side facing the FPC connector, in the FPC's
      # pin order so the bus routes as a nested staircase (pre-routed in gen_pcb)
      "4": "LCD_SCLK", "5": "LCD_SI", "7": "LCD_SCS", "9": "LCD_EXTCOMIN", "10": "LCD_DISP",  # GPIO2,3,4,6,7
      # buttons on the bottom row (GPIO12-14, 16-19)
      "16": "BTN_A", "17": "BTN_B", "18": "BTN_MENU",
      "15": "BTN_SELECT",                           # GPIO11 (GPIO15 has no escape room)
      "27": "BTN_UP", "28": "BTN_DOWN", "29": "BTN_LEFT", "31": "BTN_RIGHT",
      # Wi-Fi: UART1 TX/RX (GPIO24/25), IO0 (GPIO22) -- pre-routed up the left
      # side to the module; EN (GPIO8) -- pre-routed up the right side
      "36": "UART_RP_TX", "37": "UART_RP_RX", "34": "WIFI_IO0", "12": "WIFI_EN",
      # ADC / status
      "43": "VBAT_SENSE", "41": "CHG_STAT",         # GPIO29 (ADC3), GPIO27
      "32": "SPK_PWM"}                              # GPIO20 (PWM2A): speaker
      # (no VBUS-sense divider: firmware sees USB from the USB stack / CHG_STAT)
# reference ref -> (our ref, value, lcsc, description)
REF_PARTS = {
    "U1": ("U6", "RP2354A", "C41378174", "MCU: 2x Cortex-M33 150 MHz, 520 KB RAM, 2 MB flash in package"),
    "L1": ("L1", "3.3uH", "C42411119", "RP2354 core regulator inductor (Abracon AOTA, polarity dot!)"),
    "C6": ("C30", "4.7uF", "C23733", "VREG_VIN"), "C7": ("C31", "4.7uF", "C23733", "1V1 out"),
    "C9": ("C32", "4.7uF", "C23733", "VREG_AVDD"), "R3": ("R20", "33R", "C25105", "VREG_AVDD filter"),
    "C8": ("C33", "100nF", "C1525", ""), "C10": ("C34", "100nF", "C1525", ""), "C11": ("C35", "100nF", "C1525", ""),
    "C12": ("C36", "100nF", "C1525", ""), "C13": ("C37", "100nF", "C1525", ""), "C14": ("C38", "100nF", "C1525", ""),
    "C15": ("C39", "100nF", "C1525", ""), "C16": ("C40", "100nF", "C1525", ""), "C17": ("C41", "100nF", "C1525", ""),
    "C18": ("C42", "100nF", "C1525", ""),
    "R7": ("R15", "22R", "C25092", "USB D+ series"), "R8": ("R16", "22R", "C25092", "USB D- series"),
    "R2": ("R21", "1k", "C11702", "crystal drive"),
    "C3": ("C23", "22pF", "C1555", "XIN load"), "C4": ("C24", "22pF", "C1555", "XOUT load"),
    "X1": ("Y1", "12MHz", "C9002", "12 MHz crystal (X322512MSB4SI, basic)"),
}
for their, (ref, value, lcsc, desc) in REF_PARTS.items():
    rp_ = REF["parts"][their]
    pads = RP if their == "U1" else {k: v for k, v in rp_["pads"].items() if v}
    part(ref, value, (RPI, rp_["fp"]), lcsc, "B", RX - rp_["pos"][0], RY + rp_["pos"][1], pads,
         orient="ref:" + their, desc=desc)

# RESET: basic top-push tact under a pinhole in the cover (diagonal pads 1/4)
part("SW8", "TS-1187A-B-A-B", (LC, "SW-SMD_4P-L5.1-W5.1-P3.70-LS6.5-TL_H1.5"), "C318884", "B",
     L["RUN_BTN"][0], L["RUN_BTN"][1], pads={"1": "RUN", "4": "GND"}, desc="RESET (RUN), paperclip pinhole")
R("R8", "10k", 61.0, 57.0, "RUN", "3V3", rot=90)
# BOOTSEL = front B button: QSPI_SS -> 1k -> Schottky -> BTN_B.  Holding B at
# reset pulls QSPI_SS low (USB boot).  The diode stops flash traffic showing up
# as B presses; the chip drives QSPI_SS harder than the 1k, so pressing B while
# running is harmless.  B gets an external pull-up (GPIOs reset pulled DOWN).
part("R22", "1k", (f"{KI}/Resistor_SMD.pretty", "R_0402_1005Metric"), "C11702", "B", 67.3, 30.4,
     pads={"1": "QSPI_SS", "2": "BOOTSEL_K"})
part("D4", "B5819W", (LC, "SOD-123_L2.7-W1.6-LS3.7-RD-1"), "C8598", "B", 70.6, 30.4,
     pads={"2": "BOOTSEL_K", "1": "BTN_B"}, desc="BOOTSEL via the B button")
R("R23", "10k", 70.5, 49.0, "BTN_B", "3V3", rot=90)
# SWD debug pads (not assembled)
for i, (net, (x, y)) in enumerate((("SWCLK", (58.2, 52.0)), ("SWDIO", (55.4, 52.0)), ("GND", (56.8, 55.4)))):
    part(f"TP{i + 1}", net, TP, "", "B", x, y, pads={"1": net}, hand=True, desc=f"SWD pad {net}")

# ---------------------------------------------------------------- Wi-Fi: ESP-12F (castellated, hand-solderable)
# Ships with AT firmware; UART at the RP2354's UART1.  EN is driven by the
# RP2354 (pulled low: module off until firmware enables it); IO0 is driven too,
# so the RP2354 can reflash the module (esp-serial-flasher).
WX, WY = L["WIFI_X0"] + L["WIFI_W"] / 2, L["WIFI_Y0"] + 16.26     # footprint origin
part("U7", "ESP-12F", (LC, "WIRELM-SMD_ESP-12F"), "C19949064", "B", WX, WY,
     pads={"1": "WIFI_RST", "3": "WIFI_EN", "8": "3V3_WIFI", "15": "GND", "16": "WIFI_IO15",
           "17": "WIFI_IO2", "18": "WIFI_IO0", "21": "UART_RP_TX", "22": "UART_RP_RX"},
     desc="Wi-Fi coprocessor (ESP8266, AT firmware); may be left off and hand-soldered")
R("R9", "10k", 79.4, 11.0, "WIFI_RST", "3V3_WIFI", rot=90)
R("R10", "10k", 81.6, 11.0, "WIFI_EN", "GND", rot=90)
R("R13", "10k", 50.9, 14.5, "WIFI_IO0", "3V3", rot=90)
R("R14", "10k", 50.9, 20.0, "WIFI_IO2", "3V3", rot=90)
R("R17", "10k", 50.9, 23.0, "WIFI_IO15", "GND", rot=90)

# ---------------------------------------------------------------- display 5 V: charge pump + LDO (no inductor)
# ICL7660 positive doubler (datasheet fig. 18, LV to GND below 3.5 V):
# 3.3 V -> ~6 V, then HT7550 -> 5.0 V for VDD/VDDA/EXTMODE (uA-level load).
part("U5", "ICL7660AIBAZA", (LC, "SOIC-8_L5.0-W4.0-P1.27-LS6.0-BL"), "C7881", "B", 77.0, 44.6,
     pads={"8": "3V3", "3": "GND", "6": "GND", "2": "PUMP"}, desc="charge pump (JLC preferred)")
part("D3", "B5819W", (LC, "SOD-123_L2.7-W1.6-LS3.7-RD-1"), "C8598", "B", 82.2, 42.2,
     pads={"2": "3V3", "1": "PUMP_H"}, rot=90)
part("D5", "B5819W", (LC, "SOD-123_L2.7-W1.6-LS3.7-RD-1"), "C8598", "B", 84.4, 42.2,
     pads={"2": "PUMP_H", "1": "6V"}, rot=90)
part("C8", "10uF", C0603, "C19702", "B", 82.6, 47.0, pads={"1": "PUMP_H", "2": "PUMP"}, rot=90)
C("C9", "10uF", 84.6, 47.0, "6V", rot=90)
C("C10", "1uF", 78.6, 38.6, "3V3", rot=90)
part("U8", "HT7550-1", (LC, "SOT-89-3_L4.5-W2.5-P1.50-LS4.2-BR"), "C16106", "B", 78.0, 51.6, rot=90,
     pads={"1": "GND", "2": "6V", "3": "5V"}, desc="5 V LDO for the LCD (JLC preferred, 2.5 uA Iq)")
C("C11", "10uF", 82.6, 51.6, "5V", rot=90)
C("C12", "100nF", 84.6, 51.6, "5V", rot=90)
# Sharp's recommended parts at the panel (LD-29205C fig. 10-1): 1 uF on VDD/VDDA
# (joined at J2) and >= 560 pF on DISP (1 nF basic; DISP only switches at
# power-up/down, and at 12 mA drive its edge stays about at the 50 ns limit)
part("C14", "1uF", C0402, "C52923", "B", 77.1, 32.6, rot=90, pads={"1": "GND", "2": "5V"})
part("C15", "1nF", C0603, "C1588", "B", 77.15, 35.4, rot=90, pads={"1": "GND", "2": "LCD_DISP"})
# FH34SRJ: pads 1..10 are assigned in gen_pcb.py by physical position, so the
# ribbon's pin 1 lands on the right pad after its U-turn through the slot.
LCD_PINS = ["LCD_SCLK", "LCD_SI", "LCD_SCS", "LCD_EXTCOMIN", "LCD_DISP",
            "5V", "5V", "5V", "GND", "GND"]    # display pins 1..10 (VDDA, VDD, EXTMODE = 5 V)
part("J2", "FH34SRJ-10S-0.5SH", (LC, "FFC-SMD_10P-P0.50_FH34SRJ-10S-0.5SH"), "C324723", "B",
     L["FPC_CONN_MOUTH_X"], L["FPC_CONN_Y"], orient="fpc_mouth_right",
     pads={"11": "GND", "12": "GND"}, desc="LS032B7DD02 FPC, mouth towards the slot")

# ---------------------------------------------------------------- battery + sensing
part("J3", "BATT", (str(pathlib.Path(__file__).parent / "lib" / "handheld.pretty"), "WIRE_THT_2"), "", "B",
     L["BATT_CONN"][0], L["BATT_CONN"][1], hand=True,
     pads={"1": "VBAT", "2": "GND"}, desc="battery wire leads, through-hole (hand-solder): pad 1 = + red, pad 2 = - black")
# battery voltage: 1/2 divider into GPIO29 (ADC3), ~21 uA standing drain; VBUS
# present: 1/2 divider into GPIO28.  Both in the strip left of the Wi-Fi module.
R("R6", "100k", 53.4, 14.5, "VBAT", "VBAT_SENSE", rot=90)
R("R7", "100k", 53.4, 20.0, "VBAT_SENSE", "GND", rot=90)
C("C13", "100nF", 53.4, 23.0, "VBAT_SENSE", rot=90)

# ---------------------------------------------------------------- front: buttons (hand-soldered)
BTN_NETS = {"SW_UP": "BTN_UP", "SW_DOWN": "BTN_DOWN", "SW_LEFT": "BTN_LEFT", "SW_RIGHT": "BTN_RIGHT",
            "SW_A": "BTN_A", "SW_B": "BTN_B", "SW_MENU": "BTN_MENU", "SW_SELECT": "BTN_SELECT"}
# SW1-SW7 in SWITCHES order; SW8 is the RESET switch on the back, so SELECT is SW9
SW_REFS = {k: (f"SW{i + 1}" if i < 7 else f"SW{i + 2}") for i, k in enumerate(L["SWITCHES"])}
for k, (x, y) in L["SWITCHES"].items():
    # diagonal pads 1 and 4 are always across the switch, whichever pairs are linked
    part(SW_REFS[k], "B3FS-1000P", (LC, "KEY-SMD_4P-L6.0-W6.3-P4.50-LS8.0"), "C271750", "F", x, y,
         pads={"1": BTN_NETS[k], "4": "GND"}, hand=True, desc=k[3:] + " button (hand-solder)")

# ---------------------------------------------------------------- speaker
# Low-side N-MOSFET on GPIO20's PWM (the pin's reset pull-down keeps it off),
# 8 ohm speaker from VSYS through 2 x 10 ohm 1206 (<= ~150 mA, <= 0.23 W each
# even held on), Schottky flyback across the speaker.  The driver sits in the
# empty strip left of the battery, next to VSYS; the speaker's wire pads (J4)
# by the battery's bottom-left corner, next to the battery's (J3).
part("R24", "10R", (f"{KI}/Resistor_SMD.pretty", "R_1206_3216Metric"), "C17903", "B", 7.0, 11.4,
     pads={"1": "VSYS", "2": "SPK_R"})
part("R25", "10R", (f"{KI}/Resistor_SMD.pretty", "R_1206_3216Metric"), "C17903", "B", 7.0, 14.0,
     pads={"1": "SPK_R", "2": "SPK_P"})
sx, sy = L["SPK_PADS"]
part("Q2", "AO3400A", (f"{KI}/Package_TO_SOT_SMD.pretty", "SOT-23"), "C20917", "B", 5.5, 17.6, rot=90,
     pads={"1": "SPK_PWM", "2": "GND", "3": "SPK_N"}, desc="speaker driver")
R("R27", "100k", 4.6, 27.5, "SPK_PWM", "GND", rot=90)   # gate pull-down: Q2 stays off while the RP2354 boots
part("D6", "B5819W", (LC, "SOD-123_L2.7-W1.6-LS3.7-RD-1"), "C8598", "B", 9.5, 17.6,
     pads={"1": "SPK_P", "2": "SPK_N"}, rot=90, desc="speaker flyback")
part("J4", "SPK", (str(pathlib.Path(__file__).parent / "lib" / "handheld.pretty"), "WIRE_THT_2"), "", "B",
     sx, sy, rot=L["SPK_PADS_ROT"], hand=True, pads={"1": "SPK_P", "2": "SPK_N"},
     desc="speaker wire leads, through-hole (hand-solder): PUI AS02008MR-LW152-R, 8 ohm")

# ---------------------------------------------------------------- nets that need fat tracks
POWER_NETS = {"VBUS", "VBAT", "PP_MID", "VSYS", "3V3", "3V3_WIFI", "GND"}
