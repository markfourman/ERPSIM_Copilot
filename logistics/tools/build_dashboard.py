"""Build ERPsim_LogSust_TeamC_Dashboard.xlsx (Excel twin of the co-pilot, OData-fed, formula-driven)."""
from __future__ import annotations

import sys

import pandas as pd
from openpyxl import Workbook
from openpyxl.formatting.rule import CellIsRule, ColorScaleRule, DataBarRule, FormulaRule
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter as L
from openpyxl.workbook.defined_name import DefinedName
from openpyxl.worksheet.datavalidation import DataValidation

from xlcommon import (BOX, CENTER, DEC1, EUR0, EUR2, F_BASE, F_BIG, F_BOLD, F_HEAD, F_INPUT, F_LINK, F_SMALL, F_SUB,
                      F_WARN, FILL_GREY, FILL_HEAD, FILL_INPUT, FILL_TILE, FILL_WARN, FONT, PCT, TAX, UNITS, WRAP,
                      build_map, fonts_everywhere, header, inp, landing, note, put, section, setw, title)

from pathlib import Path
SRC = str(Path(__file__).resolve().parents[1] / "sample_data" / "demo_game_team_C.xlsx")
OUT = sys.argv[1] if len(sys.argv) > 1 else "ERPsim_LogSust_TeamC_Dashboard.xlsx"
DAYS = 80                       # Calc grid covers up to 8 rounds of 10 days
R0 = 4                          # Calc row of day 1
RN = R0 + DAYS - 1
PRODUCTS = [("T01", "Milk", 22.95, 24.10, 25.25, 950), ("T02", "Cream", 72.07, 75.67, 79.78, 300),
            ("T03", "Yoghurt", 25.85, 27.14, 28.43, 700), ("T04", "Cheese", 82.68, 86.81, 90.95, 350),
            ("T05", "Butter", 59.88, 62.87, 65.87, 400), ("T06", "Ice Cream", 43.15, 45.31, 47.47, 300)]
REG = [("N", "North", "03N", "N*"), ("S", "South", "03S", "S*"), ("W", "West", "03W", "W*")]
# Four-game prior: units/day one team sells in one region at the LIST price when stocked (docs/DEMAND_PLANNING.md)
PRIOR = {"T01": (221.9, 52.7, 76.0), "T02": (6.4, 12.5, 5.2), "T03": (90.7, 156.3, 29.5), "T04": (6.8, 5.3, 38.2),
         "T05": (23.8, 33.6, 9.3), "T06": (58.4, 14.1, 16.0)}
ORDER_SIZE = {"T01": 62, "T02": 22, "T03": 55, "T04": 19, "T05": 27, "T06": 34}
REHEARSALS = ("Source: four practice game exports, Nov 25 and 27 2026 (ERPsim Lab, 2026); analysis in "
              "docs/DEMAND_PLANNING.md.")
JOB_AID = "Source: ERPsim Logistics Sustainability Preset 3 Job Aid, p.2 (ERPsim Lab, 2023)."
DECK = "Source: 'Logistics Sustainability Game with Disruptions' deck, slides 7-22 (ERPsim Lab, 2026)."

wb = Workbook()
names = {}


def name(n, ref):
    wb.defined_names[n] = DefinedName(n, attr_text=ref)
    names[n] = ref


# ============================================================================ START HERE (filled at the end)
start = wb.active
start.title = "START HERE"

# ============================================================================ Inputs
I = wb.create_sheet("Inputs")
title(I, "Inputs: the only sheet you type on (blue text)",
      "Yellow = key settings to check before each game. Everything else in the workbook is formulas.")
setw(I, {"A": 48, "B": 13, "C": 13, "D": 13, "E": 13, "F": 13, "G": 13, "H": 16, "I": 16, "J": 13, "K": 13, "L": 13,
         "M": 13, "N": 13})
section(I, 4, "Team and game", 1, 6)
put(I, "A5", "Team letter")
inp(I, "B5", "C", key=True, note="Your team letter (Logistics: Team C). Material codes look like CC-T01 for team C.")
put(I, "A6", "Team code (material prefix)")
put(I, "B6", '=REPT(UPPER(B5),2)', font=F_BOLD)
put(I, "A7", "Rounds in this game")
inp(I, "B7", 5, key=True, note="Year-End Cup: 5 rounds (HEC email, Nov 2026).")
put(I, "A8", "Days per round")
inp(I, "B8", 10, note="Participant's Guide 2026-27, p.10: rounds of 10 virtual days.")
put(I, "A9", "Our company code (Company_Valuation, Carbon)")
inp(I, "B9", '=B5&"*"', note="Matches our company code during a Data Breach. Real codes look like C4 (practice Nov 25), "
                         "so 'letter*' matches them. Clear the cell to switch the filter off.")
name("TeamCode", "Inputs!$B$6"), name("Rounds", "Inputs!$B$7"), name("DPR", "Inputs!$B$8"), name("CompanyCode", "Inputs!$B$9")

section(I, 11, "Carbon tax by round (€ per kg CO2e)", 1, 6)
put(I, "A12", "Cup rule (handoff): €0.10 in round 1, then +€0.05 each round. The rehearsals used 0.10, 0.10, 0.15, 0.15, "
              "0.20. Check ZME12's Carbon Price box on day 1 and correct here.", font=F_SUB, align=WRAP)
I.row_dimensions[12].height = 30
I.merge_cells("A12:F12")
header(I, 13, ["Round", "Tax €/kg"])
for i, t in enumerate([0.10, 0.15, 0.20, 0.25, 0.30, 0.35, 0.40, 0.45]):
    put(I, (14 + i, 1), f"Round {i + 1}", border=True)
    inp(I, (14 + i, 2), t, TAX, key=i < 5)
put(I, "A22", "Override for the current round (blank = table)")
inp(I, "B22", None, TAX)

section(I, 24, "Products", 1, 11)
header(I, 25, ["Product", "Key", "V04 cost €", "V08 cost €", "Initial price €", "Initial stock", "Vendor we use",
               "Our price € (blank = auto)", "Demand/day override", "Material code", "Prior North /day at list",
               "Prior South /day at list", "Prior West /day at list", "Units per store order"])
for i, (k, n, c4, c8, p0, s0) in enumerate(PRODUCTS):
    r = 26 + i
    put(I, (r, 1), n, font=F_BOLD, border=True)
    put(I, (r, 2), k, border=True)
    inp(I, (r, 3), c4, EUR2)
    inp(I, (r, 4), c8, EUR2)
    inp(I, (r, 5), p0, EUR2)
    inp(I, (r, 6), s0, UNITS)
    inp(I, (r, 7), "V04", key=True)
    inp(I, (r, 8), None, EUR2)
    inp(I, (r, 9), None, UNITS)
    put(I, (r, 10), f'=TeamCode&"-"&B{r}', border=True)
    for j, v in enumerate(PRIOR[k]):
        inp(I, (r, 11 + j), v, DEC1)
    inp(I, (r, 14), ORDER_SIZE[k], UNITS)
note(I, "C25", JOB_AID)
note(I, "K25", "Units per day ONE team sells in ONE region at the LIST price when it has stock there (censoring-corrected "
               "fit of both rehearsals, the cautious game-2 level). Our own in-stock days take over within ~3 days. " + REHEARSALS)
note(I, "N25", "Median units in one store order line (both rehearsals). Every Pull target is at least one order.")
note(I, "H25", "Leave blank: the workbook reads the price list (Current_Pricing_Conditions) or your last sales price.")
note(I, "I25", "Leave blank: demand comes from in-stock sales days. Type a number to override (units/day, all regions).")
dv = DataValidation(type="list", formula1='"V04,V08"', allow_blank=False)
I.add_data_validation(dv)
dv.add("G26:G31")

section(I, 33, "Suppliers", 1, 6)
header(I, 34, ["", "V04", "V08"])
sup = [("€ per PO (delivery fee)", 1000, 600, EUR0), ("kg CO2e per PO trip", 100, 400, UNITS),
       ("kg CO2e per unit bought", 1.2, 0.8, "0.0"), ("Lead time used for planning (days, slow end)", 2, 4, "0"),
       ("Payment terms (days)", 5, 10, "0")]
for i, (lab, a, b, f) in enumerate(sup):
    put(I, (35 + i, 1), lab, border=True)
    inp(I, (35 + i, 2), a, f)
    inp(I, (35 + i, 3), b, f)
note(I, "A35", JOB_AID + " Lead times: V04 1-2 days, V08 1-4 days; +1 day to reach a region (guide p.19).")

section(I, 41, "Logistics", 1, 6)
logi = [("€ per transfer (one region, one truck)", 100, EUR0), ("kg CO2e per transfer", 50, UNITS),
        ("€ per sales order from the main warehouse", 350, EUR0), ("kg CO2e per main-warehouse sales order", 300, UNITS),
        ("kg CO2e per regional sales order", 75, UNITS), ("Free storage (units, all locations)", 4000, UNITS),
        ("€ per day per extra 1,000 units", 300, EUR0), ("kg CO2e per day per extra 1,000 units", 500, UNITS),
        ("Energy kg CO2e per day (500 every 5 days)", 100, UNITS), ("Other overhead kg CO2e per day", 100, UNITS)]
for i, (lab, v, f) in enumerate(logi):
    put(I, (42 + i, 1), lab, border=True)
    inp(I, (42 + i, 2), v, f)
note(I, "A42", JOB_AID + " Storage is for all 4 locations together (guide p.18-19).")
(TR_FEE, TR_KG, CEN_FEE, CEN_KG, REG_KG, FREE, OV_FEE, OV_KG, EN_KG, OT_KG) = [f"Inputs!$B${42 + i}" for i in range(10)]
name("FreeStore", FREE)

section(I, 53, "Planning settings", 1, 6)
plan = [("Order (PO) every … days (one full PO for all products)", 4, "0"), ("Truck to regions every … days (ZMB1B scheduling)", 2, "0"),
        ("Transit main → region (days)", 1, "0"), ("Safety days of cover", 1, "0.0"),
        ("Demand window: look back … days (days with stock in the region)", 8, "0"),
        ("Units per sales order until data shows it", 70, "0"), ("Largest price move (old % rule, unused)", 0.05, PCT),
        ("Smallest price move (old % rule, unused)", 0.02, PCT), ("Overstock: more than … days of cover", 6, "0.0"),
        ("Low cover: fewer than … days", 1.5, "0.0"), ("Price floor margin over true cost", 0.0, PCT)]
for i, (lab, v, f) in enumerate(plan):
    put(I, (54 + i, 1), lab, border=True)
    inp(I, (54 + i, 2), v, f, key=i in (0, 1))
put(I, "A65", "Units per sales order (ZVC2: Quantity ÷ Orders); blank = auto", border=True)
inp(I, "B65", None, "0.0", note="Carbon (75 kg) is charged per sales ORDER. Excel can only count order LINES (one product "
                                "per line), which understates units per order. Check ZVC2 at practice: total Quantity ÷ "
                                "total Orders for a day, and type it here.")
name("UPOTyped", "Inputs!$B$65")
put(I, "A66", "Minimum margin over cost (never suggest a lower price)", border=True)
inp(I, "B66", 0.05, PCT, note="Practice Nov 25: Cheese was sold under its real cost. The sheet never suggests a price "
                              "under cost x (1 + this), and flags THIN below it.")
name("MinMargin", "Inputs!$B$66")
for n_, i in (("CycleDays", 0), ("IntervalSet", 1), ("Transit", 2), ("Safety", 3), ("Win", 4), ("UPODefault", 5),
              ("MaxStep", 6), ("MinStep", 7), ("OverDays", 8), ("LowCover", 9), ("FloorMargin", 10)):
    name(n_, f"Inputs!$B${54 + i}")

section(I, 66, "Disruptions rolled so far (they STACK): change these the minute one is announced", 1, 6)
header(I, 67, ["Disruption", "Count / setting", "Effect", "Effect 2", "Effect 3"])
dis = [("Cold Spell events (auto: from the product rows)", "=ROUNDUP(SUM(B69:B72)/2,0)", "+5 kg/unit", "-300 kg overstock",
        "-25 kg/day energy"),
       ("  Cold Spell on Milk (times hit)", 0, "", "", ""), ("  Cold Spell on Cream", 0, "", "", ""),
       ("  Cold Spell on Yoghurt", 0, "", "", ""), ("  Cold Spell on Butter", 0, "", "", ""),
       ("Carbon Decree (times)", 0, "+€0.20/kg tax", "-50 kg/day energy", ""),
       ("Supplier Disruption on V04 (times)", 0, "+2.5 kg/unit", "+200 kg/PO", ""),
       ("Supplier Disruption on V08 (times)", 0, "+2.5 kg/unit", "+200 kg/PO", ""),
       ("Hub Gridlock (times)", 0, "central +300 kg/order", "transfers +100 kg", "POs +100 kg"),
       ("System Glitch: reports locked (number)", 0, "€5,000 each to unlock", "", ""),
       ("Data Breach active?", "No", "OData shows all teams", "", ""),
       ("Flash Flood warehouse (None / 03 / 03N / 03S / 03W)", "None", "all stock there lost", "", ""),
       ("AI Innovation (ZRPA) available?", "No", "", "", "")]
for i, (lab, v, e1, e2, e3) in enumerate(dis):
    r = 68 + i
    put(I, (r, 1), lab, border=True)
    if isinstance(v, str) and v.startswith("="):
        put(I, (r, 2), v, font=F_BOLD, border=True)
    else:
        inp(I, (r, 2), v, key=True)
    for j, e in enumerate((e1, e2, e3)):
        put(I, (r, 3 + j), e, font=F_SMALL, border=True)
note(I, "A67", DECK)
dv2 = DataValidation(type="list", formula1='"Yes,No"')
dv3 = DataValidation(type="list", formula1='"None,03,03N,03S,03W"')
I.add_data_validation(dv2), I.add_data_validation(dv3)
dv2.add("B78"), dv2.add("B80"), dv3.add("B79")
name("ColdEvents", "Inputs!$B$68"), name("Decree", "Inputs!$B$73"), name("SD04", "Inputs!$B$74"), name("SD08", "Inputs!$B$75")
name("Hub", "Inputs!$B$76"), name("Glitch", "Inputs!$B$77"), name("BreachSet", "Inputs!$B$78"), name("FloodLoc", "Inputs!$B$79")
COLD_ROW = {"T01": "Inputs!$B$69", "T02": "Inputs!$B$70", "T03": "Inputs!$B$72", "T05": "Inputs!$B$71"}
COLD_ROW = {"T01": "Inputs!$B$69", "T02": "Inputs!$B$70", "T03": "Inputs!$B$71", "T05": "Inputs!$B$72"}
section(I, 83, "Strategy (from four practice games, Nov 25 and 27: docs/DEMAND_PLANNING.md)", 1, 6)
strat = [("Margin per unit over full cost, € (SAME on every product)", 6.0, EUR2, "TargetMargin",
          "Customers react to the euro gap (~16% fewer units per €1, every product, all four games), so the best margin is "
          "the same euros on all: 1 / 0.17 ≈ €5.90. When storage binds, every price goes up by the same euros. " + REHEARSALS),
         ("Units lost per €1 above list (sensitivity)", 0.17, "0.000", "EurSens",
          "e^-0.17 = 16% fewer units per €1 (four games, -0.16 to -0.18 in each). Rivals' prices barely matter: a rival €10 "
          "cheaper costs us ~10-14% of units, so don't follow fire-sellers."),
         ("Lowest margin we ever suggest, € over full cost", 2.0, EUR2, "MinMarginEur", "THIN below this."),
         ("Largest price move at once, €", 2.0, EUR2, "MaxStepEur", "≈ -27% units. Smaller moves are easier to read."),
         ("Smallest gap to the target worth a VK32 entry, €", 0.5, EUR2, "MinStepEur", None),
         ("More than … € off target: go straight to the target", 4.0, EUR2, "FarEur", None),
         ("Hold a new price for … days before judging it", 2, "0", "HoldDays",
          "Nov 25: changing every day after sell-outs caused stop-start sales."),
         ("Pull target safety days (target = demand × (interval + 1 + this))", 3.0, "0.0", "RegSafety",
          "Store orders are lumpy (20-60 units). Simulation: ~6 days of each region's demand at 2-day trucks is best."),
         ("MD61 safety days (target = demand × (cycle + lead + 1 + this), trimmed to 4,000)", 2.5, "0.0", "MainSafety", None),
         ("Direct sales from 03: Min Qty", 100, "0", "MinQty",
          "Simulation: Min Qty 100 ≈ same profit as OFF with ~3 points better fill rate; Min Qty 0 lost €5-10k."),
         ("Rehearsal prior counts as … days of our own data", 3.0, "0.0", "PriorStr", None),
         ("Price gaps count up to ± … € from list (beyond it, sales flatten)", 10.0, EUR2, "GapCap",
          "Rehearsals: even >€7 above the market still sold ~22% of the at-market volume, so conversions stop at ±€10.")]
for i, (lab, v, f, nm, nt) in enumerate(strat):
    r = 84 + i
    put(I, (r, 1), lab, border=True)
    inp(I, (r, 2), v, f, key=i in (0, 7), note=nt)
    name(nm, f"Inputs!$B${r}")
I.freeze_panes = "A4"

# ============================================================================ Map + landing sheets
demo = {n: pd.read_excel(SRC, sheet_name=n, dtype={"STORAGE_LOCATION": str})
        for n in ("Sales", "Inventory", "Company_Valuation", "Purchase_Orders", "Stock_Transfers",
                  "Current_Pricing_Conditions", "Carbon_Emissions", "Market")}
spec = [
    ("Sales", "day", "Game day 1-50 (SIM_ELAPSED_STEPS)", ["SIM_ELAPSED_STEPS"], "S_DAY"),
    ("Sales", "material", "Material code, e.g. EE-T01", ["MATERIAL_NUMBER", "MATERIAL", "Material"], "S_MAT"),
    ("Sales", "area", "Customer region (NO/SO/WE or North/...)", ["AREA", "REGION", "Area"], "S_AREA"),
    ("Sales", "location", "Shipped from (03, 03N, 03S, 03W)", ["STORAGE_LOCATION", "LOCATION", "Location"], "S_LOC"),
    ("Sales", "quantity", "Units sold", ["QUANTITY", "QUANTITY_DELIVERED", "Quantity"], "S_QTY"),
    ("Sales", "value", "Revenue (qty x price)", ["NET_VALUE", "VALUE", "Net Value"], "S_VAL"),
    ("Sales", "cost", "Cost of goods sold", ["COST", "COGS", "Cost"], "S_COST"),
    ("Inventory", "day", "Game day", ["SIM_ELAPSED_STEPS"], "I_DAY"),
    ("Inventory", "material", "Material code", ["MATERIAL_NUMBER", "MATERIAL", "Material"], "I_MAT"),
    ("Inventory", "location", "Storage location", ["STORAGE_LOCATION", "LOCATION", "Location"], "I_LOC"),
    ("Inventory", "stock", "Stock at the start of the day", ["INVENTORY_OPENING_BALANCE", "STOCK", "INVENTORY", "Stock"], "I_STOCK"),
    ("Company_Valuation", "day", "Game day", ["SIM_ELAPSED_STEPS"], "C_DAY"),
    ("Company_Valuation", "valuation", "Company valuation (the score)", ["COMPANY_VALUATION"], "C_VAL"),
    ("Company_Valuation", "profit", "Cumulative profit", ["PROFIT", "NET_INCOME"], "C_PROFIT"),
    ("Company_Valuation", "cash", "Bank cash account", ["BANK_CASH_ACCOUNT", "CASH"], "C_CASH"),
    ("Company_Valuation", "receivable", "Money customers owe us", ["ACCOUNTS_RECEIVABLE"], "C_REC"),
    ("Company_Valuation", "payable", "Money we owe suppliers", ["ACCOUNTS_PAYABLE"], "C_PAY"),
    ("Company_Valuation", "rating", "Credit rating", ["CREDIT_RATING"], "C_RATING"),
    ("Company_Valuation", "risk", "Company risk rate %", ["COMPANY_RISK_RATE_PCT"], "C_RISK"),
    ("Company_Valuation", "company", "Company code (matters in a Data Breach)", ["COMPANY_CODE", "COMPANY", "COMPANYCODE"], "C_COMP"),
    ("Purchase_Orders", "day", "Day the PO was created", ["SIM_ELAPSED_STEPS"], "P_DAY"),
    ("Purchase_Orders", "material", "Material code", ["MATERIAL_NUMBER", "MATERIAL", "Material"], "P_MAT"),
    ("Purchase_Orders", "vendor", "V04 or V08", ["VENDOR", "SUPPLIER", "Vendor"], "P_VENDOR"),
    ("Purchase_Orders", "quantity", "Units ordered", ["QUANTITY", "ORDER_QUANTITY", "Quantity"], "P_QTY"),
    ("Purchase_Orders", "status", "Unconfirmed / Expected / Delivered", ["STATUS", "ORDER_STATUS", "Status"], "P_STATUS"),
    ("Stock_Transfers", "day", "Day the truck left", ["SIM_ELAPSED_STEPS"], "T_DAY"),
    ("Stock_Transfers", "material", "Material code", ["MATERIAL_NUMBER", "MATERIAL"], "T_MAT"),
    ("Stock_Transfers", "location", "Destination (03N/03S/03W)", ["RECEIVING_STORAGE_LOCATION", "TO_STORAGE_LOCATION",
                                                                  "STORAGE_LOCATION"], "T_LOC"),
    ("Stock_Transfers", "quantity", "Units moved", ["QUANTITY"], "T_QTY"),
    ("Current_Pricing_Conditions", "day", "Day the price took effect (only on history feeds; optional)", ["SIM_ELAPSED_STEPS"], "PC_DAY", True),
    ("Current_Pricing_Conditions", "material", "Material code", ["MATERIAL_NUMBER", "MATERIAL"], "PC_MAT"),
    ("Current_Pricing_Conditions", "price", "Price on the list (channel 16)", ["PRICE", "AMOUNT", "CONDITION_VALUE"], "PC_PRICE"),
    ("Carbon_Emissions", "day", "Game day (this table says SIM_ELAPSED_STEP)", ["SIM_ELAPSED_STEP", "SIM_ELAPSED_STEPS"], "CE_DAY"),
    ("Carbon_Emissions", "kg", "kg CO2e", ["TOTAL_CO2E_EMISSIONS", "TOTAL_CO2_EMISSIONS", "CO2E_KG", "CO2E", "CARBON_KG", "EMISSIONS"], "CE_KG"),
    ("Carbon_Emissions", "company", "Company code", ["COMPANY_CODE", "COMPANY"], "CE_COMP"),
    ("Market", "week", "Week number (5-day period)", ["SIM_PERIOD", "PERIOD"], "M_PER"),
    ("Market", "product", "Product name (all teams together)", ["MATERIAL_DESCRIPTION", "DESCRIPTION"], "M_DESC"),
    ("Market", "quantity", "Units sold by all teams", ["QUANTITY"], "M_QTY"),
    ("Market", "value", "Revenue of all teams", ["NET_VALUE", "VALUE"], "M_VAL"),
]
# ============================================================================ Calc (one row per game day)
C = wb.create_sheet("Calc")
C.sheet_properties.tabColor = "98A2B3"
put(C, "A1", "Last day")
put(C, "B1", "=IF(MAX(IFERROR(MAX(S_DAY),0),IFERROR(MAX(C_DAY),0))>0,MAX(IFERROR(MAX(S_DAY),0),IFERROR(MAX(C_DAY),0)),"
             "IFERROR(MAX(I_DAY),0))", font=F_BOLD)   # Inventory runs one day ahead in the real feed
put(C, "C1", "Round")
put(C, "D1", "=IF(B1=0,0,INT((B1-1)/DPR)+1)", font=F_BOLD)
put(C, "E1", "Day in round")
put(C, "F1", "=IF(B1=0,0,B1-(D1-1)*DPR)", font=F_BOLD)
put(C, "G1", "Breach?")
put(C, "H1", '=IFERROR(COUNTA(S_MAT)-1>COUNTIF(S_MAT,TeamCode&"-*"),FALSE)', font=F_BOLD)
put(C, "I1", "Demo data?")
put(C, "J1", '=ISNUMBER(MATCH("DATA_SOURCE",Sales!$1:$1,0))', font=F_BOLD)
put(C, "K1", "Helper grid: one row per game day. No typing here.", font=F_SUB)
put(C, "K1", "Valuation day")
put(C, "L1", "=IFERROR(MAX(C_DAY),LastDay)", font=F_BOLD)   # Inventory is tagged one day ahead (guide p.4)
name("CVDay", "Calc!$L$1")
name("LastDay", "Calc!$B$1"), name("RoundNow", "Calc!$D$1"), name("DayInRound", "Calc!$F$1")
name("IsBreach", "Calc!$H$1"), name("IsDemo", "Calc!$J$1")
METRICS = ["units", "value", "cost", "price", "uN", "uS", "uW", "oN", "oS", "oW", "sN", "sS", "sW", "fN", "fS", "fW",
           "open", "instock"]
BW = len(METRICS)


def ccol(pi, m):
    return 3 + pi * BW + METRICS.index(m)


G0 = 3 + 6 * BW
GLOB = ["trN", "trS", "trW", "trucks", "moved", "lines", "lines_reg", "lines_cen", "co2", "val", "profit", "cash",
        "units_all", "po04", "po08", "buy04", "buy08", "open_all", "rev_all", "gp_all"]


def gcol(m):
    return G0 + GLOB.index(m)


def crange(col):
    return f"Calc!${L(col)}${R0}:${L(col)}${RN}"


DAYR = f"Calc!$A${R0}:$A${RN}"
put(C, (3, 1), "Day", font=F_HEAD, fill=FILL_HEAD)
put(C, (3, 2), "In game", font=F_HEAD, fill=FILL_HEAD)
for pi, (k, n, *_r) in enumerate(PRODUCTS):
    for m in METRICS:
        put(C, (3, ccol(pi, m)), f"{n} {m}", font=F_HEAD, fill=FILL_HEAD)
    put(C, (2, ccol(pi, "units")), n, font=F_BOLD)
for m in GLOB:
    put(C, (3, gcol(m)), m, font=F_HEAD, fill=FILL_HEAD)
put(C, (2, G0), "Whole company", font=F_BOLD)

for d in range(1, DAYS + 1):
    r = R0 + d - 1
    C.cell(r, 1, d)
    C.cell(r, 2, f"=IF(A{r}<=LastDay,1,0)")
    g = lambda expr: f"=IF($B{r}=0,0,IFERROR({expr},0))"
    for pi, (k, n, *_r) in enumerate(PRODUCTS):
        mat = f"Inputs!$J${26 + pi}"
        cl = lambda m: f"{L(ccol(pi, m))}{r}"
        C.cell(r, ccol(pi, "units"), g(f"SUMIFS(S_QTY,S_MAT,{mat},S_DAY,$A{r})"))
        C.cell(r, ccol(pi, "value"), g(f"SUMIFS(S_VAL,S_MAT,{mat},S_DAY,$A{r})"))
        C.cell(r, ccol(pi, "cost"), g(f"SUMIFS(S_COST,S_MAT,{mat},S_DAY,$A{r})"))
        C.cell(r, ccol(pi, "price"), f"=IF({cl('units')}>0,{cl('value')}/{cl('units')},0)")
        for rk, rn, loc, wild in REG:
            C.cell(r, ccol(pi, "u" + rk), g(f'SUMIFS(S_QTY,S_MAT,{mat},S_DAY,$A{r},S_AREA,"{wild}")'))
            C.cell(r, ccol(pi, "o" + rk), g(f'SUMIFS(I_STOCK,I_MAT,{mat},I_DAY,$A{r},I_LOC,"{loc}")'))
            C.cell(r, ccol(pi, "s" + rk), g(f'SUMIFS(S_QTY,S_MAT,{mat},S_DAY,$A{r},S_LOC,"{loc}")'))
            o, s_, u = cl("o" + rk), cl("s" + rk), cl("u" + rk)
            C.cell(r, ccol(pi, "f" + rk), f"=IF($B{r}=0,0,IF(AND(OR({o}<=0,{s_}>={o}-0.5),{u}<={s_}+0.5),1,0))")
        C.cell(r, ccol(pi, "open"), g(f"SUMIFS(I_STOCK,I_MAT,{mat},I_DAY,$A{r})"))
        C.cell(r, ccol(pi, "instock"), f"=IF($B{r}=0,0,IF({cl('fN')}+{cl('fS')}+{cl('fW')}=0,1,0))")
    tm = 'TeamCode&"-*"'
    for rk, rn, loc, wild in REG:
        C.cell(r, gcol("tr" + rk), f'=IF($B{r}=0,0,IF(IFERROR(SUMIFS(T_QTY,T_MAT,{tm},T_DAY,$A{r},T_LOC,"{loc}"),0)>0,1,0))')
    C.cell(r, gcol("trucks"), f"={L(gcol('trN'))}{r}+{L(gcol('trS'))}{r}+{L(gcol('trW'))}{r}")
    C.cell(r, gcol("moved"), g(f"SUMIFS(T_QTY,T_MAT,{tm},T_DAY,$A{r})"))
    C.cell(r, gcol("lines"), g(f"COUNTIFS(S_MAT,{tm},S_DAY,$A{r})"))
    C.cell(r, gcol("lines_reg"), g(f'COUNTIFS(S_MAT,{tm},S_DAY,$A{r},S_LOC,"03?")'))
    C.cell(r, gcol("lines_cen"), f"={L(gcol('lines'))}{r}-{L(gcol('lines_reg'))}{r}")
    comp = lambda f, extra="": (f'IF(CompanyCode="",{f}(C_X,C_DAY,$A{r}),{f}(C_X,C_DAY,$A{r},C_COMP,CompanyCode))')
    C.cell(r, gcol("co2"), g(f'IF(CompanyCode="",SUMIFS(CE_KG,CE_DAY,$A{r}),SUMIFS(CE_KG,CE_DAY,$A{r},CE_COMP,CompanyCode))'))
    for m, nm in (("val", "C_VAL"), ("profit", "C_PROFIT"), ("cash", "C_CASH")):
        C.cell(r, gcol(m), g(comp("AVERAGEIFS").replace("C_X", nm)))
    C.cell(r, gcol("units_all"), "=" + "+".join(f"{L(ccol(pi, 'units'))}{r}" for pi in range(6)))
    for v in ("04", "08"):
        C.cell(r, gcol("po" + v), f'=IF($B{r}=0,0,IF(IFERROR(COUNTIFS(P_MAT,{tm},P_DAY,$A{r},P_VENDOR,"V{v}"),0)>0,1,0))')
        C.cell(r, gcol("buy" + v), g(f'SUMIFS(P_QTY,P_MAT,{tm},P_DAY,$A{r},P_VENDOR,"V{v}")'))
    C.cell(r, gcol("open_all"), "=" + "+".join(f"{L(ccol(pi, 'open'))}{r}" for pi in range(6)))
    C.cell(r, gcol("rev_all"), "=" + "+".join(f"{L(ccol(pi, 'value'))}{r}" for pi in range(6)))
    C.cell(r, gcol("gp_all"), "=" + "+".join(f"({L(ccol(pi, 'value'))}{r}-{L(ccol(pi, 'cost'))}{r})" for pi in range(6)))
for c in range(1, G0 + len(GLOB)):
    C.column_dimensions[L(c)].width = 9
C.freeze_panes = "C4"


def at_last(col):
    """Value of a Calc column on the last game day."""
    return f"IF(LastDay=0,0,INDEX({crange(col)},LastDay))"


def window(col, days="Win", where_ok=None):
    """Sum over the last `days` game days (optionally only where a flag column = 0)."""
    cond = f"({DAYR}>LastDay-{days})*({DAYR}<=LastDay)"
    if where_ok:
        cond += f"*(1-{crange(where_ok)})"
    return f"SUMPRODUCT({cond}*{crange(col)})", f"SUMPRODUCT({cond})"


# ============================================================================ Transfers (demand + pull targets)
T = wb.create_sheet("Transfers")
title(T, "Transfers: ZMB1B pull targets and regional demand", "Demand = rehearsal prior blended with our in-stock days "
      "(a sold-out day shows our stock, not what customers wanted), adjusted to the TARGET price (customers react to euros).")
setw(T, {"A": 26, "B": 13, "C": 13, "D": 13, "E": 13, "F": 15, "G": 15, "H": 44, "J": 11, "K": 11, "L": 11, "M": 11,
         "N": 11, "O": 11, "P": 11, "Q": 11, "R": 11, "S": 11, "T": 11, "U": 11, "V": 11, "W": 11, "X": 11, "Y": 11})
put(T, "A4", "Truck every (days)")
put(T, "B4", "=IntervalSet+IF(OR(Hub>0,Decree>0),1,0)", "0", F_BOLD, border=True)
note(T, "B4", "Your setting, +1 day while Hub Gridlock or a Carbon Decree is active (fewer trucks, higher targets).")
put(T, "C4", "Targets cover (days)")
put(T, "D4", "=B4+Transit+RegSafety", "0.0", F_BOLD, border=True)
put(T, "E4", "Next truck leaves day")
put(T, "F4", "=IF(LastDay<2,2,LastDay+MOD(B4-MOD(LastDay-2,B4),B4))", "0", F_BOLD, border=True)
name("Interval", "Transfers!$B$4"), name("TargetDays", "Transfers!$D$4"), name("NextTruck", "Transfers!$F$4")
for c_ in ("A4", "C4", "E4"):
    T[c_].alignment = Alignment(wrap_text=True, vertical="center")
T.row_dimensions[4].height = 30

section(T, 6, "ZMB1B → Planning mode: Pull → Scheduling: the interval above → type these targets (every product, every region)", 1, 8)
header(T, 7, ["Product", "North target", "South target", "West target", "Total", "Main warehouse now", "", "How"])
section(T, 16, "Demand per day at the target price (prior + in-stock days; override from Inputs)", 1, 8)
header(T, 17, ["Product", "North /day", "South /day", "West /day", "Total /day", "Based on", "Override?", ""])
section(T, 25, "Stock in each region now, and days it lasts", 1, 8)
header(T, 26, ["Product", "North stock", "South stock", "West stock", "North days", "South days", "West days", "Flag"])
header(T, 7, ["Raw N", "Raw S", "Raw W", "Days N", "Days S", "Days W", "Miss N", "Miss S", "Miss W",
              "Now N", "Now S", "Now W", "Our recent €", "At list N", "At list S", "At list W"], c1=10)
put(T, "G4", "Market level vs rehearsals")
put(T, "H4", "=MAX(0.3,MIN(3,(3*AVERAGE(Inputs!$K$26:$M$31)+SUMPRODUCT($M$8:$O$13,$W$8:$Y$13))/"
             "(3*AVERAGE(Inputs!$K$26:$M$31)+SUMPRODUCT($M$8:$O$13,Inputs!$K$26:$M$31))))", "0.00", F_BOLD, border=True)
note(T, "H4", "Learned from ALL products at once: above 1 = customers here buy more than in the Nov 25 rehearsals.")
name("Level", "Transfers!$H$4")
put(T, "J6", "Helper: raw in-stock average, in-stock days, missing flags, demand at today's price", font=F_SMALL)
for pi, (k, n, *_r) in enumerate(PRODUCTS):
    r_t, r_d, r_s, ir, er = 8 + pi, 18 + pi, 27 + pi, 26 + pi, 27 + pi
    pnow, plist = f"Economics!$O${er}", f"Inputs!$E${ir}"
    vs, us = window(ccol(pi, "value")), window(ccol(pi, "units"))
    put(T, (r_t, 22), f"=IFERROR(IF({us[0]}>0,{vs[0]}/{us[0]},{pnow}),{pnow})", EUR2)
    for j, (rk, rn, loc, wild) in enumerate(REG):
        ucol, fcol, ocol = ccol(pi, "u" + rk), ccol(pi, "f" + rk), ccol(pi, "o" + rk)
        s_ok, n_ok = window(ucol, where_ok=fcol)
        scol = ccol(pi, "s" + rk)
        wcond = f"({DAYR}>LastDay-Win)*({DAYR}<=LastDay)*({crange(ocol)}>0)*({crange(scol)}>={crange(ocol)}-0.5)"
        s_cen, n_cen = f"SUMPRODUCT({wcond}*{crange(ucol)})", f"SUMPRODUCT({wcond})"
        raw_c, days_c, miss_c, now_c, list_c = (L(10 + j), L(13 + j), L(16 + j), L(19 + j), L(23 + j))
        put(T, (r_t, 10 + j), f"=IF({days_c}{r_t}>0,({s_ok}+1.3*{s_cen})/{days_c}{r_t},0)", DEC1)
        put(T, (r_t, 13 + j), f"={n_ok}+{n_cen}", "0")
        put(T, (r_t, 23 + j), f"={raw_c}{r_t}*EXP(EurSens*MAX(-GapCap,MIN(GapCap,$V{r_t}-{plist})))", DEC1)
        oi = lambda back: f"IF(LastDay>{back},INDEX({crange(ocol)},LastDay-{back}),0)"
        put(T, (r_t, 16 + j), f'=IF(AND(LastDay>=3,{oi(0)}<=0,{oi(1)}<=0,{oi(2)}<=0),1,0)', "0")
        prior = f"Inputs!${L(11 + j)}${ir}"
        clip = lambda x: f"MAX(-GapCap,MIN(GapCap,{x}))"
        put(T, (r_t, 19 + j), f"=(PriorStr*Level*{prior}*EXP(-EurSens*{clip(f'{pnow}-{plist}')})+{days_c}{r_t}*{raw_c}{r_t}*"
                              f"EXP(-EurSens*({clip(f'{pnow}-{plist}')}-{clip(f'$V{r_t}-{plist}')})))/(PriorStr+{days_c}{r_t})", DEC1)
        share = f"IF(SUM($S{r_t}:$U{r_t})>0,{now_c}{r_t}/SUM($S{r_t}:$U{r_t}),1/3)"
        put(T, (r_d, 2 + j), f'=IF(Inputs!$I${ir}<>"",Inputs!$I${ir}*{share},{now_c}{r_t}*EXP(-EurSens*('
                             f'{clip(f"Economics!$W${er}-{plist}")}-{clip(f"{pnow}-{plist}")})))', DEC1, border=True)
        put(T, (r_t, 2 + j), f"=MAX(Inputs!$N${ir},ROUNDUP({L(2 + j)}{r_d}*TargetDays/10,0)*10)", UNITS, F_BOLD,
            fill=FILL_TILE, border=True)
        stock = f"MAX(0,{at_last(ccol(pi, 'o' + rk))}-{at_last(ccol(pi, 's' + rk))})"
        put(T, (r_s, 2 + j), f"={stock}", UNITS, border=True)
        put(T, (r_s, 5 + j), f'=IF({L(2 + j)}{r_d}>0,{L(2 + j)}{r_s}/{L(2 + j)}{r_d},"")', DEC1, border=True)
    for row in (r_t, r_d, r_s):
        put(T, (row, 1), n, font=F_BOLD, border=True)
    put(T, (r_t, 5), f"=SUM(B{r_t}:D{r_t})", UNITS, border=True)
    put(T, (r_t, 6), f"=MAX(0,{at_last(ccol(pi, 'open'))}-{at_last(ccol(pi, 'oN'))}-{at_last(ccol(pi, 'oS'))}-"
                     f"{at_last(ccol(pi, 'oW'))}-({at_last(ccol(pi, 'units'))}-{at_last(ccol(pi, 'sN'))}-"
                     f"{at_last(ccol(pi, 'sS'))}-{at_last(ccol(pi, 'sW'))}))", UNITS, border=True)
    put(T, (r_d, 5), f"=SUM(B{r_d}:D{r_d})", DEC1, F_BOLD, border=True)
    put(T, (r_d, 6), f'=IF(SUM(M{r_t}:O{r_t})=0,"rehearsal prior",IF(SUM(M{r_t}:O{r_t})<6,"mostly prior","our sales + prior"))',
        border=True)
    put(T, (r_d, 7), f'=IF(Inputs!$I${ir}<>"","yes","")', border=True)
    wait = "(NextTruck-LastDay+Transit)"
    miss = (f'IF(P{r_t}=1,"North ","")&IF(Q{r_t}=1,"South ","")&IF(R{r_t}=1,"West ","")')
    put(T, (r_s, 8), f'=IF(SUM(P{r_t}:R{r_t})>0,"Not stocked in "&TRIM({miss})&": add a Pull target (not a price problem)",'
                     f'IF(LastDay<=1,"",IF(OR(IFERROR(AND(B{r_d}>0,B{r_s}/B{r_d}<{wait}),FALSE),'
                     f'IFERROR(AND(C{r_d}>0,C{r_s}/C{r_d}<{wait}),FALSE),IFERROR(AND(D{r_d}>0,D{r_s}/D{r_d}<{wait}),FALSE)),'
                     f'"Runs out before the next truck: raise its target","OK")))', border=True)
put(T, (14, 1), "Total", font=F_BOLD)
for c in range(2, 7):
    put(T, (14, c), f"=SUM({L(c)}8:{L(c)}13)", UNITS, F_BOLD)
put(T, (24, 1), "Total", font=F_BOLD)
for c in range(2, 6):
    put(T, (24, c), f"=SUM({L(c)}18:{L(c)}23)", DEC1, F_BOLD)
put(T, "H8", "Pull = the truck tops each region up to its target. Target = that region's demand/day at the target price × "
             "the cover days above (≥ one store order). Set once; retype only when a number moves by more than ~20%.",
    align=WRAP)
put(T, "H10", '="Total targets "&TEXT(E14,"#,##0")&" + main warehouse "&TEXT(F14,"#,##0")&" units (free storage "&'
              'TEXT(FreeStore,"#,##0")&" for all locations)."', align=WRAP)
put(T, "H12", "Rehearsals: Milk and Ice Cream sell most in North; Yoghurt, Cream, Butter in South; Cheese in West.",
    font=F_SMALL, align=WRAP)
T.merge_cells("H8:H9"), T.merge_cells("H10:H11"), T.merge_cells("H12:H13")
T.conditional_formatting.add("H27:H32", CellIsRule(operator="notEqual", formula=['"OK"'], fill=FILL_WARN))
T.conditional_formatting.add("B18:D23", ColorScaleRule(start_type="min", start_color="FFFFFF", end_type="max",
                                                       end_color="7FB8A4"))
name("DemandTot", "Transfers!$E$18:$E$23")
name("DemandNow", "Transfers!$S$8:$U$13")

section(T, 34, "Sales from the main warehouse (ZMB1B → Direct Sales → Sales from SLoc 03 + Min Qty)", 1, 8)
header(T, 35, ["Product", "Margin €/unit at target", "Break-even units per central order", "", "", "", "", "Why"])
put(T, "H36", "Regions always sell first; the main warehouse only fills what a region lacks, and only orders of at "
              "least Min Qty (guide p.27). A central order costs €350 + 300 kg CO2e. Simulation: Min Qty 100 is a safety "
              "net that roughly pays for itself; Min Qty 0 lost €5-10k.", align=WRAP)
T.merge_cells("H36:H41")
for pi, (k, n, *_r) in enumerate(PRODUCTS):
    r = 36 + pi
    put(T, (r, 1), n, font=F_BOLD, border=True)
    put(T, (r, 2), f"=Economics!W{27 + pi}-Economics!N{27 + pi}", EUR2, F_LINK, border=True)
    put(T, (r, 3), f'=IF(B{r}>0,CentralCost/B{r},"never")', UNITS, border=True)
put(T, "A43", "Our typical units per sales order")
put(T, "B43", "=UnitsOrder", DEC1, F_LINK, border=True)
put(T, "A44", "Advice", font=F_BOLD)
put(T, "B44", '=IF(OR(Hub>0,Decree>0),"OFF (Hub Gridlock / Carbon Decree make each central order much dearer)",'
              '"ON, Min Qty = "&MAX(MinQty,ROUNDUP(1.6*CentralCost/TargetMargin/10,0)*10))', font=F_BOLD)
section(T, 46, "Truck cost per day for 3 regions (fee + carbon)", 1, 8)
for i, iv in enumerate((1, 2, 3, 4)):
    put(T, (47 + i, 1), f"Every {iv} day(s)")
    put(T, (47 + i, 2), f"=3*TruckCost/{iv}", EUR0, border=True)
put(T, "C47", "Trucks were only ~5% of carbon on Nov 25; trucking every 4+ days lost €2-10k in the simulation (stock in one "
              "region can't move to another).", font=F_SMALL, align=WRAP)
T.merge_cells("C47:H50")

# ============================================================================ Economics
E = wb.create_sheet("Economics")
title(E, "Economics: true cost per unit, target prices, supplier choice",
      "All-in cost = supplier price + kg CO2e × tax. True cost adds each unit's share of PO, truck and order costs. "
      "TARGET = true cost + the same euros on every product (Inputs row 84).")
setw(E, {"A": 34, "B": 14})
for c in range(3, 23):
    E.column_dimensions[L(c)].width = 12
section(E, 4, "In force now (after every disruption entered on Inputs)", 1, 6)
eco_rows = [
    ("Current day", "=LastDay", "0"),
    ("Current round", "=MAX(1,RoundNow)", "0"),
    ("Base tax this round €/kg", '=IF(Inputs!B22<>"",Inputs!B22,INDEX(Inputs!$B$14:$B$21,MIN(8,B6)))', TAX),
    ("Tax now incl. Carbon Decree €/kg", "=B7+0.2*Decree", TAX),
    ("kg per PO trip V04", "=Inputs!B36+200*SD04+100*Hub", UNITS),
    ("kg per PO trip V08", "=Inputs!C36+200*SD08+100*Hub", UNITS),
    ("€ per PO V04 incl. carbon", "=Inputs!B35+B9*B8", EUR0),
    ("€ per PO V08 incl. carbon", "=Inputs!C35+B10*B8", EUR0),
    ("kg per truck", f"={TR_KG}+100*Hub", UNITS),
    ("€ per truck incl. carbon", f"={TR_FEE}+B13*B8", EUR2),
    ("kg per main-warehouse order", f"={CEN_KG}+300*Hub", UNITS),
    ("€ per main-warehouse order incl. carbon", f"={CEN_FEE}+B15*B8", EUR2),
    ("€ carbon per regional order", f"={REG_KG}*B8", EUR2),
    ("Overstock kg per 1,000 units per day", f"=MAX(0,{OV_KG}-300*ColdEvents)", UNITS),
    ("Energy kg per day", f"=MAX(0,{EN_KG}-25*ColdEvents-50*Decree)", UNITS),
    ("Units per PO (expected)", "=MAX(200,SUM(DemandNow)*CycleDays)", UNITS),
    ("Units per truck (from our transfers)", None, UNITS),
    ("Units per sales order (from our sales)", None, DEC1),
    ("Company risk % (from the feed, else 3%)", None, '0.00'),
    ("€ of final valuation per €1 of profit", "=8/Rounds/((7+B23)/100)", '"€"0.0'),
]
for i, (lab, f, fmt) in enumerate(eco_rows):
    r = 5 + i
    put(E, (r, 1), lab, border=True)
    if f:
        put(E, (r, 2), f, fmt, F_BOLD, border=True)
mv, mvn = window(gcol("moved"), "10")
tk, _ = window(gcol("trucks"), "10")
put(E, "B21", f"=IF({tk}>0,{mv}/{tk},MAX(30,SUM(DemandNow)/3*Interval))", UNITS, F_BOLD, border=True)
un, _ = window(gcol("units_all"), "5")
ln, _ = window(gcol("lines"), "5")
put(E, "B22", f'=IF(UPOTyped<>"",UPOTyped,IF({ln}>=10,{un}/{ln},UPODefault))', DEC1, F_BOLD, border=True)
put(E, "A25", "Orders per order line (1 = counting lines)", border=True)
put(E, "B25", f'=IF(AND(UPOTyped<>"",{ln}>0),MIN(1,({un}/{ln})/UPOTyped),1)', "0.00", F_BOLD, border=True)
name("OrdersPerLine", "Economics!$B$25")
put(E, "B23", "=IFERROR(IF(CompanyCode=\"\",AVERAGEIFS(C_RISK,C_DAY,CVDay),AVERAGEIFS(C_RISK,C_DAY,CVDay,C_COMP,"
              "CompanyCode)),3)", "0.00", F_BOLD, border=True)
note(E, "A24", "Valuation = (profit ÷ rounds played × 8) ÷ (market risk 7% + company risk). Preset 3 guide slide 20.")
note(E, "A22", "Counts order lines (one line = one product on an order), so it may understate units per order "
               "slightly: that makes the floor a little cautious.")
for n_, ref in (("TaxNow", "Economics!$B$8"), ("PO04", "Economics!$B$11"), ("PO08", "Economics!$B$12"),
                ("TruckCost", "Economics!$B$14"), ("CentralCost", "Economics!$B$16"), ("RegOrderTax", "Economics!$B$17"),
                ("OverKg", "Economics!$B$18"), ("EnergyKg", "Economics!$B$19"), ("UnitsPO", "Economics!$B$20"),
                ("UnitsTruck", "Economics!$B$21"), ("UnitsOrder", "Economics!$B$22"), ("ValPerEuro", "Economics!$B$24")):
    name(n_, ref)

header(E, 26, ["Product", "kg/unit V04", "kg/unit V08", "All-in V04 €", "All-in V08 €", "Cheaper per unit",
               "V08 cheaper above tax €/kg", "Vendor we use", "Supplier price €", "Product carbon €", "PO share €",
               "Truck share €", "Order share €", "TRUE COST = FLOOR €", "Price now €", "Price source", "Margin €",
               "Margin %", "Carbon tax as % of margin", "Cold Spell would add €/unit", "Game cost/unit (10 days)",
               "Target base € (cost + margin)", "TARGET PRICE €"])
for pi, (k, n, *_r) in enumerate(PRODUCTS):
    r, ir = 27 + pi, 26 + pi
    cold = COLD_ROW.get(k)
    put(E, (r, 1), n, font=F_BOLD, border=True)
    put(E, (r, 2), f"=Inputs!$B$37+2.5*SD04" + (f"+5*{cold}" if cold else ""), "0.0", border=True)
    put(E, (r, 3), f"=Inputs!$C$37+2.5*SD08" + (f"+5*{cold}" if cold else ""), "0.0", border=True)
    put(E, (r, 4), f"=Inputs!C{ir}+B{r}*TaxNow", EUR2, border=True)
    put(E, (r, 5), f"=Inputs!D{ir}+C{r}*TaxNow", EUR2, border=True)
    put(E, (r, 6), f'=IF(D{r}<=E{r},"V04","V08")', border=True)
    put(E, (r, 7), f'=IF(B{r}>C{r},(Inputs!D{ir}-Inputs!C{ir})/(B{r}-C{r}),"never")', TAX, border=True)
    put(E, (r, 8), f"=Inputs!G{ir}", font=F_LINK, border=True)
    put(E, (r, 9), f'=IF(H{r}="V08",Inputs!D{ir},Inputs!C{ir})', EUR2, border=True)
    put(E, (r, 10), f'=IF(H{r}="V08",C{r},B{r})*TaxNow', EUR2, border=True)
    put(E, (r, 11), f'=IF(H{r}="V08",PO08,PO04)/UnitsPO', EUR2, border=True)
    put(E, (r, 12), "=TruckCost/UnitsTruck", EUR2, border=True)
    put(E, (r, 13), "=RegOrderTax/UnitsOrder", EUR2, border=True)
    mat_ = f"Inputs!$J${ir}"
    q10 = f'SUMIFS(S_QTY,S_MAT,{mat_},S_DAY,">"&LastDay-10,S_DAY,"<="&LastDay)'
    put(E, (r, 21), f'=IFERROR(IF({q10}>=10,SUMIFS(S_COST,S_MAT,{mat_},S_DAY,">"&LastDay-10,S_DAY,"<="&LastDay)/{q10},""),"")',
        EUR2, border=True)
    put(E, (r, 14), f'=ROUND(MAX(SUM(I{r}:M{r}),IF(ISNUMBER(U{r}),U{r}+J{r}+L{r}+M{r},0))*(1+FloorMargin),2)', EUR2,
        F_BOLD, fill=FILL_TILE, border=True)
    lastp = window(ccol(pi, "value"), "3")[0], window(ccol(pi, "units"), "3")[0]
    plist = (f"_xlfn.MAXIFS(PC_DAY,PC_MAT,Inputs!$J${ir})")
    put(E, (r, 15), f'=IF(Inputs!H{ir}<>"",Inputs!H{ir},IFERROR(AVERAGEIFS(PC_PRICE,PC_MAT,Inputs!$J${ir},PC_DAY,'
                    f'{plist}),IFERROR(AVERAGEIFS(PC_PRICE,PC_MAT,Inputs!$J${ir}),IF({lastp[1]}>0,{lastp[0]}/{lastp[1]},'
                    f'Inputs!E{ir}))))', EUR2, F_BOLD, border=True)
    put(E, (r, 16), f'=IF(Inputs!H{ir}<>"","typed",IF(ISNUMBER(AVERAGEIFS(PC_PRICE,PC_MAT,Inputs!$J${ir})),"price list",'
                    f'IF({lastp[1]}>0,"last sales","initial")))', border=True)
    put(E, (r, 17), f"=O{r}-N{r}", EUR2, border=True)
    put(E, (r, 18), f"=IF(O{r}>0,Q{r}/O{r},0)", PCT, border=True)
    put(E, (r, 19), f'=IF(Q{r}>0,J{r}/Q{r},"")', PCT, border=True)
    put(E, (r, 20), "=5*TaxNow" if cold else '="never hit"', EUR2, border=True)
    put(E, (r, 22), f"=ROUND(N{r}+TargetMargin,2)", EUR2, border=True)
    put(E, (r, 23), f"=ROUND(V{r}+CapAdj,2)", EUR2, F_BOLD, fill=FILL_TILE, border=True)
E.conditional_formatting.add("Q27:Q32", CellIsRule(operator="lessThan", formula=["0"], fill=PatternFill("solid", fgColor="FEE4E2")))
note(E, "N26", "Never price below this: each unit would lose money (end-of-game stock is valued at cost, guide p.10).")

section(E, 34, "Supplier plan for the next PO (one PO per vendor used: ME59N)", 1, 8)
header(E, 35, ["Option", "Cycle cost €", "", "Note"])
units_rng = "Buying!$M$5:$M$10"
opts = [("All V04", f"=SUMPRODUCT({units_rng},$D$27:$D$32)+IF(SUM({units_rng})>0,PO04,0)"),
        ("All V08", f"=SUMPRODUCT({units_rng},$E$27:$E$32)+IF(SUM({units_rng})>0,PO08,0)"),
        ("Split: each product at its cheaper vendor",
         f'=SUMPRODUCT({units_rng},($F$27:$F$32="V04")*$D$27:$D$32+($F$27:$F$32="V08")*$E$27:$E$32)'
         f'+IF(SUMPRODUCT({units_rng},--($F$27:$F$32="V04"))>0,PO04,0)+IF(SUMPRODUCT({units_rng},--($F$27:$F$32="V08"))>0,PO08,0)')]
for i, (lab, f) in enumerate(opts):
    put(E, (36 + i, 1), lab, border=True)
    put(E, (36 + i, 2), f, EUR0, border=True)
put(E, "A40", "Cheapest for this order", font=F_BOLD)
put(E, "B40", '=INDEX(A36:A38,MATCH(MIN(B36:B38),B36:B38,0))', font=F_BOLD)
put(E, "A41", "Saving vs all V04")
put(E, "B41", "=B36-MIN(B36:B38)", EUR0)
put(E, "D36", "Each vendor used = one more PO fee and delivery trip. Split only when the per-unit saving beats it.",
    align=WRAP)
E.merge_cells("D36:H38")
section(E, 42, "Does 4,000 units of space keep up with demand at the targets?", 1, 8)
dem_base = "+".join(f"SUM(Transfers!$S${8 + pi}:$U${8 + pi})*EXP(-EurSens*(MAX(-GapCap,MIN(GapCap,V{27 + pi}-Inputs!$E${26 + pi}))"
                    f"-MAX(-GapCap,MIN(GapCap,O{27 + pi}-Inputs!$E${26 + pi}))))" for pi in range(6))
cap_rows = [("Demand at the base targets (units/day, all products)", f"={dem_base}", UNITS),
            ("Most units/day 4,000 units of space can keep stocked (≈ 0.95 × 4,000 ÷ (PO cycle + 3))",
             "=0.95*FreeStore/(CycleDays+3)", UNITS),
            ("Capacity raise € (the same on every product)", "=IF(B43>B44,MIN(4,LN(B43/B44)/EurSens),0)", EUR2)]
for i, (lab, f, fmt) in enumerate(cap_rows):
    put(E, (43 + i, 1), lab, border=True, align=WRAP)
    put(E, (43 + i, 2), f, fmt, F_BOLD, border=True)
    E.row_dimensions[43 + i].height = 28
name("CapAdj", "Economics!$B$45"), name("SustDay", "Economics!$B$44"), name("DemBase", "Economics!$B$43")
note(E, "A45", "If customers want more than the space can keep stocked, raise EVERY product by the same euros until it fits "
               "(each unit takes the same space, and customers react to euros).")
E.freeze_panes = "B5"

# ============================================================================ Buying
B = wb.create_sheet("Buying")
title(B, "Buying: MD61 targets and the next PO", "MRP orders target − (stock + on order). Enter: MD61 (2nd column) → "
      "MD01 (Enter ×3, Continue) → ZME12 if vendors changed → ME59N Execute.")
setw(B, {"A": 20, "B": 9, "C": 9, "D": 11, "E": 11, "F": 11, "G": 10, "H": 11, "I": 13, "J": 11, "K": 13, "L": 11,
         "M": 12, "N": 13, "P": 16, "Q": 8})
header(B, 4, ["Product", "Vendor", "Lead days", "Demand /day at target", "Stock now", "On order", "Cover days", "Horizon days",
              "Target before trim", "Order before trim", "Order now?", "Margin €/unit at target", "Order after trim",
              "MD61 TO TYPE"])
put(B, "P4", "Days left in game", font=F_BOLD)
put(B, "Q4", "=MAX(0,Rounds*DPR-LastDay)", "0", F_BOLD)
put(B, "P5", "Last PO day", font=F_BOLD)
put(B, "Q5", f'=MAX(_xlfn.MAXIFS({DAYR},{crange(gcol("po04"))},1),_xlfn.MAXIFS({DAYR},{crange(gcol("po08"))},1))', "0", F_BOLD)
put(B, "P6", "Next PO day", font=F_BOLD)
put(B, "Q6", "=IF(Q5=0,1,Q5+CycleDays)", "0", F_BOLD)
put(B, "P7", "Days a PO went to V08 (keep 0)", font=F_BOLD)
put(B, "Q7", f'=SUM({crange(gcol("po08"))})', "0", F_BOLD)
put(B, "P8", "Skip a PO smaller than (units)", font=F_BOLD)
inp(B, "Q8", 600, "0", note="Games 3-4: small extra POs (€1,000 + 100 kg each). A PO day that would order less is skipped.")
name("LastPO", "Buying!$Q$5"), name("NextPO", "Buying!$Q$6"), name("V08Days", "Buying!$Q$7"), name("MinPO", "Buying!$Q$8")
B.conditional_formatting.add("Q7", CellIsRule(operator="greaterThan", formula=["0"], fill=PatternFill("solid", fgColor="FEE4E2"),
                                              font=Font(name=FONT, bold=True, color="B42318")))
for pi, (k, n, *_r) in enumerate(PRODUCTS):
    r, ir = 5 + pi, 26 + pi
    put(B, (r, 1), n, font=F_BOLD, border=True)
    put(B, (r, 2), f"=Inputs!G{ir}", font=F_LINK, border=True)
    put(B, (r, 3), f'=IF(B{r}="V08",Inputs!$C$38,Inputs!$B$38)', "0", border=True)
    put(B, (r, 4), f"=Transfers!E{18 + pi}", DEC1, F_LINK, border=True)
    put(B, (r, 5), f"=MAX(0,{at_last(ccol(pi, 'open'))}-{at_last(ccol(pi, 'units'))})", UNITS, border=True)
    put(B, (r, 6), f'=IFERROR(SUMIFS(P_QTY,P_MAT,Inputs!$J${ir},P_STATUS,"<>Delivered"),0)', UNITS, border=True)
    put(B, (r, 7), f'=IF(D{r}>0,(E{r}+F{r})/D{r},"")', DEC1, border=True)
    put(B, (r, 8), f"=IF($Q$4<=CycleDays+C{r}+Transit,MAX(0,$Q$4+1),CycleDays+C{r}+Transit+MainSafety)", "0.0", border=True)
    put(B, (r, 9), f"=ROUNDUP(D{r}*H{r},0)", UNITS, F_BOLD, fill=FILL_TILE, border=True)
    put(B, (r, 10), f"=MAX(0,I{r}-E{r}-F{r})", UNITS, F_BOLD, border=True)
    put(B, (r, 11), f'=IF(IFERROR(AND(D{r}>0,J{r}>0,(E{r}+F{r})/D{r}<=C{r}+Transit),FALSE),"YES","")', border=True)
    put(B, (r, 12), f"=Economics!W{27 + pi}-Economics!N{27 + pi}", EUR2, F_LINK, border=True)
    put(B, (r, 13), f"=ROUNDDOWN(J{r}*KeepShare,0)", UNITS, border=True)
    put(B, (r, 14), f"=I{r}-(J{r}-M{r})", UNITS, F_BOLD, fill=FILL_TILE, border=True)
put(B, "A11", "Total", font=F_BOLD)
for c in "DEFIJMN":
    put(B, f"{c}11", f"=SUM({c}5:{c}10)", UNITS, F_BOLD)
B.conditional_formatting.add("K5:K10", CellIsRule(operator="equal", formula=['"YES"'], fill=PatternFill("solid", fgColor="FEE4E2"),
                                                  font=Font(name=FONT, bold=True, color="B42318")))
rows_b = [("Peak stock right after delivery (≈)", "=SUMPRODUCT((E5:E10+F5:F10+J5:J10-D5:D10*C5:C10>0)*(E5:E10+F5:F10+J5:J10-D5:D10*C5:C10))", UNITS),
          ("Free storage (all locations)", "=FreeStore", UNITS),
          ("Over the free space by", "=MAX(0,B13-B14)", UNITS),
          ("Share of each order kept (trimmed evenly to fit 4,000)", None, None),
          ("PO value € (goods only, after trim)", '=SUMPRODUCT(M5:M10,(B5:B10="V08")*Inputs!D26:D31+(B5:B10<>"V08")*Inputs!C26:C31)', EUR0),
          ("Cash now €", f"={at_last(gcol('cash'))}", EUR0),
          ("Cash after bills €",
           "=B18+ABS(IFERROR(IF(CompanyCode=\"\",AVERAGEIFS(C_REC,C_DAY,CVDay),AVERAGEIFS(C_REC,C_DAY,CVDay,C_COMP,CompanyCode)),0))"
           "-ABS(IFERROR(IF(CompanyCode=\"\",AVERAGEIFS(C_PAY,C_DAY,CVDay),AVERAGEIFS(C_PAY,C_DAY,CVDay,C_COMP,CompanyCode)),0))", EUR0),
          ("Cash after this PO is paid €", "=B19-B17", EUR0),
          ("Order today?", '=IF(LastDay>Rounds*DPR-5,"No more POs: goods ordered now can\'t reach the shelves in time",'
                           'IF(AND(LastPO>0,LastDay-LastPO<2),"Wait: PO placed on day "&LastPO&" (the feed can lag SAP; no '
                           'second PO for 2 days)",IF(SUM(J5:J10)<MinPO,"Not needed: stock covers the cycle. Next check: day "&MAX('
                           'LastDay+1,NextPO),IF(LastDay>=NextPO,"YES: PO day, one full order for all products, vendor V04",'
                           'IF(COUNTIF(K5:K10,"YES")>0,"YES: bring the next PO forward (one full order, all products)",'
                           '"Not today. Next PO day: "&NextPO)))))', None),
          ("Cheapest vendor plan", "=Economics!B40", None),
          ("Peak stock after delivery, after the trim (≈)", "=SUMPRODUCT((E5:E10+F5:F10+M5:M10-D5:D10*C5:C10>0)*(E5:E10+F5:F10+M5:M10-D5:D10*C5:C10))", UNITS)]
for i, (lab, f, fmt) in enumerate(rows_b):
    r = 13 + i
    put(B, (r, 1), lab, border=True)
    B.merge_cells(start_row=r, start_column=1, end_row=r, end_column=3)
    if f:
        put(B, (r, 4), f, fmt, F_BOLD, border=True)
        B.merge_cells(start_row=r, start_column=4, end_row=r, end_column=6)
for r in range(13, 23):
    pass
B["D16"] = "=IF(AND(D15>0,J11>0),MAX(0,1-D15/J11),1)"
B["D16"].font = F_BOLD
B["D16"].number_format = PCT
name("KeepShare", "Buying!$D$16")
# fix references after merges: values live in column D
for r, f in ((15, "=MAX(0,D13-D14)"), (20, "=D19-D17"),
             (19, "=D18+ABS(IFERROR(IF(CompanyCode=\"\",AVERAGEIFS(C_REC,C_DAY,CVDay),AVERAGEIFS(C_REC,C_DAY,CVDay,C_COMP,CompanyCode)),0))"
                  "-ABS(IFERROR(IF(CompanyCode=\"\",AVERAGEIFS(C_PAY,C_DAY,CVDay),AVERAGEIFS(C_PAY,C_DAY,CVDay,C_COMP,CompanyCode)),0))")):
    B[f"D{r}"] = f
put(B, "A25", "MD61: type the MD61 TO TYPE column (target = demand at the target price × (PO cycle + lead + 1 + safety "
              "days), trimmed by the same share for every product so the peak stays under 4,000). End of game: order only "
              "what can still sell, plus about 2 days (guide p.10). Extra stock is valued at cost, but its PO fee and "
              "carbon are wasted.", font=F_SUB, align=WRAP)
B.merge_cells("A25:N27")
B.conditional_formatting.add("D20", CellIsRule(operator="lessThan", formula=["0"], fill=PatternFill("solid", fgColor="FEE4E2")))
B.conditional_formatting.add("D15", CellIsRule(operator="greaterThan", formula=["0"], fill=FILL_WARN))

# ============================================================================ Prices
P = wb.create_sheet("Prices")
title(P, "Prices: what to type in VK32 (channel 16), and the price lab",
      "TARGET = full cost + the SAME euros on every product (customers react to euros, ~14% fewer units per €1). Moves of "
      "at most €2, hold 2 days after a change. Sold out = ship/order more, not a price rise. One price list for all regions.")
setw(P, {"A": 26, "B": 11, "C": 11, "D": 10, "E": 11, "F": 12, "G": 12, "H": 10, "I": 12, "J": 10, "K": 12, "L": 11,
         "M": 11, "R": 13, "S": 10})
header(P, 4, ["Product", "Price now €", "Full cost €", "Target €", "Demand /day now", "Profit /day now €",
              "Regions sold out (2 days)", "Cover days", "Price moved lately?", "Signal", "Type in VK32 €", "Why", "", "", "",
              "", "", "Rivals' avg € (last week)", "Stuck regions"])
P.merge_cells("L4:Q4")
for pi, (k, n, *_r) in enumerate(PRODUCTS):
    r, er = 5 + pi, 27 + pi
    put(P, (r, 1), n, font=F_BOLD, border=True)
    put(P, (r, 2), f"=Economics!O{er}", EUR2, F_LINK, border=True)
    put(P, (r, 3), f"=Economics!N{er}", EUR2, F_LINK, border=True)
    put(P, (r, 4), f"=Economics!W{er}", EUR2, F_LINK, border=True)
    put(P, (r, 5), f"=SUM(Transfers!S{8 + pi}:U{8 + pi})", DEC1, F_LINK, border=True)
    put(P, (r, 6), f"=E{r}*(B{r}-C{r})", EUR0, border=True)
    outs = "+".join(f"(IF(LastDay>=1,INDEX({crange(ccol(pi, 'f' + rk))},LastDay),0)+IF(LastDay>=2,INDEX({crange(ccol(pi, 'f' + rk))},LastDay-1),0)>0)"
                    for rk, *_x in REG)
    put(P, (r, 7), f"={outs}", "0", border=True)
    put(P, (r, 8), f"=Buying!G{5 + pi}", DEC1, F_LINK, border=True)
    pc = ccol(pi, "price")
    uc = ccol(pi, "units")
    mx = f"_xlfn.MAXIFS({crange(pc)},{DAYR},\">\"&LastDay-HoldDays,{crange(uc)},\">0\")"
    mn = f"_xlfn.MINIFS({crange(pc)},{DAYR},\">\"&LastDay-HoldDays-1,{crange(uc)},\">0\")"
    put(P, (r, 9), f'=IF(IFERROR(ABS({mx}-{mn}),0)>0.25,"yes","no")', border=True)
    stuck = "+".join(
        f"IF(AND(LastDay>=2,INDEX({crange(ccol(pi, 'o' + rk))},LastDay)>0,INDEX({crange(ccol(pi, 'o' + rk))},LastDay-1)>0,"
        f"INDEX({crange(ccol(pi, 's' + rk))},LastDay)=0,INDEX({crange(ccol(pi, 's' + rk))},LastDay-1)=0),1,0)" for rk, *_x in REG)
    put(P, (r, 19), f"=IFERROR({stuck},0)", "0", border=True)
    sig = (f'=IF(LastDay<=1,"SET",IF(B{r}<C{r},"FLOOR",IF(B{r}<C{r}+MinMarginEur-0.005,"THIN",'
           f'IF(LastDay>=Rounds*DPR-1,"HOLD",IF(AND(I{r}="yes",ABS(D{r}-B{r})<=FarEur),"HOLD",'
           f'IF(AND(G{r}>=2,N(H{r})<1.5,Buying!F{5 + pi}=0,B{r}<D{r}+2),"STRETCH",'
           f'IF(AND(S{r}>0,B{r}>D{r}+MinStepEur),"LOWER",'
           f'IF(ABS(D{r}-B{r})>=MinStepEur,IF(D{r}>B{r},"RAISE","LOWER"),"HOLD"))))))))')
    put(P, (r, 10), sig, font=F_BOLD, border=True)
    raw = (f'IF(OR(J{r}="FLOOR",J{r}="THIN"),MAX(D{r},C{r}+MinMarginEur),IF(J{r}="SET",D{r},IF(J{r}="STRETCH",MIN(D{r}+2,B{r}+1),'
           f'IF(OR(J{r}="RAISE",J{r}="LOWER"),IF(ABS(D{r}-B{r})>FarEur,D{r},B{r}+MAX(-MaxStepEur,MIN(MaxStepEur,D{r}-B{r}))),B{r}))))')
    put(P, (r, 11), f'=ROUND(IF(AND(J{r}<>"FLOOR",J{r}<>"THIN",{raw}<C{r}+MinMarginEur),MAX(B{r},C{r}+MinMarginEur),{raw}),2)',
        EUR2, F_BOLD, fill=FILL_TILE, border=True)
    put(P, (r, 12), f'=IF(J{r}="SET","Day 1: start at the target (full cost + €"&TEXT(TargetMargin,"0.00")&").",'
                    f'IF(J{r}="FLOOR","BELOW COST: every unit loses €"&TEXT(C{r}-B{r},"0.00")&". Go to the target.",'
                    f'IF(J{r}="THIN","Thin: only €"&TEXT(B{r}-C{r},"0.00")&" over cost. Go to the target; never cut it.",'
                    f'IF(J{r}="STRETCH","Sold out in "&G{r}&" regions, little stock, nothing on order: +€1 for now, back to target when it lands.",'
                    f'IF(AND(J{r}="LOWER",S{r}>0),"Stock sitting unsold in "&S{r}&" region(s) for 2 days and we are above target: back toward it.",'
                    f'IF(J{r}="RAISE","Below target: move up €"&TEXT(K{r}-B{r},"0.00")&" (≈"&TEXT(EXP(-EurSens*(K{r}-B{r}))-1,"0%")&" units).",'
                    f'IF(J{r}="LOWER","Above target: move down €"&TEXT(B{r}-K{r},"0.00")&" (≈+"&TEXT(EXP(EurSens*(B{r}-K{r}))-1,"0%")&" units).",'
                    f'IF(LastDay>=Rounds*DPR-1,"Last day(s): hold. Leftover stock is valued at cost.",'
                    f'IF(I{r}="yes","Price changed lately: hold and read the effect.","At target: hold.")))))))))'
                    f'&IF(G{r}>0," Sold out in "&G{r}&" region(s): ship/order more, don\'t chase the price.","")', align=WRAP,
        border=True)
    P.merge_cells(start_row=r, start_column=12, end_row=r, end_column=17)
    our_q = f"SUMPRODUCT(({DAYR}>(INT(LastDay/5)-1)*5)*({DAYR}<=INT(LastDay/5)*5)*{crange(uc)})"
    our_v = f"SUMPRODUCT(({DAYR}>(INT(LastDay/5)-1)*5)*({DAYR}<=INT(LastDay/5)*5)*{crange(ccol(pi, 'value'))})"
    mq = f'SUMIFS(M_QTY,M_DESC,"{n}",M_PER,INT(LastDay/5))'
    mvv = f'SUMIFS(M_VAL,M_DESC,"{n}",M_PER,INT(LastDay/5))'
    put(P, (r, 18), f'=IFERROR(IF({mq}-{our_q}>50,({mvv}-{our_v})/({mq}-{our_q}),"—"),"—")', EUR2, border=True)
    P.row_dimensions[r].height = 30
for val, col in (("FLOOR", "FEE4E2"), ("THIN", "FEF0C7"), ("RAISE", "D1FADF"), ("LOWER", "E0EAFF"), ("SET", "D1FADF"),
                 ("STRETCH", "FEF0C7")):
    P.conditional_formatting.add("J5:J10", CellIsRule(operator="equal", formula=[f'"{val}"'], fill=PatternFill("solid", fgColor=col)))
P.conditional_formatting.add("F5:F10", DataBarRule(start_type="num", start_value=0, end_type="max", color="7FB8A4"))

section(P, 13, "Last 15 days: price, units and profit per day (profit = units × (price − today's true cost))", 1, 19)
labels = ["Day"] + [f"{n} {m}" for _k, n, *_r in PRODUCTS for m in ("€", "units", "profit")]
header(P, 14, labels)
for i in range(15):
    r = 15 + i
    put(P, (r, 1), f"=LastDay-14+{i}", "0", border=True)
    for pi, (k, n, *_r) in enumerate(PRODUCTS):
        c0 = 2 + pi * 3
        idx = lambda m, pi=pi, r=r: f"INDEX({crange(ccol(pi, m))},$A{r})"
        put(P, (r, c0), f'=IF($A{r}<1,"",{idx("price")})', EUR2, border=True)
        put(P, (r, c0 + 1), f'=IF($A{r}<1,"",{idx("units")})', UNITS, border=True)
        put(P, (r, c0 + 2), f'=IF($A{r}<1,"",{idx("units")}*({idx("price")}-Economics!$N${27 + pi}))',
            EUR0, border=True)
for c in range(2, 20):
    P.column_dimensions[L(c)].width = max(P.column_dimensions[L(c)].width or 0, 10)

section(P, 32, "Price-change calculator: did a price move earn more per day? (others = control group)", 1, 12)
put(P, "A33", "Product")
inp(P, "B33", "Milk", key=True)
put(P, "A34", "Day the new price started")
inp(P, "B34", 4, "0", key=True)
put(P, "A35", "Days before / after to compare")
inp(P, "B35", 2, "0")
dvp = DataValidation(type="list", formula1='"' + ",".join(n for _k, n, *_r in PRODUCTS) + '"')
P.add_data_validation(dvp)
dvp.add("B33")
put(P, "D33", "Product #")
put(P, "E33", '=MATCH(B33,{"Milk","Cream","Yoghurt","Cheese","Butter","Ice Cream"},0)', "0")
base_units = [crange(ccol(pi, "units")) for pi in range(6)]
base_vals = [crange(ccol(pi, "value")) for pi in range(6)]
base_costs = [crange(ccol(pi, "cost")) for pi in range(6)]
choose = lambda rngs: f"CHOOSE($E$33,{','.join(rngs)})"
bef = f"({DAYR}>=$B$34-$B$35)*({DAYR}<$B$34)"
aft = f"({DAYR}>=$B$34)*({DAYR}<$B$34+$B$35)"
calc_rows = [
    ("Price before €", f"=IFERROR(SUMPRODUCT({bef}*{choose(base_vals)})/SUMPRODUCT({bef}*{choose(base_units)}),0)", EUR2),
    ("Price after €", f"=IFERROR(SUMPRODUCT({aft}*{choose(base_vals)})/SUMPRODUCT({aft}*{choose(base_units)}),0)", EUR2),
    ("Units/day before", f"=SUMPRODUCT({bef}*{choose(base_units)})/$B$35", DEC1),
    ("Units/day after", f"=SUMPRODUCT({aft}*{choose(base_units)})/$B$35", DEC1),
    ("Other products' units/day before", f"=(SUMPRODUCT({bef}*{crange(gcol('units_all'))})/$B$35)-B39", DEC1),
    ("Other products' units/day after", f"=(SUMPRODUCT({aft}*{crange(gcol('units_all'))})/$B$35)-B40", DEC1),
    ("Price change %", "=IF(B37>0,B38/B37-1,0)", PCT),
    ("Units change %", "=IF(B39>0,B40/B39-1,0)", PCT),
    ("Others' change % (market swing)", "=IF(B41>0,B42/B41-1,0)", PCT),
    ("Units change % after removing the swing", "=IF(AND(B39>0,B41>0,B42>0),(B40/B39)/(B42/B41)-1,0)", PCT),
    ("Implied price sensitivity", '=IFERROR(LN(1+B46)/LN(1+B43),"—")', "0.0"),
    ("Gross profit/day before € (game's cost of goods)", f"=SUMPRODUCT({bef}*({choose(base_vals)}-{choose(base_costs)}))/$B$35", EUR0),
    ("Gross profit/day after €", f"=SUMPRODUCT({aft}*({choose(base_vals)}-{choose(base_costs)}))/$B$35", EUR0),
    ("Verdict", '=IF(B49>B48*1.02,"Better: the move earned more per day",IF(B49<B48*0.98,"Worse: undo or go back halfway",'
                '"About the same"))', None),
]
for i, (lab, f, fmt) in enumerate(calc_rows):
    r = 37 + i
    put(P, (r, 1), lab, border=True)
    P.merge_cells(start_row=r, start_column=1, end_row=r, end_column=3)
    put(P, (r, 4), f, fmt, F_BOLD, border=True)
    P.merge_cells(start_row=r, start_column=4, end_row=r, end_column=6)
# merged: values sit in column D, so point formulas at D
fix = {37: None}
for i, (lab, f, fmt) in enumerate(calc_rows):
    r = 37 + i
    g = f.replace("B37", "D37").replace("B38", "D38").replace("B39", "D39").replace("B40", "D40").replace("B41", "D41") \
        .replace("B42", "D42").replace("B43", "D43").replace("B44", "D44").replace("B45", "D45").replace("B46", "D46") \
        .replace("B48", "D48").replace("B49", "D49")
    P[f"D{r}"] = g
put(P, "H37", "Use this to check any price change: did profit per day go up? The 'others' rows remove market-wide swings. "
              "Rehearsals: about −14% units per €1 above the going price, for every product (so +€1 on Milk ≈ +3.5%, on "
              "Cheese ≈ +1.1%). Change one product group at a time so the other acts as a control. This is about PRICES; it "
              "has nothing to do with which region gets which product (every product goes to every region).", align=WRAP)
P.merge_cells("H37:Q44")
P.freeze_panes = "B5"

# ============================================================================ Carbon
K = wb.create_sheet("Carbon")
title(K, "Carbon: where our CO2e comes from, and what it costs", "Estimated from our own POs, trucks and orders "
      "(order lines count as orders, so sales carbon is a slight overestimate). If the feed has a carbon table, it is "
      "shown for comparison.")
setw(K, {"A": 44, "B": 14, "C": 14, "D": 14, "E": 14, "F": 46})
header(K, 4, ["Source", "Today kg", "Last 5 days kg", "This round kg", "This round tax €", "Lever"])
rstart = "((RoundNow-1)*DPR)"


def wsum(col, span):
    if span == "today":
        return at_last(col)
    if span == "5":
        return window(col, "5")[0]
    return f"SUMPRODUCT(({DAYR}>{rstart})*({DAYR}<=LastDay)*{crange(col)})"


purch = {}
for span in ("today", "5", "round"):
    lo = {"today": "LastDay", "5": "LastDay-4", "round": f"{rstart}+1"}[span]
    terms = []
    for pi, (k, n, *_r) in enumerate(PRODUCTS):
        for v, kgc in (("V04", "B"), ("V08", "C")):
            terms.append(f'IFERROR(SUMIFS(P_QTY,P_MAT,Inputs!$J${26 + pi},P_VENDOR,"{v}",P_DAY,">="&{lo},P_DAY,"<="&LastDay),0)'
                         f'*Economics!${kgc}${27 + pi}')
    purch[span] = "+".join(terms)
srcs = [
    ("Products bought (supplier carbon, Scope 3)", purch["today"], purch["5"], purch["round"], "Supplier choice; buy only what will sell"),
    ("PO delivery trips (Scope 1)", f"{wsum(gcol('po04'), 'today')}*Economics!B9+{wsum(gcol('po08'), 'today')}*Economics!B10",
     f"{wsum(gcol('po04'), '5')}*Economics!B9+{wsum(gcol('po08'), '5')}*Economics!B10",
     f"{wsum(gcol('po04'), 'round')}*Economics!B9+{wsum(gcol('po08'), 'round')}*Economics!B10", "Fewer, bigger POs (storage allowing)"),
    ("Trucks to regions (Scope 1)", f"{wsum(gcol('trucks'), 'today')}*Economics!B13", f"{wsum(gcol('trucks'), '5')}*Economics!B13",
     f"{wsum(gcol('trucks'), 'round')}*Economics!B13", "Small share (~5% on Nov 25); don't trade empty shelves for it"),
    ("Sales from regions (customers' cars, Scope 3)", f"{wsum(gcol('lines_reg'), 'today')}*{REG_KG}*OrdersPerLine",
     f"{wsum(gcol('lines_reg'), '5')}*{REG_KG}*OrdersPerLine", f"{wsum(gcol('lines_reg'), 'round')}*{REG_KG}*OrdersPerLine",
     "Fewer, larger orders (price)"),
    ("Sales from the main warehouse (Scope 1)", f"{wsum(gcol('lines_cen'), 'today')}*Economics!B15*OrdersPerLine",
     f"{wsum(gcol('lines_cen'), '5')}*Economics!B15*OrdersPerLine", f"{wsum(gcol('lines_cen'), 'round')}*Economics!B15*OrdersPerLine",
     "Central sales OFF or high Min Qty"),
    ("Overstock reefers (Scope 1)", f"ROUNDUP(MAX(0,{at_last(gcol('open_all'))}-FreeStore)/1000,0)*OverKg",
     f"ROUNDUP(MAX(0,{at_last(gcol('open_all'))}-FreeStore)/1000,0)*OverKg*5",
     f"ROUNDUP(MAX(0,{at_last(gcol('open_all'))}-FreeStore)/1000,0)*OverKg*MAX(1,DayInRound)",
     "Stay under 4,000 units: Team C's biggest avoidable source on Nov 25 (10,000 kg, 20%)"),
    ("Overhead: energy + other (fixed)", f"EnergyKg+{OT_KG}", f"(EnergyKg+{OT_KG})*5", f"(EnergyKg+{OT_KG})*MAX(1,DayInRound)",
     "Nothing to do (same for every team)"),
]
for i, (lab, t, f5, fr, lever) in enumerate(srcs):
    r = 5 + i
    put(K, (r, 1), lab, border=True)
    put(K, (r, 2), f"={t}", UNITS, border=True)
    put(K, (r, 3), f"={f5}", UNITS, border=True)
    put(K, (r, 4), f"={fr}", UNITS, border=True)
    put(K, (r, 5), f"=D{r}*TaxNow", EUR0, border=True)
    put(K, (r, 6), lever, font=F_SMALL, border=True)
put(K, "A12", "Total (estimate)", font=F_BOLD)
for c in "BCDE":
    put(K, f"{c}12", f"=SUM({c}5:{c}11)", EUR0 if c == "E" else UNITS, F_BOLD, border=True)
put(K, "A13", "Reported by the game's carbon table (if loaded)")
put(K, "B13", f"={at_last(gcol('co2'))}", UNITS, border=True)
put(K, "C13", f"={window(gcol('co2'), '5')[0]}", UNITS, border=True)
put(K, "D13", f"={wsum(gcol('co2'), 'round')}", UNITS, border=True)
put(K, "A15", "kg CO2e per unit sold (last 5 days)", font=F_BOLD)
put(K, "B15", f"=IFERROR(IF(C13>0,C13,C12)/{window(gcol('units_all'), '5')[0]},0)", "0.00", F_BOLD, border=True)
put(K, "A16", "Carbon tax now €/kg")
put(K, "B16", "=TaxNow", TAX, F_LINK, border=True)
put(K, "A18", "Greener pays (guide p.20): a lower footprint raises customer utility, which lets you charge more. It does "
              "not add units by itself. HEC's 2024 winners sold at 4.1-4.9 kg CO2e per unit.", font=F_SUB, align=WRAP)
K.merge_cells("A18:F19")
K.conditional_formatting.add("E5:E11", DataBarRule(start_type="num", start_value=0, end_type="max", color="F79009"))

# ============================================================================ Disruptions
D = wb.create_sheet("Disruptions")
title(D, "Disruptions: the 8 cards, what to do in the first 5 minutes, and what each would cost us now",
      "One is rolled at the end of each round and they stack. Set it on Inputs (rows 68-80) the minute it is announced.")
setw(D, {"A": 18, "B": 9, "C": 44, "D": 58, "E": 34})
header(D, 4, ["Disruption", "Active?", "What changes (deck)", "First moves", "If it hit now"])
cards = [
    ("Cold Spell", '=IF(ColdEvents>0,"YES","")', "+5 kg CO2e per unit bought for 2 of Milk/Cream/Yoghurt/Butter. Overstock "
     "500→200 kg per 1,000 units/day. Energy 100→75 kg/day.",
     "1) Set which 2 products on Inputs. 2) Raise those 2 by about 5 kg × tax. 3) Order them leaner. 4) Bigger orders to "
     "save a PO now cost less carbon in overstock.",
     '="+€"&TEXT(5*TaxNow,"0.00")&"/unit = "&TEXT(IFERROR(5*TaxNow/Economics!Q27,0),"0%")&" of Milk margin, "&'
     'TEXT(IFERROR(5*TaxNow/Economics!Q29,0),"0%")&" of Yoghurt"'),
    ("Carbon Decree", '=IF(Decree>0,"YES","")', "Carbon tax +€0.20/kg. Energy 100→50 kg/day.",
     "1) Recheck suppliers (Economics). 2) Truck interval +1 day, PO cycle +1 day. 3) Central sales OFF. 4) Raise Milk and "
     "Yoghurt first.", '="Tax → €"&TEXT(TaxNow+0.2,"0.00")&"/kg: about €"&TEXT(Carbon!C12/5*0.2,"#,##0")&"/day more"'),
    ("Supplier Disruption", '=IF(SD04+SD08>0,"YES","")', "Hit supplier: +2.5 kg per unit, +200 kg per PO.",
     "1) If V08 hit and we use V04: nothing. 2) If V04 hit: Milk/Yoghurt move to V08 only above the break-even tax AND if "
     "the saving beats one extra PO (Economics row 40).",
     '="If V04 hit: V08 wins for Milk above €"&TEXT(1.15/(Economics!B27+2.5-Economics!C27),"0.00")&", Yoghurt above €"&'
     'TEXT(1.29/(Economics!B29+2.5-Economics!C29),"0.00")&" per kg"'),
    ("Hub Gridlock", '=IF(Hub>0,"YES","")', "Main-warehouse sales 300→600 kg per order. Transfers 50→150 kg. POs +100 kg.",
     "1) Central sales OFF. 2) Truck every 3 days, higher targets (automatic here). 3) Bigger, fewer POs.",
     f'="Central order €"&TEXT({CEN_FEE}+(Economics!B15+300)*TaxNow,"#,##0")&", truck €"&TEXT({TR_FEE}+(Economics!B13+100)*TaxNow,"#,##0")'),
    ("System Glitch", '=IF(Glitch>0,"YES","")', "Some reports locked (ZMB52 / ZVA05 + ZVC2 / ZME2N and their Fiori tiles). "
     "€5,000 each to unlock.", "1) Don't buy a report yet: check that OData (this workbook, the app) still shows that "
     "data; if it does, don't pay. 2) Tell the team where the same numbers live here.", '="A €5,000 report ≈ €"&TEXT(5000/((7+Economics!B23)/100),"#,##0")&" of valuation"'),
    ("Data Breach", '=IF(OR(BreachSet="Yes",IsBreach),"YES","")', "OData shows ALL teams' data (they see ours).",
     "1) Refresh OData. 2) Open the Data Breach workbook. 3) Prices: where is the ceiling, who sells below cost? 4) Gaps: "
     "rivals out of stock in a region. 5) Set 'our company code' on Inputs.", '="Open ERPsim_LogSust_DataBreach_Competitors.xlsx"'),
    ("Flash Flood", '=IF(FloodLoc<>"None","YES: "&FloodLoc,"")', "All stock in one warehouse (03, 03N, 03S or 03W) lost.",
     "1) Set the warehouse on Inputs. 2) Region: the next pull truck refills it; check 03 has enough. 3) Main (03): PO now "
     "(V04 is faster). 4) Small price rise on products that run out first.",
     "=\"Stock value at risk: 03 €\"&TEXT(Dashboard!H33,\"#,##0\")&\", 03N €\"&TEXT(Dashboard!I33,\"#,##0\")&\", 03S €\"&TEXT(Dashboard!J33,\"#,##0\")&\", 03W €\"&TEXT(Dashboard!K33,\"#,##0\")"),
    ("AI Innovation", '=IF(Inputs!B80="Yes","YES","")', "ZRPA (AI forecasting) available instead of typing MD61.",
     "1) Form your own forecast first (Buying sheet). 2) Compare with ZRPA; use it only where it agrees within ~15% or has a "
     "clear reason. 3) Log follow / adjust / reject (Day Log).", '="ZRPA learns from many games, not ours"'),
]
for i, (n, act, ch, fm, imp) in enumerate(cards):
    r = 5 + i
    put(D, (r, 1), n, font=F_BOLD, border=True, align=WRAP)
    put(D, (r, 2), act, font=F_BOLD, border=True, align=CENTER)
    put(D, (r, 3), ch, border=True, align=WRAP)
    put(D, (r, 4), fm, border=True, align=WRAP)
    put(D, (r, 5), imp, border=True, align=WRAP)
    D.row_dimensions[r].height = 62
note(D, "C4", DECK)
D.conditional_formatting.add("B5:B12", FormulaRule(formula=['LEFT(B5,3)="YES"'], fill=PatternFill("solid", fgColor="FEE4E2")))

# ============================================================================ Dashboard
H = wb.create_sheet("Dashboard", 1)
H.sheet_view.showGridLines = False
setw(H, {"A": 14, "B": 12, "C": 12, "D": 11, "E": 11, "F": 11, "G": 12, "H": 11, "I": 10, "J": 10, "K": 10, "L": 10,
         "M": 11, "N": 11, "O": 12, "P": 46})
put(H, "A1", '="Team "&Inputs!B5&" · ERPsim Logistics Sustainability · live dashboard"', font=Font(name=FONT, size=16, bold=True))
put(H, "A2", '="Day "&LastDay&" of "&Rounds*DPR&" · round "&RoundNow&", day "&DayInRound&" · carbon tax €"&TEXT(TaxNow,"0.00")&'
             '"/kg · next truck day "&NextTruck&" · refresh: Data → Refresh All"', font=F_SUB)
put(H, "A3", '=IF(IsDemo,"SIMULATED DEMO DATA: not a real game. Clear the grey sheets and load OData (START HERE).",'
             'IF(LastDay=0,"NO DATA YET: connect OData (START HERE).",IF(MissingFields>0,MissingFields&" column(s) not found: '
             'see the Map sheet.",IF(IsBreach,"DATA BREACH: the feed shows every team. Our numbers use "&TeamCode&"-… codes; '
             'set our company code on Inputs. Open the Data Breach workbook.","Live data · "&TEXT(NOW(),"hh:mm")))))',
    font=F_WARN)
H.merge_cells("A3:P3")
H.conditional_formatting.add("A3", FormulaRule(formula=['LEFT($A$3,4)<>"Live"'], fill=FILL_WARN))
tiles = [("Valuation", f"={at_last(gcol('val'))}", EUR0, "our score"),
         ("Profit", f"={at_last(gcol('profit'))}", EUR0, "so far"),
         ("Cash", f"={at_last(gcol('cash'))}", EUR0, "keep > 0"),
         ("Rating", '=IFERROR(IF(Economics!B23=3,"AAA+",IF(Economics!B23=3.75,"AA+","risk "&TEXT(Economics!B23,"0.00")&"%")),"—")', None, "AAA+ = 3% risk"),
         ("Sold today", f"={at_last(gcol('units_all'))}", UNITS, "units"),
         ("Revenue today", f"={at_last(gcol('rev_all'))}", EUR0, "€"),
         ("Stock", "=Buying!E11", UNITS, '=TEXT(Buying!E11/FreeStore,"0%")&" of 4,000"'),
         ("Carbon tax today", "=IF(Carbon!B13>0,Carbon!B13,Carbon!B12)*TaxNow", EUR0,
          '=TEXT(IF(Carbon!B13>0,Carbon!B13,Carbon!B12),"#,##0")&IF(Carbon!B13>0," kg (game)"," kg (est.)")')]
put(H, "A8", '="€1 of profit now ≈ €"&TEXT(ValPerEuro,"0.0")&" of final valuation · a €5,000 report ≈ €"&'
             'TEXT(5000/((7+Economics!B23)/100),"#,##0")&" · judge every move by profit per day"', font=F_SUB)
for i, (lab, f, fmt, sub) in enumerate(tiles):
    col = 1 + i * 2
    put(H, (5, col), lab, font=F_SMALL, fill=FILL_TILE, align=CENTER)
    put(H, (6, col), f, fmt, F_BIG, FILL_TILE, align=CENTER)
    put(H, (7, col), sub, font=F_SMALL, fill=FILL_TILE, align=CENTER)
    if i < 8:
        for rr in (5, 6, 7):
            H.merge_cells(start_row=rr, start_column=col, end_row=rr, end_column=col + 1)
H.row_dimensions[6].height = 24
section(H, 9, "Products right now", 1, 16)
header(H, 10, ["Product", "Price now €", "Full cost €", "Target €", "Demand /day now", "Profit /day €", "Stock total", "Main 03",
               "North", "South", "West", "On order", "Cover days", "Signal", "Type in VK32 €", "Why"])
for pi, (k, n, *_r) in enumerate(PRODUCTS):
    r = 11 + pi
    put(H, (r, 1), n, font=F_BOLD, border=True)
    links = [(2, f"=Prices!B{5 + pi}", EUR2), (3, f"=Prices!C{5 + pi}", EUR2), (4, f"=Prices!D{5 + pi}", EUR2),
             (5, f"=Prices!E{5 + pi}", DEC1), (6, f"=Prices!F{5 + pi}", EUR0), (7, f"=Buying!E{5 + pi}", UNITS),
             (8, f"=Transfers!F{8 + pi}", UNITS), (9, f"=Transfers!B{27 + pi}", UNITS), (10, f"=Transfers!C{27 + pi}", UNITS),
             (11, f"=Transfers!D{27 + pi}", UNITS), (12, f"=Buying!F{5 + pi}", UNITS), (13, f"=Buying!G{5 + pi}", DEC1),
             (14, f"=Prices!J{5 + pi}", None), (15, f"=Prices!K{5 + pi}", EUR2), (16, f"=Prices!L{5 + pi}", None)]
    for c, f, fmt in links:
        put(H, (r, c), f, fmt, F_BOLD if c in (14, 15) else F_BASE, border=True, align=WRAP if c == 16 else None)
put(H, (17, 1), "Total", font=F_BOLD)
for c, fmt in ((5, DEC1), (6, EUR0), (7, UNITS), (8, UNITS), (9, UNITS), (10, UNITS), (11, UNITS), (12, UNITS)):
    put(H, (17, c), f"=SUM({L(c)}11:{L(c)}16)", fmt, F_BOLD)
H.conditional_formatting.add("N11:N16", CellIsRule(operator="equal", formula=['"FLOOR"'], fill=PatternFill("solid", fgColor="FEE4E2")))
H.conditional_formatting.add("N11:N16", CellIsRule(operator="equal", formula=['"RAISE"'], fill=PatternFill("solid", fgColor="D1FADF")))
H.conditional_formatting.add("N11:N16", CellIsRule(operator="equal", formula=['"LOWER"'], fill=PatternFill("solid", fgColor="E0EAFF")))
H.conditional_formatting.add("N11:N16", CellIsRule(operator="equal", formula=['"SET"'], fill=PatternFill("solid", fgColor="D1FADF")))
H.conditional_formatting.add("M11:M16", CellIsRule(operator="lessThan", formula=["LowCover"], fill=FILL_WARN))
H.conditional_formatting.add("F11:F16", DataBarRule(start_type="num", start_value=0, end_type="max", color="7FB8A4"))

section(H, 19, "To do now (blank = fine)", 1, 16)
alerts = [
    ('=IF(LastDay<=1,"DAY 1: VK32 → the target prices (Prices). First full PO: MD61 TO TYPE column (Buying) → MD01 → ME59N. '
     'ZMB1B Pull every "&Interval&" days, every product in every region (Transfers). Direct sales from 03: "&Transfers!B44&".","")'),
    '=IF(COUNTIF(N11:N16,"FLOOR")+COUNTIF(N11:N16,"THIN")>0,"PRICE BELOW OR NEAR COST: "&(COUNTIF(N11:N16,"FLOOR")+COUNTIF(N11:N16,"THIN"))&" product(s). Type the VK32 column now.","")',
    '=IF(LEFT(Buying!D21,3)="YES","PO TODAY: "&MID(Buying!D21,6,90)&". Buying sheet → MD61 TO TYPE → MD01 → ME59N, V04 on '
    'every line.",IF(LEFT(Buying!D21,4)="Wait","PO placed on day "&LastPO&": wait for the feed. Never place a second one.",""))',
    '=IF(COUNTIF(Transfers!H27:H32,"Not stocked*")>0,"NOT STOCKED: "&COUNTIF(Transfers!H27:H32,"Not stocked*")&" product(s) '
    'missing from a region. Add Pull targets (Transfers). Not a reason to change the price.","")',
    '=IF(COUNTIF(Transfers!H27:H32,"Runs out*")>0,COUNTIF(Transfers!H27:H32,"Runs out*")&" product(s) run out in a region before '
    'the next truck: raise their pull targets (Transfers).","")',
    '=IF(Buying!E11>FreeStore,"OVER STORAGE: "&TEXT(Buying!E11,"#,##0")&" units > 4,000 (€300 + 500 kg a day per 1,000; the '
    'biggest avoidable carbon on Nov 25). Order less next PO; don\'t cut prices below target to clear it.","")',
    '=IF(Buying!D20<0,"CASH RISK: cash after bills and this PO is negative. Order less or wait: negative cash lowers the rating '
    'for the rest of the game.","")',
    '=IF(AND(LastDay>1,COUNTIF(N11:N16,"RAISE")+COUNTIF(N11:N16,"LOWER")+COUNTIF(N11:N16,"STRETCH")>0),"PRICE MOVES: "&'
    'COUNTIF(N11:N16,"RAISE")&" raise, "&COUNTIF(N11:N16,"LOWER")&" lower, "&COUNTIF(N11:N16,"STRETCH")&" stretch: type '
    'column O in VK32. Then hold 2 days.","")',
    '=IF(IsBreach,"DATA BREACH: open the Data Breach workbook. Set our company code on Inputs (row 9).","")',
    '=IF(V08Days>0,"V08 USED on "&V08Days&" day(s): it costs ~5% more a unit (game 4: +€6,267). Check the vendor before '
    'ME59N.","")',
    '=IF(MissingFields>0,"DATA: "&MissingFields&" column(s) missing. Open the Map sheet and type the real header names.","")',
]
for i, f in enumerate(alerts):
    r = 20 + i
    put(H, (r, 1), f, font=F_BOLD)
    H.merge_cells(start_row=r, start_column=1, end_row=r, end_column=16)
H.conditional_formatting.add("A20:A30", FormulaRule(formula=['LEN($A20)>0'], fill=PatternFill("solid", fgColor="FEF3F2")))

section(H, 31, "Stock value by warehouse (at supplier cost): flood exposure", 1, 16)
header(H, 32, ["Main 03", "North", "South", "West", "Total"], c1=8)
vend_cost = lambda pi: f'IF(Inputs!G{26 + pi}="V08",Inputs!D{26 + pi},Inputs!C{26 + pi})'
put(H, "A33", "€ at risk", font=F_BOLD)
for j, col in enumerate("HIJK"):
    src_col = {0: "H", 1: "I", 2: "J", 3: "K"}[j]
    put(H, f"{col}33", "=" + "+".join(f"{src_col}{11 + pi}*{vend_cost(pi)}" for pi in range(6)), EUR0, border=True)
put(H, "L33", "=SUM(H33:K33)", EUR0, F_BOLD, border=True)

section(H, 35, "Last 10 days", 1, 16)
header(H, 36, ["Day", "Units", "Revenue €", "Gross profit €", "Valuation €", "Trucks", "POs", "Carbon kg (game)"])
for i in range(10):
    r = 37 + i
    put(H, (r, 1), f"=LastDay-9+{i}", "0", border=True)
    ix = lambda col: f'=IF(A{r}<1,"",INDEX({crange(col)},A{r}))'
    put(H, (r, 2), ix(gcol("units_all")), UNITS, border=True)
    put(H, (r, 3), ix(gcol("rev_all")), EUR0, border=True)
    put(H, (r, 4), ix(gcol("gp_all")), EUR0, border=True)
    put(H, (r, 5), ix(gcol("val")), EUR0, border=True)
    put(H, (r, 6), ix(gcol("trucks")), "0", border=True)
    put(H, (r, 7), f'=IF(A{r}<1,"",INDEX({crange(gcol("po04"))},A{r})+INDEX({crange(gcol("po08"))},A{r}))', "0", border=True)
    put(H, (r, 8), f'=IF(A{r}<1,"",INDEX({crange(gcol("co2"))},A{r}))', UNITS, border=True)
H.conditional_formatting.add("B37:B46", DataBarRule(start_type="num", start_value=0, end_type="max", color="7FB8A4"))
H.conditional_formatting.add("D37:D46", DataBarRule(start_type="num", start_value=0, end_type="max", color="98A2B3"))
H.freeze_panes = "A5"

# ============================================================================ Demand plan
DP = wb.create_sheet("Demand plan", 2)
DP.sheet_view.showGridLines = False
title(DP, "Demand plan: what customers want, where, at what price, and whether it fits in 4,000 units",
      "For the demand planner. Demand = rehearsal prior blended with our in-stock days, at the TARGET price "
      "(full cost + the same euros on every product). The co-pilot's Demand plan tab adds a rest-of-game simulation.")
setw(DP, {"A": 22, "B": 11, "C": 11, "D": 11, "E": 11, "F": 11, "G": 11, "H": 12, "I": 16, "J": 13, "K": 18,
          "L": 11, "M": 11, "N": 11, "O": 11, "P": 11, "Q": 11})
header(DP, 4, ["Product", "Target €", "Full cost €", "North /day", "South /day", "West /day", "Total /day",
               "Share of units", "Split N / S / W", "Profit /day €", "Based on"])
for pi, (k, n, *_r) in enumerate(PRODUCTS):
    r, er, dr = 5 + pi, 27 + pi, 18 + pi
    put(DP, (r, 1), n, font=F_BOLD, border=True)
    put(DP, (r, 2), f"=Economics!W{er}", EUR2, F_LINK, border=True)
    put(DP, (r, 3), f"=Economics!N{er}", EUR2, F_LINK, border=True)
    for j, col in enumerate("BCD"):
        put(DP, (r, 4 + j), f"=Transfers!{col}{dr}", DEC1, F_LINK, border=True)
    put(DP, (r, 7), f"=Transfers!E{dr}", DEC1, F_BOLD, border=True)
    put(DP, (r, 8), f"=IFERROR(G{r}/SUM($G$5:$G$10),0)", PCT, border=True)
    put(DP, (r, 9), f'=IFERROR(TEXT(D{r}/G{r},"0%")&" / "&TEXT(E{r}/G{r},"0%")&" / "&TEXT(F{r}/G{r},"0%"),"")', border=True)
    put(DP, (r, 10), f"=G{r}*(B{r}-C{r})", EUR0, border=True)
    put(DP, (r, 11), f"=Transfers!F{dr}", font=F_SMALL, border=True)
put(DP, "A11", "Total", font=F_BOLD)
for c, fmt in (("D", DEC1), ("E", DEC1), ("F", DEC1), ("G", DEC1), ("J", EUR0)):
    put(DP, f"{c}11", f"=SUM({c}5:{c}10)", fmt, F_BOLD)
DP.conditional_formatting.add("D5:F10", ColorScaleRule(start_type="min", start_color="FFFFFF", end_type="max", end_color="7FB8A4"))

section(DP, 13, "Does it fit in 4,000 units?", 1, 11)
caprows = [("Demand at the targets (units/day)", "=SUM(DemandTot)", UNITS),
           ("Most units/day 4,000 units of space can keep stocked", "=SustDay", UNITS),
           ("Targets raised for storage (same € on every product)", "=CapAdj", EUR2),
           ("Peak stock after the next PO lands (after trim)", "=Buying!D23", UNITS),
           ("Free storage (all locations)", "=FreeStore", UNITS),
           ("Days of stock at the peak", "=IFERROR(Buying!D23/SUM(DemandTot),0)", DEC1),
           ("Share of each order kept (trimmed evenly)", "=KeepShare", PCT)]
for i, (lab, f, fmt) in enumerate(caprows):
    put(DP, (14 + i, 1), lab, border=True)
    DP.merge_cells(start_row=14 + i, start_column=1, end_row=14 + i, end_column=4)
    put(DP, (14 + i, 5), f, fmt, F_BOLD, border=True)
put(DP, "G14", '=IF(E17<0.85*E18,"Fits, with room to spare.",IF(E20<1,"At the limit: the next PO is trimmed (same share for '
               'every product) to keep the peak under 4,000.","Close to the limit but fits."))', font=F_BOLD, align=WRAP)
DP.merge_cells("G14:K16")

section(DP, 22, "Price ladder: units/day and profit/day around each target (customers react to euros)", 1, 16)
lad_head = ["Product"]
for d in (-2, -1, 0, 1, 2):
    tag = "target" if d == 0 else f"{d:+d} €"
    lad_head += [f"{tag} price", "units/day", "profit/day €"]
header(DP, 23, lad_head)
for pi, (k, n, *_r) in enumerate(PRODUCTS):
    r = 24 + pi
    put(DP, (r, 1), n, font=F_BOLD, border=True)
    for j, d in enumerate((-2, -1, 0, 1, 2)):
        c = 2 + j * 3
        put(DP, (r, c), f"=B{5 + pi}+({d})", EUR2, F_BOLD if d == 0 else F_BASE, fill=FILL_TILE if d == 0 else None, border=True)
        put(DP, (r, c + 1), f"=G{5 + pi}*EXP(-EurSens*({d}))", DEC1, border=True)
        put(DP, (r, c + 2), f"={L(c + 1)}{r}*({L(c)}{r}-C{5 + pi})", EUR0, border=True)
put(DP, "A31", "Profit per day peaks near the base target for every product: that's the point of the same-euro margin. A big "
               "Cheese/Cream premium or cheap Milk/Yoghurt both lost money in the simulation. The ladder ignores the 4,000-unit "
               "limit: when 'Targets raised for storage' is above €0, the lower rungs sell more than the space can keep stocked.",
    font=F_SUB, align=WRAP)
DP.merge_cells("A31:P31")
DP.row_dimensions[31].height = 30

section(DP, 33, "What the two rehearsals taught us (Nov 25 2026)", 1, 16)
lessons = [
    "Customers react to the euro gap, not the percent gap: ~14% fewer units per €1 above the going price, every product.",
    "Best price = full cost + about €6.50 on every product: Milk/Yoghurt ~25-30% over cost, Cheese/Cream ~8-9% (about list).",
    "Regions: Milk and Ice Cream sell most in North; Yoghurt, Cream and Butter in South; Cheese in West (both games).",
    "Mix of units at target prices: Milk ~35%, Yoghurt ~25%, Cheese ~13%, Ice Cream ~11%, Butter ~10%, Cream ~5%.",
    "Empty shelves were the biggest loss (C: 42% of region-product-days, D 37%, A 14%). Every product in every region.",
    "4,000 units binds at ~400 units/day: one full PO every 5 days, Pull trucks every 2-3 days; 4+ day trucks lost €2-10k.",
    "Sold out = a supply problem (ship/order more), not a reason to raise. Changing prices daily caused stop-start sales.",
    "Overstock (stock over 4,000) was the biggest avoidable carbon (C: 10,000 kg, 20%); trucks were ~5%.",
]
for i, t in enumerate(lessons):
    put(DP, (34 + i, 1), "• " + t, align=WRAP)
    DP.merge_cells(start_row=34 + i, start_column=1, end_row=34 + i, end_column=16)
put(DP, (43, 1), REHEARSALS, font=F_SMALL)
DP.freeze_panes = "A5"

# ============================================================================ Practice tests + day log
X = wb.create_sheet("Practice Tests")
title(X, "Things to check in the informal practice (Nov 25) and the HEC practice (Dec 1)",
      "Fill the Result column. Anything that differs from the assumption: change Inputs / the Map, or tell the data person.")
setw(X, {"A": 4, "B": 36, "C": 52, "D": 34, "E": 28, "F": 10, "G": 10})
header(X, 4, ["#", "Test", "How", "Our assumption", "Result", "Owner", "Done?"])
tests = [
    ("OData URL and login", "Fiori → cube icon (top right) shows the service URL. Log in with your SAP user (E_1…).",
     "https://<server>/odata/<client> (Dec 1: …:8001/odata/601)"),
    ("Table names in the feed", "Excel Navigator (or the app's Data check tab): note every table name.",
     "Sales, Inventory, Company_Valuation, Purchase_Orders, Stock_Transfers, Current_Pricing_Conditions, Carbon_Emissions, Market"),
    ("Column names", "Map sheet: everything FOUND? Type real headers into Override if not.", "Same as the Manufacturing feed"),
    ("Save $metadata", "App sidebar → Save the feed's $metadata, or browse <URL>/$metadata and save the page.", "—"),
    ("Carbon tax on day 1", "ZME12 → Estimate Total Cost → Carbon Price box.", "€0.10 (round 1)"),
    ("Products and round length", "Count products in VK32; watch the day counter at round end.", "6 products, 10 days per round"),
    ("Where the starting stock sits", "ZMB52 on day 1.", "All in the main warehouse (03)"),
    ("Day-1 transfer empties 03?", "Set pull targets on day 1; does 03 drop to ~0 before any central sale?", "Yes: regions sell from day 2"),
    ("What Min Qty does", "Sales from SLoc 03 ON with Min Qty 100; watch ZVA05 Location 03 lines (are all orders ≥ 100?).",
     "Smallest order the main warehouse will sell (D's 03 orders were all 100+ units on Nov 25)"),
    ("Transfer fee per region or per product?", "One truck day: check F.01 transport costs (€100 × regions?).", "€100 per region per truck"),
    ("Storage cap company-wide?", "Go over 4,000 total units: does a fee appear?", "4,000 for all locations together"),
    ("Real lead times", "ZME2N: order day vs arrival day for V04 and V08.", "V04: 1 day 57%, 2 days 43%; V08 1-4 days (rehearsals)"),
    ("AREA codes and STORAGE_LOCATION format", "Look at the Sales sheet's AREA and location values.", "NO/SO/WE, 03/03N/03S/03W"),
    ("Company code column", "Company_Valuation and Carbon_Emissions: is there a company column, and what does ours look like?",
     "COMPANY_CODE = EE (needed for the breach workbook)"),
    ("Units per sales order", "ZVC2 for one day: total Quantity ÷ total Orders. Type it on Inputs B65.",
     "70-80 units per order (~1.7 products per order, rehearsals)"),
    ("Price response", "Move one product €1-2 for 2 days, hold the others; read the Prices sheet calculator.",
     "About −14% units per €1 above the going price, any product (rehearsals)"),
    ("Regional pattern", "After 5 days: Transfers demand table / Market sheet by AREA.",
     "Milk & Ice Cream North; Yoghurt, Cream, Butter South; Cheese West (both rehearsals)"),
    ("Idle teams", "Do some companies never order? Their opening stock sells at list price in days 2-9.",
     "Expect lower volume early; don't chase them below target"),
    ("Refresh speed", "Refresh All while a day runs: how many seconds? Is it ready before the next day?", "Under 20 seconds"),
    ("App live mode", "Run the co-pilot live: does the live bar update each new day?", "Within 5-10 seconds"),
    ("Game rules table", "App Data check tab shows Current_Game_Rules (or load it in Excel): compare with Inputs.",
     "Same numbers as the Job Aid"),
    ("Breach workbook dry run", "Load our own feed into the Data Breach workbook: Map all FOUND? Board says 'Only one team'?",
     "Works with 1 team; fills in when the breach adds the others"),
]
for i, (t, how, assume) in enumerate(tests):
    r = 5 + i
    put(X, (r, 1), i + 1, border=True)
    put(X, (r, 2), t, font=F_BOLD, border=True, align=WRAP)
    put(X, (r, 3), how, border=True, align=WRAP)
    put(X, (r, 4), assume, border=True, align=WRAP)
    inp(X, (r, 5), None)
    inp(X, (r, 6), None)
    inp(X, (r, 7), None)
    lines_ = max(-(-len(t) // 34), -(-len(how) // 50), -(-len(assume) // 32), 2)
    X.row_dimensions[r].height = 14 * lines_ + 4
dvd = DataValidation(type="list", formula1='"To do,Done,Changed Inputs"')
X.add_data_validation(dvd)
dvd.add(f"G5:G{4 + len(tests)}")
X.freeze_panes = "A5"

Y = wb.create_sheet("Day Log")
title(Y, "Day log: what we changed, why, and what happened", "The guide's advice for any AI: note what it suggested, "
      "what you decided, and what happened (Participant's Guide p.34). One row per decision.")
setw(Y, {"A": 7, "B": 9, "C": 16, "D": 40, "E": 34, "F": 34, "G": 15, "H": 34})
header(Y, 4, ["Day", "Time", "Transaction", "What we typed", "Why", "Co-pilot / dashboard said", "We…", "What happened next day"])
example = [1, "09:05", "VK32", "Milk 25.25 → 30.17, Yoghurt 28.43 → 33.07, Cheese 90.95 → 89.90 …", "Day 1: target prices",
           "SET signal on Prices sheet", "followed", "Milk sold 130/day as expected: hold"]
for j, v in enumerate(example):
    put(Y, (5, 1 + j), v, font=F_SUB, border=True)
put(Y, "A6", "(example row above: start typing from the next row)", font=F_SMALL)
for r in range(7, 60):
    for c in range(1, 9):
        Y.cell(r, c).border = BOX
        Y.cell(r, c).font = F_INPUT
dvl = DataValidation(type="list", formula1='"followed,adjusted,rejected,our own idea"')
Y.add_data_validation(dvl)
dvl.add("G7:G59")
Y.freeze_panes = "A5"

# ============================================================================ Map + landing sheets (after the sheets that use them)
build_map(wb, spec)
why = {"Sales": "Every sales order line (ZVA05 detail).", "Inventory": "Opening stock per day per location (ZMB52).",
       "Company_Valuation": "Valuation, profit, cash, rating per day.", "Purchase_Orders": "Our POs (ZME2N).",
       "Stock_Transfers": "Trucks from the main warehouse to the regions.", "Current_Pricing_Conditions": "Our price list (VK32).",
       "Carbon_Emissions": "Carbon by activity (may be called Carbon_Operations on some servers).",
       "Market": "All teams' sales per 5-day week (if the feed has it)."}
for n, df in demo.items():
    landing(wb, n, df, why[n])

# ============================================================================ START HERE
S = start
S.sheet_view.showGridLines = False
setw(S, {"A": 4, "B": 120})
put(S, "B1", "ERPsim Logistics Sustainability: Team dashboard (Excel)", font=Font(name=FONT, size=18, bold=True))
put(S, "B2", "Built Nov 2026 for the ERPsim Year-End Cup (Dec 4) and the HEC practice (Dec 1). Advisory only: people make "
             "every SAP entry. Companion: the ERPsim Co-pilot app and the Data Breach workbook.", font=F_SUB, align=WRAP)
put(S, "B3", '=IF(IsDemo,"⚠ This file currently holds SIMULATED demo data (DATA_SOURCE = SIMULATED). It is for learning '
             'the sheets only. Follow step 2 to load your real game.","Data loaded: day "&LastDay)', font=F_WARN)
lines = [
    ("1. What is where", None),
    ("Dashboard: the one screen to watch during the game (to-do list, products, regions, last 10 days).", 0),
    ("Prices: what to type in VK32. Target = full cost + the SAME euros on every product (Inputs row 84). Price lab below.", 0),
    ("Demand plan: demand per product and region, mix, capacity vs 4,000 units, and a price ladder.", 0),
    ("Transfers: ZMB1B pull targets per region, interval, and whether to sell from the main warehouse.", 0),
    ("Buying: MD61 targets, order quantities, storage and cash checks.", 0),
    ("Economics: true cost per unit (the price floor), V04 vs V08, PO plan. Carbon: where our CO2e comes from.", 0),
    ("Disruptions: the 8 cards, first moves, and what each would cost us now. Inputs: the only sheet you type on.", 0),
    ("Practice Tests: what to check in the practice rounds. Day Log: record decisions. Map: column names. Calc: helper grid.", 0),
    ("Grey tabs (Sales … Market): where OData loads. Never delete or rename them: clear their contents instead.", 0),
    ("Colours: blue text = you type it · yellow = key setting · black = formula (don't type over it).", 0),
    ("2. Connect OData (Excel for Windows, about 5 minutes, once per game)", None),
    ("a) Get the URL: in Fiori click the cube icon (top right). It is https://<server>/odata/<client>, e.g. "
     "https://erpsiminabox.hec.ca:8001/odata/601 for the Dec 1 practice. The client number changes between games.", 0),
    ("b) Clear the demo rows: on each grey sheet (Sales, Inventory, Company_Valuation, Purchase_Orders, Stock_Transfers, "
     "Current_Pricing_Conditions, Carbon_Emissions, Market) press Ctrl+A, then Delete. Keep the sheets.", 0),
    ("c) Data → Get Data → From Other Sources → From OData Feed → paste the URL → OK.", 0),
    ("d) Login window: choose Basic, user = your SAP user (e.g. E_1), password = your SAP password → Connect.", 0),
    ("e) Navigator: tick 'Select multiple items', tick the 8 tables above (on a history/analytics feed the price "
     "list is Pricing_Conditions; older servers call Carbon_Emissions Carbon_Operations) → Load ▾ → Load To… → Only Create Connection → OK.", 0),
    ("f) Queries & Connections pane (Data → Queries & Connections): right-click each query → Load To… → Table → Existing "
     "worksheet → click cell A1 of the sheet with the same name (e.g. =Sales!$A$1) → OK.", 0),
    ("g) Check the Map sheet: every row FOUND? If not, type the real header (row 1 of that sheet) in the blue Override cell.", 0),
    ("h) Inputs: team letter, tax per round (check ZME12 on day 1), vendor per product.", 0),
    ("3. During the game (every game day, ~1-1.5 minutes)", None),
    ("Data → Refresh All (Ctrl+Alt+F5) → Dashboard to-do list → act: Prices (VK32) / Transfers (ZMB1B) / Buying (MD61-MD01-ME59N).", 0),
    ("Auto-refresh: Queries & Connections → right-click a query → Properties → Refresh every 1 minute (do it for each table).", 0),
    ("When a disruption is announced: set it on Inputs rows 68-80 at once, then read the Disruptions sheet.", 0),
    ("4. If something goes wrong", None),
    ("'Connection could not be refreshed' / login loop: Data → Get Data → Data Source Settings → select the URL → Edit "
     "Permissions → Credentials: Basic, re-enter user and password.", 0),
    ("A Map row says MISSING: the column has another name. Type the real header in Override. If SIM_ELAPSED_STEPS is "
     "missing, in Power Query add a custom column = ([SIM_ROUND]-1)*10+[SIM_STEP] named SIM_ELAPSED_STEPS.", 0),
    ("Numbers look like 0 everywhere: the team letter on Inputs must match your material codes (CC-T01 for team C).", 0),
    ("Data Breach: the feed now shows every team. This workbook still filters by our material codes; set 'our company "
     "code' (Inputs B9) for valuation/carbon, and open the Data Breach workbook for the competitor view.", 0),
    ("Refresh is slow: load fewer tables (Market and Carbon_Emissions are optional).", 0),
    ("5. Sources", None),
    ("ERPsim Lab. (2023). Logistics Sustainability game (Preset 3): Participant's job aid. HEC Montréal.", 0),
    ("ERPsim Lab. (2026). Logistics Sustainability game with disruptions [Slides]. HEC Montréal.", 0),
    ("Léger, P.-M., et al. (2026). ERPsim Logistics game: Participant's guide 2026-2027. HEC Montréal.", 0),
    ("HEC carbon tax schedule for the Cup (handoff): €0.10 in round 1, +€0.05 per round. Rehearsals used 0.10/0.10/0.15/0.15/0.20.", 0),
    ("ERPsim Lab. (2026). LO_Practive_Nov_25_2026 and West_Nov_25_8_PM [Rehearsal game exports]. HEC Montréal. "
     "Analysis: docs/DEMAND_PLANNING.md in the co-pilot folder.", 0),
]
r = 5
for text, lvl in lines:
    if lvl is None:
        r += 1
        put(S, (r, 2), text, font=Font(name=FONT, size=12, bold=True, color="2E6B5B"))
    else:
        put(S, (r, 2), "• " + text, align=WRAP)
        S.row_dimensions[r].height = 15 if len(text) < 120 else 29
    r += 1
r += 1
put(S, (r, 2), "Optional: Power Query code for one table (Data → Get Data → From Other Sources → Blank Query → Advanced Editor):",
    font=F_BOLD)
mcode = ('let\n    Source = OData.Feed("https://erpsiminabox.hec.ca:8001/odata/601", null, [Implementation = "2.0"]),\n'
         '    Sales = Source{[Name = "Sales", Signature = "table"]}[Data]\nin\n    Sales')
put(S, (r + 1, 2), mcode, font=Font(name="Consolas", size=9), align=WRAP)
S.row_dimensions[r + 1].height = 70

fonts_everywhere(wb)
for ws in wb.worksheets:
    ws.sheet_view.zoomScale = 90
wb.active = 0
wb.calculation.fullCalcOnLoad = True   # Excel recalculates every formula when the file opens
wb.save(OUT)
print("saved", OUT)
