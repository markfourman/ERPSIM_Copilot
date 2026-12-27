"""Build ERPsim_LogSust_DataBreach_Competitors.xlsx: the competitor view for the Data Breach disruptor."""
from __future__ import annotations

import sys

import pandas as pd
from openpyxl import Workbook
from openpyxl.formatting.rule import CellIsRule, ColorScaleRule, DataBarRule, FormulaRule
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter as L
from openpyxl.workbook.defined_name import DefinedName
from openpyxl.worksheet.datavalidation import DataValidation

from xlcommon import (BOX, CENTER, DEC1, EUR0, EUR2, F_BIG, F_BOLD, F_SMALL, F_SUB, F_WARN, FILL_TILE, FILL_WARN, FONT,
                      PCT, TAX, UNITS, WRAP, build_map, fonts_everywhere, header, inp, landing, note, put, section, setw,
                      title)

import os
from pathlib import Path
SRC = os.environ.get("BREACH_SRC", str(Path(__file__).resolve().parents[1] / "sample_data" / "demo_game_ALL_TEAMS_breach.xlsx"))
OUT = sys.argv[1] if len(sys.argv) > 1 else "ERPsim_LogSust_DataBreach_Competitors.xlsx"
PRODUCTS = [("T01", "Milk", 22.95), ("T02", "Cream", 72.07), ("T03", "Yoghurt", 25.85), ("T04", "Cheese", 82.68),
            ("T05", "Butter", 59.88), ("T06", "Ice Cream", 43.15)]
REG = [("N", "North", "03N", "N*"), ("S", "South", "03S", "S*"), ("W", "West", "03W", "W*")]
LETTERS = [chr(65 + i) for i in range(26)]
wb = Workbook()


def name(n, ref):
    wb.defined_names[n] = DefinedName(n, attr_text=ref)


start = wb.active
start.title = "START HERE"

# ============================================================================ Settings
G = wb.create_sheet("Settings")
title(G, "Settings (blue = you type)", "Check these when the Data Breach is announced.")
setw(G, {"A": 52, "B": 14, "C": 14, "D": 50})
rows = [("Our team letter", "E", None, "Material codes look like EE-T01."),
        ("Price window: average the last … days", 3, "0", "Prices move: keep it short."),
        ("Behaviour window: POs, trucks, suppliers over the last … days", 10, "0", ""),
        ("Carbon window: last … days", 5, "0", ""),
        ("Carbon tax now (€/kg)", 0.20, TAX, "Same as the Dashboard workbook (Economics B8)."),
        ("Orders per sales line (carbon estimate only)", 1, "0.00",
         "Copy Dashboard Economics B25. Only used for a team with no carbon rows."),
        ("Gap: flag when at least this share of rivals are out of stock", 0.5, PCT, "")]
for i, (lab, v, f, n_) in enumerate(rows):
    r = 4 + i
    put(G, (r, 1), lab, border=True)
    inp(G, (r, 2), v, f, key=i in (0, 4))
    put(G, (r, 4), n_, font=F_SMALL)
put(G, "A12", "Our team code", border=True)
put(G, "B12", "=REPT(UPPER(B4),2)", font=F_BOLD, border=True)
for n_, ref in (("Team", "Settings!$B$4"), ("PW", "Settings!$B$5"), ("BW", "Settings!$B$6"), ("CW", "Settings!$B$7"),
                ("Tax", "Settings!$B$8"), ("OPL", "Settings!$B$9"), ("GapShare", "Settings!$B$10"),
                ("TeamCode", "Settings!$B$12")):
    name(n_, ref)
section(G, 14, "Our price floor per product (copy from the Dashboard workbook: Economics column N)", 1, 4)
header(G, 15, ["Product", "Floor €"])
put(G, "D15", "Default = V04 cost + 1.2 kg × tax + €0.60 for PO, truck and order shares", font=F_SMALL)
for i, (k, n, c4) in enumerate(PRODUCTS):
    put(G, (16 + i, 1), n, font=F_BOLD, border=True)
    inp(G, (16 + i, 2), f"={c4}+1.2*Tax+0.6", EUR2)
name("Floors", "Settings!$B$16:$B$21")

# ============================================================================ Calc: one row per team
C = wb.create_sheet("Calc")
C.sheet_properties.tabColor = "98A2B3"
put(C, "A1", "Last day")
put(C, "B1", "=IF(IFERROR(MAX(S_DAY),0)>0,MAX(S_DAY),IFERROR(MAX(I_DAY),0))", font=F_BOLD)
put(C, "C1", "Active teams")
put(C, "D1", "=COUNTIF(C4:C29,1)", font=F_BOLD)
put(C, "E1", "Demo?")
put(C, "F1", '=ISNUMBER(MATCH("DATA_SOURCE",Sales!$1:$1,0))', font=F_BOLD)
put(C, "G1", "Stock day")
put(C, "H1", "=IFERROR(MAX(I_DAY),LastDay)", font=F_BOLD)   # latest opening balance (tagged for the next day)
name("StockDay", "Calc!$H$1")
name("LastDay", "Calc!$B$1"), name("NActive", "Calc!$D$1"), name("IsDemo", "Calc!$F$1")
cols = ["team", "code", "active", "units", "value", "cost", "units_cen", "uN", "uS", "uW", "stock", "out_reg",
        "po_days", "q04", "q08", "trucks", "lines_reg", "lines_cen", "units_cw", "buy_cw04", "buy_cw08", "po_days_cw",
        "trucks_cw", "val", "rank_basis", "kg_cw", "rkg", "rpv"]
cols += [f"p_{k}" for k, *_ in PRODUCTS] + [f"q_{k}" for k, *_ in PRODUCTS] + [f"rp_{k}" for k, *_ in PRODUCTS]
CI = {c: i + 1 for i, c in enumerate(cols)}
header(C, 3, cols)
win = lambda w: f'S_DAY,">"&LastDay-{w},S_DAY,"<="&LastDay'
for i, t in enumerate(LETTERS):
    r = 4 + i
    code = f"$B{r}"
    pat = f'{code}&"-*"'
    g = lambda e: f"=IF($C{r}=0,0,IFERROR({e},0))"
    put(C, (r, CI["team"]), t)
    put(C, (r, CI["code"]), f"=REPT(A{r},2)")
    put(C, (r, CI["active"]), f"=IF(IFERROR(COUNTIF(S_MAT,{pat}),0)>0,1,0)")
    put(C, (r, CI["units"]), g(f"SUMIFS(S_QTY,S_MAT,{pat},{win('PW')})"))
    put(C, (r, CI["value"]), g(f"SUMIFS(S_VAL,S_MAT,{pat},{win('PW')})"))
    put(C, (r, CI["cost"]), g(f"SUMIFS(S_COST,S_MAT,{pat},{win('PW')})"))
    put(C, (r, CI["units_cen"]), f"={L(CI['units'])}{r}-" + "-".join(
        f'IF($C{r}=0,0,IFERROR(SUMIFS(S_QTY,S_MAT,{pat},{win("PW")},S_LOC,"{loc}"),0))' for _k, _n, loc, _w in REG))
    for rk, rn, loc, wild in REG:
        put(C, (r, CI["u" + rk]), g(f'SUMIFS(S_QTY,S_MAT,{pat},{win("PW")},S_AREA,"{wild}")'))
    put(C, (r, CI["stock"]), g(f"SUMIFS(I_STOCK,I_MAT,{pat},I_DAY,StockDay)"))
    put(C, (r, CI["out_reg"]), g(f'COUNTIFS(I_MAT,{pat},I_DAY,StockDay,I_LOC,"03?",I_STOCK,0)'))
    days_bw = "+".join(f"IF(COUNTIFS(P_MAT,{pat},P_DAY,LastDay-{d})>0,1,0)" for d in range(10))
    put(C, (r, CI["po_days"]), g(days_bw))
    put(C, (r, CI["q04"]), g(f'SUMIFS(P_QTY,P_MAT,{pat},P_VENDOR,"V04",P_DAY,">"&LastDay-BW)'))
    put(C, (r, CI["q08"]), g(f'SUMIFS(P_QTY,P_MAT,{pat},P_VENDOR,"V08",P_DAY,">"&LastDay-BW)'))
    trucks = "+".join(f'IF(COUNTIFS(T_MAT,{pat},T_DAY,LastDay-{d},T_LOC,"{loc}")>0,1,0)'
                      for d in range(10) for _k, _n, loc, _w in REG)
    put(C, (r, CI["trucks"]), g(trucks))
    put(C, (r, CI["lines_reg"]), g(f'COUNTIFS(S_MAT,{pat},{win("CW")},S_LOC,"03?")'))
    put(C, (r, CI["lines_cen"]), g(f'COUNTIFS(S_MAT,{pat},{win("CW")})-COUNTIFS(S_MAT,{pat},{win("CW")},S_LOC,"03?")'))
    put(C, (r, CI["units_cw"]), g(f"SUMIFS(S_QTY,S_MAT,{pat},{win('CW')})"))
    put(C, (r, CI["buy_cw04"]), g(f'SUMIFS(P_QTY,P_MAT,{pat},P_VENDOR,"V04",P_DAY,">"&LastDay-CW)'))
    put(C, (r, CI["buy_cw08"]), g(f'SUMIFS(P_QTY,P_MAT,{pat},P_VENDOR,"V08",P_DAY,">"&LastDay-CW)'))
    put(C, (r, CI["po_days_cw"]), g("+".join(f"IF(COUNTIFS(P_MAT,{pat},P_DAY,LastDay-{d})>0,1,0)" for d in range(5))))
    put(C, (r, CI["trucks_cw"]), g("+".join(f'IF(COUNTIFS(T_MAT,{pat},T_DAY,LastDay-{d},T_LOC,"{loc}")>0,1,0)'
                                          for d in range(5) for _k, _n, loc, _w in REG)))
    put(C, (r, CI["val"]), f'=IF($C{r}=0,"",IFERROR(AVERAGEIFS(C_VAL,C_COMP,Teams!$C${6 + i},C_DAY,_xlfn.MAXIFS(C_DAY,C_COMP,Teams!$C${6 + i})),""))')
    put(C, (r, CI["kg_cw"]), g(f'SUMIFS(E_KG,E_COMP,Teams!$C${6 + i},E_DAY,">"&LastDay-CW,E_DAY,"<="&LastDay)'))
    put(C, (r, CI["rkg"]), f'=IF(OR($C{r}=0,$A{r}=Team),"",Teams!$Q${6 + i})')
    put(C, (r, CI["rpv"]), f'=IF(OR($C{r}=0,$A{r}=Team),"",Teams!$I${6 + i})')
    put(C, (r, CI["rank_basis"]), f'=IF($C{r}=0,"",IF(ISNUMBER({L(CI["val"])}{r}),{L(CI["val"])}{r},{L(CI["value"])}{r}-{L(CI["cost"])}{r}))')
    for k, n, c4 in PRODUCTS:
        mat = f'{code}&"-{k}"'
        q = f"IF($C{r}=0,0,IFERROR(SUMIFS(S_QTY,S_MAT,{mat},{win('PW')}),0))"
        v = f"IF($C{r}=0,0,IFERROR(SUMIFS(S_VAL,S_MAT,{mat},{win('PW')}),0))"
        put(C, (r, CI[f"q_{k}"]), f"={q}")
        put(C, (r, CI[f"p_{k}"]), f'=IF({L(CI[f"q_{k}"])}{r}>0,{v}/{L(CI[f"q_{k}"])}{r},"")')
        put(C, (r, CI[f"rp_{k}"]), f'=IF($A{r}=Team,"",{L(CI[f"p_{k}"])}{r})')
for c in range(1, len(cols) + 1):
    C.column_dimensions[L(c)].width = 10
C.freeze_panes = "C4"
cref = lambda col, r: f"Calc!${L(CI[col])}${r}"
crng = lambda col: f"Calc!${L(CI[col])}$4:${L(CI[col])}$29"
OUR = 'MATCH(Team,Calc!$A$4:$A$29,0)'
name("OurRow", f"Settings!$B$13")
put(G, "A13", "Our row in the team list", border=True)
put(G, "B13", f"={OUR}", "0", border=True)

# ============================================================================ Teams sheet
T = wb.create_sheet("Teams")
title(T, "Teams: how each one plays (Data Breach view)",
      "Only teams with sales in the feed show numbers. Ours is highlighted. Valuation needs the company column: if it "
      "shows blank, type how each team appears in that column (column C).")
setw(T, {"A": 7, "B": 8, "C": 11, "D": 14, "E": 7, "F": 10, "G": 10, "H": 10, "I": 11, "J": 12, "K": 8, "L": 8, "M": 8,
         "N": 9, "O": 10, "P": 9, "Q": 11, "R": 10, "S": 11, "T": 12})
header(T, 5, ["Team", "Active", "Company key", "Valuation €", "Rank", "Units /day", "Revenue share",
              "Gross margin %", "Price vs ours", "Main-warehouse share", "North", "South", "West", "V08 share",
              "Days with a PO (10d)", "Trucks (10d)", "kg CO2e /unit (5 days)", "Stock now", "Regional stock-outs",
              "Carbon source"])
for i, t in enumerate(LETTERS):
    r, cr = 6 + i, 4 + i
    act = cref("active", cr)
    put(T, (r, 1), t, font=F_BOLD, border=True)
    put(T, (r, 2), f'=IF({act}=1,"yes","")', border=True)
    inp(T, (r, 3), f'=A{r}&"*"')
    put(T, (r, 4), f"={cref('val', cr)}", EUR0, border=True)
    put(T, (r, 5), f'=IF({act}=1,IFERROR(RANK({cref("rank_basis", cr)},{crng("rank_basis")},0),""),"")', "0", border=True)
    units = cref("units", cr)
    put(T, (r, 6), f'=IF({act}=1,{units}/PW,"")', UNITS, border=True)
    put(T, (r, 7), f'=IF({act}=1,IFERROR({cref("value", cr)}/SUM({crng("value")}),""),"")', PCT, border=True)
    put(T, (r, 8), f'=IF({act}=1,IFERROR(({cref("value", cr)}-{cref("cost", cr)})/{cref("value", cr)},""),"")', PCT, border=True)
    rel = "+".join(f'IFERROR({cref("p_" + k, cr)}/INDEX({crng("p_" + k)},OurRow)-1,0)' for k, *_ in PRODUCTS)
    cnt = "+".join(f'IF(AND(ISNUMBER({cref("p_" + k, cr)}),ISNUMBER(INDEX({crng("p_" + k)},OurRow))),1,0)' for k, *_ in PRODUCTS)
    put(T, (r, 9), f'=IF({act}=1,IFERROR(({rel})/({cnt}),""),"")', PCT, border=True)
    put(T, (r, 10), f'=IF({act}=1,IFERROR({cref("units_cen", cr)}/{units},""),"")', PCT, border=True)
    for j, (rk, *_x) in enumerate(REG):
        put(T, (r, 11 + j), f'=IF({act}=1,IFERROR({cref("u" + rk, cr)}/{units},""),"")', PCT, border=True)
    put(T, (r, 14), f'=IF({act}=1,IFERROR({cref("q08", cr)}/({cref("q04", cr)}+{cref("q08", cr)}),""),"")', PCT, border=True)
    put(T, (r, 15), f'=IF({act}=1,{cref("po_days", cr)},"")', "0", border=True)
    put(T, (r, 16), f'=IF({act}=1,{cref("trucks", cr)},"")', "0", border=True)
    kg = (f'({cref("buy_cw04", cr)}*1.2+{cref("buy_cw08", cr)}*0.8'
          f'+{cref("po_days_cw", cr)}*(100*(1-N(N{r}))+400*N(N{r}))+{cref("trucks_cw", cr)}*50'
          f'+{cref("lines_reg", cr)}*75*OPL+{cref("lines_cen", cr)}*300*OPL+200*CW)')
    kgg = cref("kg_cw", cr)
    put(T, (r, 17), f'=IF({act}=1,IFERROR(IF({kgg}>0,{kgg},{kg})/{cref("units_cw", cr)},""),"")', "0.00", border=True)
    put(T, (r, 20), f'=IF({act}=1,IF({kgg}>0,"game table","estimate"),"")', border=True)
    put(T, (r, 18), f'=IF({act}=1,{cref("stock", cr)},"")', UNITS, border=True)
    put(T, (r, 19), f'=IF({act}=1,{cref("out_reg", cr)},"")', "0", border=True)
T.conditional_formatting.add("A6:T31", FormulaRule(formula=['$A6=Team'], fill=PatternFill("solid", fgColor="D1FADF"),
                                                  font=Font(name=FONT, bold=True)))
T.conditional_formatting.add("A6:T31", FormulaRule(formula=['$B6=""'], font=Font(name=FONT, color="98A2B3")))
T.conditional_formatting.add("Q6:Q31", ColorScaleRule(start_type="min", start_color="D1FADF", end_type="max", end_color="FEE4E2"))
T.conditional_formatting.add("F6:F31", DataBarRule(start_type="num", start_value=0, end_type="max", color="7FB8A4"))
note(T, "Q5", "Game carbon table (Carbon_Emissions) for the last 5 days ÷ units sold in those days, matched on the "
              "company key in column C. If a team has no carbon rows, an estimate from its POs, trucks, sales lines "
              "and overhead is used instead (base Job Aid values; column T says which). Lower = greener = customers "
              "pay a little more (guide p.20).")
note(T, "C5", "How each team appears in the company column. Default 'letter*' matches real codes like C4 "
              "(practice Nov 25). Change only if Valuation shows blank.")
T.freeze_panes = "B6"

# ============================================================================ Prices by team
PB = wb.create_sheet("Prices by team")
title(PB, "Average price each team sold at (last price window), and units per day", "Blank = no sales of that product.")
setw(PB, {"A": 8})
header(PB, 4, ["Team"] + [f"{n} €" for _k, n, _c in PRODUCTS])
header(PB, 4, [f"{n} /day" for _k, n, _c in PRODUCTS], c1=9)
PB.column_dimensions["H"].width = 3
for i, t in enumerate(LETTERS):
    r, cr = 5 + i, 4 + i
    put(PB, (r, 1), t, font=F_BOLD, border=True)
    for j, (k, n, c4) in enumerate(PRODUCTS):
        put(PB, (r, 2 + j), f'=IF({cref("active", cr)}=1,{cref("p_" + k, cr)},"")', EUR2, border=True)
        put(PB, (r, 9 + j), f'=IF({cref("active", cr)}=1,{cref("q_" + k, cr)}/PW,"")', UNITS, border=True)
for c in range(2, 15):
    PB.column_dimensions[L(c)].width = 12
PB.conditional_formatting.add("A5:N30", FormulaRule(formula=['$A5=Team'], fill=PatternFill("solid", fgColor="D1FADF"),
                                                   font=Font(name=FONT, bold=True)))
for j in range(6):
    col = L(2 + j)
    PB.conditional_formatting.add(f"{col}5:{col}30", ColorScaleRule(start_type="min", start_color="D1FADF",
                                                                    mid_type="percentile", mid_value=50, mid_color="FFFFFF",
                                                                    end_type="max", end_color="FEE4E2"))
PB.freeze_panes = "B5"

# ============================================================================ Board
B = wb.create_sheet("Board", 1)
B.sheet_view.showGridLines = False
setw(B, {"A": 16, "B": 12, "C": 12, "D": 12, "E": 12, "F": 12, "G": 12, "H": 12, "I": 12, "J": 12, "K": 70})
put(B, "A1", '="Data Breach board · Team "&Team&" vs "&(NActive-1)&" rivals · day "&LastDay', font=Font(name=FONT, size=16, bold=True))
put(B, "A2", '="Prices over the last "&PW&" days · behaviour over "&BW&" days · our rank: "&IFERROR(INDEX(Teams!$E$6:$E$31,OurRow),"—")&'
             '" of "&NActive&" (by valuation, else gross profit)"', font=F_SUB)
put(B, "A3", '=IF(NActive<=1,"Only one team in the feed: no Data Breach yet (or the team letter on Settings is wrong)."&'
             'IF(IsDemo," Demo data loaded.",""),IF(IsDemo,"SIMULATED DEMO DATA (all-teams demo game). Clear the grey '
             'sheets and load the breached OData feed.","Breached feed loaded: "&NActive&" teams. They can see our data too."))',
    font=F_WARN)
B.merge_cells("A3:K3")
B.conditional_formatting.add("A3", FormulaRule(formula=['LEFT($A$3,8)<>"Breached"'], fill=FILL_WARN))
section(B, 5, "Prices: where do we sit?", 1, 11)
header(B, 6, ["Product", "Our price €", "Rivals median €", "Cheapest €", "Cheapest team", "Dearest €", "Our floor €",
              "Us vs median", "Rivals units /day", "Our share", "What to do"])
for i, (k, n, c4) in enumerate(PRODUCTS):
    r = 7 + i
    prng = crng("p_" + k)
    put(B, (r, 1), n, font=F_BOLD, border=True)
    put(B, (r, 2), f'=IFERROR(INDEX({prng},OurRow),"")', EUR2, border=True)
    # rivals: every active team except ours (price blank when no sales)
    rrng = crng("rp_" + k)
    put(B, (r, 3), f'=IFERROR(MEDIAN({rrng}),"")', EUR2, border=True)
    put(B, (r, 4), f'=IFERROR(SMALL({rrng},1),"")', EUR2, border=True)
    put(B, (r, 5), f'=IFERROR(INDEX(Calc!$A$4:$A$29,MATCH(D{r},{rrng},0)),"")', border=True)
    put(B, (r, 6), f'=IFERROR(LARGE({rrng},1),"")', EUR2, border=True)
    put(B, (r, 7), f"=INDEX(Floors,{i + 1})", EUR2, border=True)
    put(B, (r, 8), f'=IFERROR(B{r}/C{r}-1,"")', PCT, border=True)
    qrng = crng("q_" + k)
    put(B, (r, 9), f'=(SUM({qrng})-IFERROR(INDEX({qrng},OurRow),0))/PW', UNITS, border=True)
    put(B, (r, 10), f'=IFERROR(INDEX({qrng},OurRow)/SUM({qrng}),"")', PCT, border=True)
    put(B, (r, 11), f'=IF(B{r}="","We had no sales of it",IF(AND(ISNUMBER(D{r}),D{r}<G{r}),"Team "&E{r}&" sells at €"&TEXT(D{r},"0.00")&'
                    f'", below our floor: don\'t follow (they lose money, or let them run out). ","")&IF(H{r}>0.05,"We are "&'
                    f'TEXT(H{r},"0%")&" above the median: if our units slip, step down €0.50-1; if we still sell out, stay.",'
                    f'IF(H{r}<-0.03,"We are "&TEXT(-H{r},"0%")&" below the median: room to raise €0.50-1.","In the pack: hold.")))',
        align=WRAP, border=True)
    B.row_dimensions[r].height = 30
note(B, "C6", "Median of the rivals' average sold prices (our team left out, teams with no sales of it left out). "
              "'Prices by team' shows every team.")
for rr in range(7, 13):
    for cc in range(1, 12):
        cell = B.cell(rr, cc)
        cell.alignment = Alignment(horizontal=cell.alignment.horizontal, vertical="center",
                                   wrap_text=cell.alignment.wrap_text)
B.conditional_formatting.add("H7:H12", ColorScaleRule(start_type="num", start_value=-0.1, start_color="D1FADF",
                                                      mid_type="num", mid_value=0, mid_color="FFFFFF",
                                                      end_type="num", end_value=0.1, end_color="FEE4E2"))

section(B, 14, "Gaps: how many rivals are OUT of stock in each region today", 1, 11)
header(B, 15, ["Product", "North", "South", "West"])
header(B, 15, ["Rival units/day N", "Rival units/day S", "Rival units/day W"], c1=6)
header(B, 15, ["Read it like this"], c1=11)
put(B, "K16", "A high count = customers there have fewer choices: keep ours stocked (raise that pull target) and "
              "consider +€0.50-1. Counts rival rows with zero opening stock today.", align=WRAP)
B.merge_cells("K16:K21")
for i, (k, n, c4) in enumerate(PRODUCTS):
    r = 16 + i
    put(B, (r, 1), n, font=F_BOLD, border=True)
    for j, (rk, rn, loc, wild) in enumerate(REG):
        allz = f'IFERROR(COUNTIFS(I_MAT,"*-{k}",I_DAY,StockDay,I_LOC,"{loc}",I_STOCK,0),0)'
        ourz = f'IFERROR(COUNTIFS(I_MAT,TeamCode&"-{k}",I_DAY,StockDay,I_LOC,"{loc}",I_STOCK,0),0)'
        put(B, (r, 2 + j), f"={allz}-{ourz}", "0", border=True)
        allq = f'IFERROR(SUMIFS(S_QTY,S_MAT,"*-{k}",S_AREA,"{wild}",S_DAY,">"&LastDay-PW),0)'
        ourq = f'IFERROR(SUMIFS(S_QTY,S_MAT,TeamCode&"-{k}",S_AREA,"{wild}",S_DAY,">"&LastDay-PW),0)'
        put(B, (r, 6 + j), f"=({allq}-{ourq})/PW", UNITS, border=True)
B.conditional_formatting.add("B16:D21", FormulaRule(formula=["AND(B16>=2,B16>=GapShare*(NActive-1))"],
                                                    fill=PatternFill("solid", fgColor="FEE4E2"),
                                                    font=Font(name=FONT, bold=True, color="B42318")))

section(B, 23, "Countermeasures (rules of thumb: you decide)", 1, 11)
cm = [
    '=IFERROR(IF(INDEX(Teams!$E$6:$E$31,OurRow)=1,"We lead. Protect it: don\'t start a price war; watch who is closest.",'
    '"Leader: Team "&INDEX(Teams!$A$6:$A$31,MATCH(1,Teams!$E$6:$E$31,0))&" · margin "&TEXT(INDEX(Teams!$H$6:$H$31,MATCH(1,Teams!$E$6:$E$31,0)),"0%")&'
    '" (ours "&TEXT(INDEX(Teams!$H$6:$H$31,OurRow),"0%")&") · prices "&TEXT(INDEX(Teams!$I$6:$I$31,MATCH(1,Teams!$E$6:$E$31,0)),"+0%;-0%")&'
    '" vs ours · V08 "&TEXT(INDEX(Teams!$N$6:$N$31,MATCH(1,Teams!$E$6:$E$31,0)),"0%")&" · main-warehouse sales "&'
    'TEXT(INDEX(Teams!$J$6:$J$31,MATCH(1,Teams!$E$6:$E$31,0)),"0%")&"."),"")',
    '=IFERROR(IF(INDEX(Teams!$Q$6:$Q$31,OurRow)>1.15*MEDIAN(Calc!$' + L(CI["rkg"]) + '$4:$' + L(CI["rkg"]) + '$29),"Rivals are greener: their median is "&'
    'TEXT(MEDIAN(Calc!$' + L(CI["rkg"]) + '$4:$' + L(CI["rkg"]) + '$29),"0.0")&" vs our "&TEXT(INDEX(Teams!$Q$6:$Q$31,OurRow),"0.0")&'
    '" kg CO2e per unit sold. Customers pay a little more for greener firms: cut central orders, trucks and POs first.",'
    'IF(INDEX(Teams!$Q$6:$Q$31,OurRow)<0.87*MEDIAN(Calc!$' + L(CI["rkg"]) + '$4:$' + L(CI["rkg"]) + '$29),"We are greener than most: "&'
    'TEXT(INDEX(Teams!$Q$6:$Q$31,OurRow),"0.0")&" vs their median "&TEXT(MEDIAN(Calc!$' + L(CI["rkg"]) + '$4:$' + L(CI["rkg"]) + '$29),"0.0")&'
    '" kg CO2e per unit: a small edge on price, keep it.","Carbon per unit is close to the rivals\' median ("&TEXT(INDEX(Teams!$Q$6:$Q$31,OurRow),"0.0")&'
    '" vs "&TEXT(MEDIAN(Calc!$' + L(CI["rkg"]) + '$4:$' + L(CI["rkg"]) + '$29),"0.0")&" kg): no edge either way.")),"")',
    '=IF(SUMPRODUCT(--(B16:D21>=2),--(B16:D21>=GapShare*(NActive-1)))>0,"Gaps: "&SUMPRODUCT(--(B16:D21>=2),--(B16:D21>=GapShare*(NActive-1)))&'
    '" product-region cells where most rivals are out of stock (red above). Keep ours stocked there.","No big stock gaps among rivals today.")',
    '=IFERROR(IF(MIN(RPV)<0,"Most aggressive on price: Team "&INDEX(Calc!$A$4:$A$29,MATCH(MIN(RPV),RPV,0))&" ("&'
    'TEXT(MIN(RPV),"+0%;-0%")&" vs us on average). If they sell below our floor, let them: they lose money.",'
    '"No rival undercuts us on average: we are the cheapest or level."),"")'.replace("RPV", crng("rpv")),
    '="They can see our prices and suppliers too: expect copying. Small, frequent steps are harder to read than one big move."',
]
for i, f in enumerate(cm):
    r = 24 + i
    f = '=IF(NActive<=1,"",' + f[1:] + ')'
    put(B, (r, 1), f, align=WRAP)
    B.merge_cells(start_row=r, start_column=1, end_row=r, end_column=11)
    B.row_dimensions[r].height = 20
section(B, 30, "Top 5 by valuation (or gross profit)", 1, 11)
header(B, 31, ["Rank", "Team", "Valuation / gross profit €", "Units /day", "Gross margin %", "Price vs ours",
               "V08 share", "Main-warehouse share", "kg CO2e /unit", "Trucks (10d)"])
for i in range(5):
    r = 32 + i
    put(B, (r, 1), i + 1, "0", border=True)
    m = f"MATCH({i + 1},Teams!$E$6:$E$31,0)"
    put(B, (r, 2), f'=IFERROR(INDEX(Teams!$A$6:$A$31,{m}),"")', font=F_BOLD, border=True)
    put(B, (r, 3), f'=IFERROR(INDEX({crng("rank_basis")},{m}),"")', EUR0, border=True)
    for j, col in enumerate("FHINJQP"):
        fmt = [UNITS, PCT, PCT, PCT, PCT, "0.00", "0"][j]
        put(B, (r, 4 + j), f'=IFERROR(INDEX(Teams!${col}$6:${col}$31,{m}),"")', fmt, border=True)
B.conditional_formatting.add("A32:J36", FormulaRule(formula=['$B32=Team'], fill=PatternFill("solid", fgColor="D1FADF")))
B.freeze_panes = "A5"

# ============================================================================ Map + landing
spec = [
    ("Sales", "day", "Game day", ["SIM_ELAPSED_STEPS"], "S_DAY"),
    ("Sales", "material", "Material code (team prefix: AA-T01 = team A)", ["MATERIAL_NUMBER", "MATERIAL", "Material"], "S_MAT"),
    ("Sales", "area", "Customer region", ["AREA", "REGION", "Area"], "S_AREA"),
    ("Sales", "location", "Shipped from", ["STORAGE_LOCATION", "LOCATION", "Location"], "S_LOC"),
    ("Sales", "quantity", "Units", ["QUANTITY", "Quantity"], "S_QTY"),
    ("Sales", "value", "Revenue", ["NET_VALUE", "VALUE", "Net Value"], "S_VAL"),
    ("Sales", "cost", "Cost of goods", ["COST", "COGS", "Cost"], "S_COST"),
    ("Inventory", "day", "Game day", ["SIM_ELAPSED_STEPS"], "I_DAY"),
    ("Inventory", "material", "Material code", ["MATERIAL_NUMBER", "MATERIAL"], "I_MAT"),
    ("Inventory", "location", "Storage location", ["STORAGE_LOCATION", "LOCATION"], "I_LOC"),
    ("Inventory", "stock", "Opening stock", ["INVENTORY_OPENING_BALANCE", "STOCK", "INVENTORY"], "I_STOCK"),
    ("Purchase_Orders", "day", "PO day", ["SIM_ELAPSED_STEPS"], "P_DAY"),
    ("Purchase_Orders", "material", "Material code", ["MATERIAL_NUMBER", "MATERIAL"], "P_MAT"),
    ("Purchase_Orders", "vendor", "V04 / V08", ["VENDOR", "SUPPLIER"], "P_VENDOR"),
    ("Purchase_Orders", "quantity", "Units ordered", ["QUANTITY", "ORDER_QUANTITY"], "P_QTY"),
    ("Stock_Transfers", "day", "Truck day", ["SIM_ELAPSED_STEPS"], "T_DAY"),
    ("Stock_Transfers", "material", "Material code", ["MATERIAL_NUMBER", "MATERIAL"], "T_MAT"),
    ("Stock_Transfers", "location", "Destination", ["RECEIVING_STORAGE_LOCATION", "TO_STORAGE_LOCATION", "STORAGE_LOCATION"], "T_LOC"),
    ("Company_Valuation", "day", "Game day", ["SIM_ELAPSED_STEPS"], "C_DAY"),
    ("Company_Valuation", "valuation", "Valuation", ["COMPANY_VALUATION"], "C_VAL"),
    ("Company_Valuation", "company", "Company code (which team)", ["COMPANY_CODE", "COMPANY", "COMPANYCODE"], "C_COMP"),
    ("Carbon_Emissions", "day", "Game day (this table says SIM_ELAPSED_STEP)", ["SIM_ELAPSED_STEP", "SIM_ELAPSED_STEPS"], "E_DAY"),
    ("Carbon_Emissions", "company", "Company code (which team)", ["COMPANY_CODE", "COMPANY", "COMPANYCODE"], "E_COMP"),
    ("Carbon_Emissions", "kg", "kg CO2e", ["TOTAL_CO2E_EMISSIONS", "TOTAL_CO2_EMISSIONS", "CO2E_KG", "CO2E", "CARBON_KG", "EMISSIONS"], "E_KG"),
]
build_map(wb, spec)
demo = {n: pd.read_excel(SRC, sheet_name=n, dtype={"STORAGE_LOCATION": str})
        for n in ("Sales", "Inventory", "Purchase_Orders", "Stock_Transfers", "Company_Valuation", "Carbon_Emissions")}
why = {"Sales": "All teams' sales lines.", "Inventory": "All teams' opening stock per location.",
       "Purchase_Orders": "All teams' POs.", "Stock_Transfers": "All teams' trucks.",
       "Company_Valuation": "All teams' valuation (if the company column exists).",
       "Carbon_Emissions": "All teams' carbon lines (older servers call it Carbon_Operations)."}
for n, df in demo.items():
    landing(wb, n, df, why[n])

# ============================================================================ START HERE
S = start
S.sheet_view.showGridLines = False
setw(S, {"A": 4, "B": 120})
put(S, "B1", "ERPsim Logistics Sustainability: Data Breach competitor workbook", font=Font(name=FONT, size=18, bold=True))
put(S, "B2", "Use only when the Data Breach disruptor is announced (deck slide 18: 'OData views: own team's data → all "
             "teams' data'). It is part of the game: every team gets the same view, and they see ours.", font=F_SUB,
    align=WRAP)
put(S, "B3", '=IF(IsDemo,"⚠ This file holds a SIMULATED all-teams demo game. Clear the grey sheets before loading the real feed.",'
             '"Breached feed loaded: day "&LastDay&", "&NActive&" teams.")', font=F_WARN)
steps = [
    ("The 2-minute switch", None),
    ("1) Settings: our team letter, tax now, and our floors (copy Economics column N from the Dashboard workbook).", 0),
    ("2) Clear the demo rows on each grey sheet (Sales, Inventory, Purchase_Orders, Stock_Transfers, Company_Valuation, "
     "Carbon_Emissions): Ctrl+A → Delete. Keep the sheets.", 0),
    ("3) Data → Get Data → From Other Sources → From OData Feed → the same URL as the Dashboard workbook → Basic login → "
     "Navigator: tick the 6 tables → Load To… → Only Create Connection.", 0),
    ("4) Queries & Connections: right-click each → Load To… → Table → Existing worksheet → =<same sheet name>!$A$1.", 0),
    ("5) Map sheet: everything FOUND? Board sheet: read it top to bottom. Refresh All every few game days.", 0),
    ("Faster option: if the Dashboard workbook already loads these tables, copy each grey sheet's data here (paste values at A1).", 0),
    ("What to look at", None),
    ("Board → Prices: where we sit vs the median, who sells below our floor (don't follow them).", 0),
    ("Board → Gaps: regions where most rivals are out of stock: keep ours stocked there and consider +€0.50-1.", 0),
    ("Board → Countermeasures and Top 5: what the leader does differently (margin, V08 share, main-warehouse sales, trucks).", 0),
    ("Teams: every team's behaviour. Prices by team: every team's average price per product.", 0),
    ("Limits", None),
    ("Teams are identified by the material-code prefix (AA-T01 = team A). Valuation and carbon need a company column "
     "in Company_Valuation and Carbon_Emissions; set each team's key on the Teams sheet (column C) if they show blank.", 0),
    ("Carbon per unit comes from the game's carbon table. If a team has no carbon rows, the sheet falls back to an "
     "estimate (Teams column T says which): use the estimate to rank teams, not as an exact figure.", 0),
    ("Rules of thumb, not orders: the team decides. The co-pilot app's Competitors tab shows the same view with more detail.", 0),
]
r = 5
for text, lvl in steps:
    if lvl is None:
        r += 1
        put(S, (r, 2), text, font=Font(name=FONT, size=12, bold=True, color="2E6B5B"))
    else:
        put(S, (r, 2), "• " + text, align=WRAP)
        S.row_dimensions[r].height = 15 if len(text) < 120 else 29
    r += 1

fonts_everywhere(wb)
for ws in wb.worksheets:
    ws.sheet_view.zoomScale = 90
    if ws.title in ("START HERE", "Board", "Teams", "Prices by team", "Settings"):
        ws.page_setup.orientation = "landscape"
        ws.sheet_properties.pageSetUpPr.fitToPage = True
        ws.page_setup.fitToWidth = 1
        ws.page_setup.fitToHeight = 0
wb.active = 0
wb.calculation.fullCalcOnLoad = True   # Excel recalculates every formula when the file opens
wb.save(OUT)
print("saved", OUT)
