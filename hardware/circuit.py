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
TP = (f"{KI}/TestPoint.pretty", "TestPoint_Pad_D1.5mm")

LCSC_R = {"10k": "C25804", "5.1k": "C23186", "100k": "C25803", "2k": "C22975", "4.7k": "C23162"}
LCSC_C = {"100nF": "C14663", "1uF": "C15849", "4.7uF": "C19666", "10uF": "C19702", "22uF": "C45783"}

PARTS = []


def part(ref, value, fp, lcsc, side, x, y, pads, rot=0, orient=None, hand=False, desc=""):
    PARTS.append(dict(ref=ref, value=value, lib=fp[0], fp=fp[1], lcsc=lcsc, side=side,
                      x=round(x, 3), y=round(y, 3), rot=rot, orient=orient, pads=pads,
                      hand=hand, desc=desc))


def R(ref, value, x, y, a, b, rot=0, side="B"):
    part(ref, value, R0603, LCSC_R[value], side, x, y, {"1": a, "2": b}, rot)


def C(ref, value, x, y, a, b="GND", rot=0, side="B"):
    fp = C0805 if value == "22uF" else C0603
    part(ref, value, fp, LCSC_C[value], side, x, y, {"1": a, "2": b}, rot)


AX = L["AXIS_X"]

# ---------------------------------------------------------------- USB-C + ESD
part("J1", "USB-C", (LC, "USB-C_SMD-TYPE-C-31-M-12_1"), "C165948", "B", AX, 0, orient="usb_top",
     pads={"A1B12": "GND", "B1A12": "GND", "A4B9": "VBUS", "B4A9": "VBUS", "A5": "CC1", "B5": "CC2",
           "A6": "USB_DP", "B6": "USB_DP", "A7": "USB_DN", "B7": "USB_DN",
           "1": "GND", "2": "GND", "3": "GND", "4": "GND"},
     desc="USB-C receptacle, centred on the top edge")
R("R1", "5.1k", 37.6, 2.6, "CC1", "GND", rot=90)
R("R2", "5.1k", 49.8, 8.3, "CC2", "GND", rot=90)   # right of the USB-C, next to the CC2 escape via
part("U1", "USBLC6-2SC6", (LC, "SOT-23-6_L2.9-W1.6-P0.95-LS2.8-BL"), "C7519", "B", 33.0, 5.0, rot=90,
     pads={"1": "USB_DP", "6": "USB_DP", "3": "USB_DN", "4": "USB_DN", "2": "GND", "5": "VBUS"},
     desc="USB ESD protection")

# ---------------------------------------------------------------- charger + power path
C("C1", "4.7uF", 29.6, 2.6, "VBUS", rot=90)
part("U2", "MCP73831", (LC, "SOT-23-5_L3.0-W1.7-P0.95-LS2.8-BL"), "C424093", "B", 26.0, 5.0, rot=90,
     pads={"1": "", "2": "GND", "3": "VBAT", "4": "VBUS", "5": "PROG"},
     desc="Li-ion charger, 500 mA (R3 = 2k)")
R("R3", "2k", 22.6, 2.6, "PROG", "GND", rot=90)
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

# ---------------------------------------------------------------- ESP32-S3
ESP = {"1": "GND", "40": "GND", "41": "GND", "2": "3V3", "3": "EN",
       "4": "BTN_UP", "5": "BTN_DOWN", "6": "BTN_LEFT", "7": "BTN_RIGHT",
       "8": "BTN_A", "9": "BTN_B", "10": "BTN_MENU", "12": "LCD_DISP",
       "13": "USB_DN", "14": "USB_DP", "17": "LCD_EXTCOMIN", "18": "LCD_SCS",
       "19": "LCD_SI", "20": "LCD_SCLK", "21": "FG_ALRT", "22": "VBUS_SENSE",
       "27": "BOOT", "36": "UART_RX", "37": "UART_TX", "38": "I2C_SCL", "39": "I2C_SDA"}
part("U6", "ESP32-S3-WROOM-1-N16R8", (LC, "WIRELM-SMD_ESP32-S3-WROOM-1"), "C2913202", "B",
     L["ESP_C"][0], 0, orient="esp_antenna_top", pads=ESP,
     desc="ESP32-S3, 16 MB flash, 8 MB octal PSRAM (GPIO35-37 unavailable)")
C("C11", "22uF", 71.6, 9.6, "3V3", rot=90)
C("C12", "100nF", 71.6, 12.8, "3V3", rot=90)
R("R9", "10k", 71.6, 15.8, "EN", "3V3", rot=90)
C("C10", "1uF", 71.6, 18.8, "EN", rot=90)
R("R10", "10k", 71.6, 21.8, "BOOT", "3V3", rot=90)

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
part("U4", "MAX17048", (LC, "TDFN-8_L2.0-W2.0-P0.50-BL-EP1.2"), "C2682616", "B", 60.0, 41.0,
     pads={"1": "GND", "2": "VBAT", "3": "VBAT", "4": "GND", "5": "FG_ALRT", "6": "GND",
           "7": "I2C_SCL", "8": "I2C_SDA", "9": "GND"}, desc="fuel gauge (I2C 0x36)")
C("C5", "1uF", 60.0, 44.2, "VBAT")
R("R6", "4.7k", 56.0, 38.0, "I2C_SDA", "3V3", rot=90)
R("R7", "4.7k", 57.8, 38.0, "I2C_SCL", "3V3", rot=90)
R("R8", "10k", 63.6, 38.0, "FG_ALRT", "3V3", rot=90)
R("R11", "100k", 65.4, 41.0, "VBUS", "VBUS_SENSE", rot=90)
R("R12", "100k", 65.4, 44.6, "VBUS_SENSE", "GND", rot=90)

# ---------------------------------------------------------------- debug pads (left strip)
for i, (ref, net) in enumerate((("TP1", "UART_TX"), ("TP2", "UART_RX"), ("TP3", "GND"), ("TP4", "3V3"))):
    part(ref, net, TP, "", "B", 5.0, 20.0 + 3.0 * i, {"1": net}, hand=True, desc="debug pad")

# ---------------------------------------------------------------- front: buttons (hand-soldered)
BTN_NETS = {"SW_UP": "BTN_UP", "SW_DOWN": "BTN_DOWN", "SW_LEFT": "BTN_LEFT", "SW_RIGHT": "BTN_RIGHT",
            "SW_A": "BTN_A", "SW_B": "BTN_B", "SW_MENU": "BTN_MENU"}
for i, (k, (x, y)) in enumerate(L["SWITCHES"].items()):
    # diagonal pads 1 and 4 are always across the switch, whichever pairs are linked
    part(f"SW{i + 1}", "B3FS-1000P", (LC, "KEY-SMD_4P-L6.0-W6.3-P4.50-LS8.0"), "C271750", "F", x, y,
         pads={"1": BTN_NETS[k], "4": "GND"}, hand=True, desc=k[3:] + " button (hand-solder)")

# ---------------------------------------------------------------- nets that need fat tracks
POWER_NETS = {"VBUS", "VBAT", "VSYS", "3V3", "GND"}
