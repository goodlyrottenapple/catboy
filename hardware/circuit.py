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

LCSC_R = {"10k": "C25804", "5.1k": "C23186", "100k": "C25803", "2k": "C22975", "2.4k": "C22940", "4.7k": "C23162",
          "22R": "C23345"}
LCSC_C = {"100nF": "C14663", "1uF": "C15849", "4.7uF": "C19666", "10uF": "C19702", "22uF": "C45783",
          "22pF": "C1555", "1.5pF": "C1552"}           # 0402 C0G: 22pF basic, 1.5pF preferred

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
     pads={"1": "", "2": "GND", "3": "VBAT", "4": "VBUS", "5": "PROG"},
     desc="Li-ion charger, ~420 mA (R3 = 2.4k; JLC preferred part)")
R("R3", "2.4k", 22.6, 2.6, "PROG", "GND", rot=90)
C("C2", "4.7uF", 22.6, 6.6, "VBAT", rot=90)
part("D2", "B5819W", (LC, "SOD-123_L2.7-W1.6-LS3.7-RD-1"), "C8598", "B", 55.0, 29.0,
     pads={"2": "VBUS", "1": "VSYS"}, desc="power path: USB -> system")
part("Q1", "AO3401A", (f"{KI}/Package_TO_SOT_SMD.pretty", "SOT-23"), "C15127", "B", 55.0, 33.0, rot=90,
     pads={"1": "VBUS", "2": "VSYS", "3": "VBAT"}, desc="power path: battery -> system (off on USB)")
R("R5", "100k", 51.8, 31.0, "VBUS", "GND", rot=90)

# ---------------------------------------------------------------- 3.3 V
part("U3", "AP2112K-3.3", (LC, "SOT-25-5_L2.9-W1.6-P0.95-LS2.8-BL"), "C51118", "B", 75.8, 11.5, rot=90,
     pads={"1": "VSYS", "2": "GND", "3": "VSYS", "4": "", "5": "3V3"}, desc="3.3 V LDO, 600 mA")
C("C3", "10uF", 78.8, 11.5, "VSYS", rot=90)
C("C4", "10uF", 75.8, 15.2, "3V3")

# ---------------------------------------------------------------- ESP32-S3 (bare chip)
# ESP32-S3FH4R2: 4 MB flash + 2 MB quad PSRAM in package (GPIO26-32 are taken
# by them; VDD_SPI = 3.3 V from VDD3P3_RTC by default).  Support circuitry per
# Espressif's ESP32-S3 schematic checklist.
# GPIOs chosen to suit the geometry: display lines on the right column (it faces
# the FPC connector), buttons on the bottom row and lower-left column (they face
# the button area), VBUS sense on the left.  Debug is over the S3's USB-JTAG.
ESP = {"1": "RF_LNA", "2": "3V3_RF", "3": "3V3_RF", "4": "EN", "5": "BOOT", "6": "VBAT_SENSE",
       "7": "BTN_A", "9": "BTN_B", "10": "BTN_MENU", "13": "BTN_UP", "14": "BTN_LEFT",  # GPIO2,4,5,8,9
       "11": "BTN_RIGHT", "23": "BTN_DOWN",                                # GPIO6, GPIO17
       "19": "VBUS_SENSE",                                                 # GPIO14
       "43": "LCD_SCS", "44": "LCD_SI", "45": "LCD_SCLK",                  # GPIO38..40
       "49": "LCD_DISP", "50": "LCD_EXTCOMIN",                             # GPIO43, GPIO44 (U0TXD/RXD pins)
       "20": "3V3",
       "25": "USB_DN_MCU", "26": "USB_DP_MCU", "29": "VDD_SPI", "46": "3V3",
       "53": "XTAL_N", "54": "XTAL_P", "55": "3V3", "56": "3V3", "57": "GND"}
EX, EY = L["ESP_C"]
# On the back with pins 1-14 facing down, pin 1 (RF) is at the bottom-RIGHT
# corner, pins 15-28 (display, buttons, USB) face left towards the USB-C,
# 43-56 (crystal, VDDA, CPU supply, UART) face right, 29-42 (in-package
# flash/PSRAM, VDD_SPI) face up.  Pin positions with the chip at (58, 12.5):
#   bottom row y 15.9: pin 1 x 60.6 ... pin 14 x 55.4
#   left col  x 54.6:  pin 15 y 15.1 ... pin 28 y 9.9
#   right col x 61.4:  pin 43 y 9.9 ... pin 56 y 15.1
#   top row   y 9.1:   pin 29 x 55.4 ...
part("U6", "ESP32-S3FH4R2", (LC, "QFN-56_L7.0-W7.0-P0.40-BL-EP5.7"), "C3013940", "B", EX, EY,
     orient="qfn_pins1_14_bottom", pads=ESP,
     desc="ESP32-S3 bare chip (4 MB flash, 2 MB PSRAM in package)")
# RF supply (pins 2/3, bottom right): HF cap right under the pins, bulk + ferrite beyond
# a vertical 3V3_RF rail runs straight down from pins 2/3 at x = 60.2; the caps
# lie to its right with their supply pad on the rail, the ferrite closes the rail
C("C16", "100nF", 60.68, 18.0, "3V3_RF", rot=180, fp0402=True)
C("C15", "1uF", 60.975, 19.7, "3V3_RF", rot=180)
C("C14", "10uF", 60.975, 21.5, "3V3_RF", rot=180)
part("FB1", "GZ2012D101TF", L0805, "C1015", "B", 60.2, 24.3, rot=90, pads={"1": "3V3", "2": "3V3_RF"},
     desc="VDD3P3 RF supply filter (800 mA)")
# RF: pin 1 -> C11 (shunt) -> L2 (series) -> C12 (shunt) -> U.FL, one short line at
# y = 17.0 (pre-routed in gen_pcb); shunt caps stand with their RF pad on the line
C("C25", "1.5pF", 62.6, 17.48, "RF_LNA", rot=270)
part("L2", "2.4nH", L0402, "C97997", "B", 64.3, 17.0, rot=180, pads={"1": "RF_LNA", "2": "RF_ANT"},
     desc="RF matching (Espressif range 2.0-3.0 nH)")
C("C26", "1.5pF", 66.0, 17.48, "RF_ANT", rot=270)
part("J4", "U.FL", (LC, "IPEX-SMD_BWIPX-1-001E"), "C496552", "B", 68.3, 17.0, orient="ufl_signal_left",
     pads={"1": "RF_ANT", "2": "GND", "3": "GND"}, desc="2.4 GHz antenna (U.FL / IPEX MHF1)")
# right side: VDDA, crystal, CPU supply
C("C17", "100nF", 62.9, 15.9, "3V3", rot=180, fp0402=True)              # VDDA (55/56), pre-routed in gen_pcb
part("L3", "24nH", L0402, "C74301", "B", 63.9, 14.6, rot=180, pads={"1": "XTAL_P", "2": "XTAL_P_X"},
     desc="XTAL_P series inductor (Espressif initial value)")
part("Y1", "40MHz", (LC, "OSC-SMD_4P-L3.2-W2.5-BL_SIT8008BI"), "C9010", "B", 67.4, 12.5, rot=90,
     pads={"1": "XTAL_P_X", "3": "XTAL_N", "2": "GND", "4": "GND"}, desc="40 MHz crystal, CL 15 pF")
C("C23", "22pF", 65.6, 15.3, "XTAL_P_X", rot=90)
C("C24", "22pF", 67.4, 9.6, "XTAL_N")
C("C20", "100nF", 64.2, 11.5, "3V3", rot=180, fp0402=True)            # VDD3P3_CPU (46), pre-routed in gen_pcb
# top: VDD_SPI (pin 29)
C("C21", "1uF", 55.0, 7.1, "VDD_SPI", rot=90)
C("C22", "100nF", 56.7, 7.1, "VDD_SPI", rot=90)
# left: USB series resistors, RTC supply, reset / boot
R("R15", "22R", 52.2, 9.1, "USB_DP", "USB_DP_MCU")           # pin 26 leaves up-left
R("R16", "22R", 52.2, 10.7, "USB_DN", "USB_DN_MCU")          # pin 25 leaves left
C("C19", "100nF", 51.8, 13.9, "3V3")                          # VDD3P3_RTC (20)
R("R9", "10k", 67.8, 21.2, "EN", "3V3")
C("C10", "1uF", 67.8, 22.8, "EN")
R("R10", "10k", 67.8, 24.4, "BOOT", "3V3")
# 3V3 bulk near the regulator
C("C11", "22uF", 71.6, 9.6, "3V3", rot=90)
C("C12", "100nF", 71.6, 12.8, "3V3", rot=90)

# ---------------------------------------------------------------- side buttons (BOOT / RESET)
for ref, net, y in (("SW8", "BOOT", L["SIDE_BTN_Y"][0]), ("SW9", "EN", L["SIDE_BTN_Y"][1])):
    part(ref, "SKRTLAE010", (LC, "KEY-SMD_SKRTLAE010"), "C110293", "B", L["SIDE_BTN_PLUNGER_X"], y,
         orient="side_button_right", pads={"1": "GND", "3": "GND", "2": net},
         desc=("BOOT" if net == "BOOT" else "RESET") + " (side-push, right edge)")

# ---------------------------------------------------------------- display: 5 V boost + connector
part("U5", "ME2108A50", (LC, "SOT-23-3_L2.9-W1.3-P1.90-LS2.4-BR"), "C14839", "B", 72.0, 32.0,
     pads={"1": "GND", "2": "LX", "3": "5V"}, desc="5 V boost for the LCD (uA load)")
part("L1", "22uH", (LC, "IND-SMD_L3.0-W3.0_FNR30XXS"), "C167761", "B", 66.6, 32.0,
     pads={"1": "3V3", "2": "LX"})
part("D3", "SS14", (LC, "SMA_L4.2-W2.6-LS5.0-RD_1"), "C2480", "B", 72.0, 36.4,
     pads={"2": "LX", "1": "5V"})
C("C7", "10uF", 66.6, 35.8, "3V3")
C("C6", "10uF", 72.0, 39.8, "5V")
C("C8", "1uF", 76.6, 38.0, "5V", rot=90)
C("C9", "100nF", 78.6, 38.0, "5V", rot=90)
# FH34SRJ: pads 1..10 are assigned in gen_pcb.py by physical position, so the
# ribbon's pin 1 lands on the right pad after its U-turn through the slot.
LCD_PINS = ["LCD_SCLK", "LCD_SI", "LCD_SCS", "LCD_EXTCOMIN", "LCD_DISP",
            "5V", "5V", "5V", "GND", "GND"]    # display pins 1..10 (VDDA, VDD, EXTMODE = 5 V)
part("J2", "FH34SRJ-10S-0.5SH", (LC, "FFC-SMD_10P-P0.50_FH34SRJ-10S-0.5SH"), "C324723", "B",
     L["FPC_CONN_MOUTH_X"], L["FPC_CONN_Y"], orient="fpc_mouth_right",
     pads={"11": "GND", "12": "GND"}, desc="LS032B7DD02 FPC, mouth towards the slot")

# ---------------------------------------------------------------- battery + fuel gauge
part("J3", "BATT", (LC, "CONN-SMD_P2.00_S2B-PH-SM4-TB-LF-SN"), "C295747", "B",
     L["BATT_CONN"][0], L["BATT_CONN"][1], orient="jst_open_left",
     pads={"1": "VBAT", "2": "GND"}, desc="JST-PH battery: pin 1 = +  (CHECK YOUR PACK'S POLARITY)")
# battery voltage: 1/2 divider into GPIO1 (ADC1_CH0), ~21 uA standing drain
R("R6", "100k", 60.0, 39.0, "VBAT", "VBAT_SENSE", rot=90)
R("R7", "100k", 61.8, 39.0, "VBAT_SENSE", "GND", rot=90)
C("C5", "100nF", 63.6, 39.0, "VBAT_SENSE", rot=90)
R("R11", "100k", 65.4, 41.0, "VBUS", "VBUS_SENSE", rot=90)
R("R12", "100k", 65.4, 44.6, "VBUS_SENSE", "GND", rot=90)

# ---------------------------------------------------------------- front: buttons (hand-soldered)
BTN_NETS = {"SW_UP": "BTN_UP", "SW_DOWN": "BTN_DOWN", "SW_LEFT": "BTN_LEFT", "SW_RIGHT": "BTN_RIGHT",
            "SW_A": "BTN_A", "SW_B": "BTN_B", "SW_MENU": "BTN_MENU"}
for i, (k, (x, y)) in enumerate(L["SWITCHES"].items()):
    # diagonal pads 1 and 4 are always across the switch, whichever pairs are linked
    part(f"SW{i + 1}", "B3FS-1000P", (LC, "KEY-SMD_4P-L6.0-W6.3-P4.50-LS8.0"), "C271750", "F", x, y,
         pads={"1": BTN_NETS[k], "4": "GND"}, hand=True, desc=k[3:] + " button (hand-solder)")

# ---------------------------------------------------------------- nets that need fat tracks
POWER_NETS = {"VBUS", "VBAT", "VSYS", "3V3", "GND"}
