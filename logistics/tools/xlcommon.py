"""Shared helpers for building the two Excel workbooks (styles, Map sheet, defined names, landing sheets)."""
from __future__ import annotations

import pandas as pd
from openpyxl.comments import Comment
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter as L
from openpyxl.workbook.defined_name import DefinedName

FONT = "Arial"
TEAL = "2E6B5B"
F_BASE = Font(name=FONT, size=10)
F_BOLD = Font(name=FONT, size=10, bold=True)
F_TITLE = Font(name=FONT, size=16, bold=True, color="1C2B33")
F_SUB = Font(name=FONT, size=10, italic=True, color="475467")
F_HEAD = Font(name=FONT, size=10, bold=True, color="FFFFFF")
F_INPUT = Font(name=FONT, size=10, color="0000FF")
F_LINK = Font(name=FONT, size=10, color="008000")
F_BIG = Font(name=FONT, size=15, bold=True, color="1C2B33")
F_SMALL = Font(name=FONT, size=8, color="667085")
F_WARN = Font(name=FONT, size=11, bold=True, color="7A2E0E")
FILL_HEAD = PatternFill("solid", fgColor=TEAL)
FILL_SECTION = PatternFill("solid", fgColor="D9E7E2")
FILL_INPUT = PatternFill("solid", fgColor="FFF2CC")
FILL_KEY = PatternFill("solid", fgColor="FFFF00")
FILL_TILE = PatternFill("solid", fgColor="F2F6F5")
FILL_WARN = PatternFill("solid", fgColor="FEF0C7")
FILL_GREY = PatternFill("solid", fgColor="F2F4F7")
THIN = Side(style="thin", color="D0D5DD")
BOX = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
WRAP = Alignment(wrap_text=True, vertical="top")
CENTER = Alignment(horizontal="center", vertical="center", wrap_text=True)

EUR2 = '"€"#,##0.00;-"€"#,##0.00;"-"'
EUR0 = '"€"#,##0;-"€"#,##0;"-"'
UNITS = '#,##0;-#,##0;"-"'
DEC1 = '#,##0.0;-#,##0.0;"-"'
PCT = '0.0%;-0.0%;"-"'
TAX = '"€"0.00'


def setw(ws, widths: dict):
    for col, w in widths.items():
        ws.column_dimensions[col].width = w


def title(ws, text, sub=None):
    ws["A1"] = text
    ws["A1"].font = F_TITLE
    if sub:
        ws["A2"] = sub
        ws["A2"].font = F_SUB


def section(ws, row, text, c1=1, c2=8):
    for c in range(c1, c2 + 1):
        ws.cell(row, c).fill = FILL_SECTION
    ws.cell(row, c1, text).font = F_BOLD


def header(ws, row, labels, c1=1, wrap=True):
    for i, lab in enumerate(labels):
        c = ws.cell(row, c1 + i, lab)
        c.font = F_HEAD
        c.fill = FILL_HEAD
        c.alignment = CENTER if wrap else Alignment(horizontal="center")
        c.border = BOX


def put(ws, ref, value, fmt=None, font=None, fill=None, align=None, border=False):
    c = ws[ref] if isinstance(ref, str) else ws.cell(*ref)
    c.value = value
    c.font = font or F_BASE
    if fmt:
        c.number_format = fmt
    if fill:
        c.fill = fill
    if align:
        c.alignment = align
    if border:
        c.border = BOX
    return c


def inp(ws, ref, value, fmt=None, key=False, note=None):
    c = put(ws, ref, value, fmt, F_INPUT, FILL_KEY if key else FILL_INPUT, border=True)
    if note:
        c.comment = Comment(note, "ERPsim Co-pilot")
    return c


def note(ws, ref, text):
    ws[ref].comment = Comment(text, "ERPsim Co-pilot")


def fonts_everywhere(wb):
    """Arial everywhere a font wasn't set (empty-styled cells)."""
    for ws in wb.worksheets:
        for row in ws.iter_rows():
            for c in row:
                if c.value is not None and (c.font is None or c.font.name in (None, "Calibri")):
                    f = c.font
                    c.font = Font(name=FONT, size=f.size or 10, bold=f.bold, italic=f.italic, color=f.color)


# --------------------------------------------------------------------------- Map sheet and names
def build_map(wb, spec: list, sheet_title="Map", explain=True):
    """spec: list of (table, field, meaning, [names to try], defined_name[, optional]). Returns {defined_name: map_cell}.
    An optional field may be absent from the feed (e.g. the current price list has no day): status "not in feed (OK)"."""
    ws = wb.create_sheet(sheet_title)
    title(ws, "Column map: where each field is found in the OData tables",
          "If a status says MISSING, type the real column header (exactly as in row 1 of that sheet) in the blue Override cell.")
    header(ws, 4, ["Table (sheet)", "Field", "What it is", "Names tried (in order)", "Override (type the real header)",
                   "Column #", "Status", "Name used in formulas"])
    setw(ws, {"A": 20, "B": 13, "C": 40, "D": 46, "E": 26, "F": 10, "G": 11, "H": 22})
    out = {}
    r = 5
    for item in spec:
        table, field, meaning, names, dname = item[:5]
        optional = len(item) > 5 and bool(item[5])
        put(ws, (r, 1), table, border=True)
        put(ws, (r, 2), field, border=True)
        put(ws, (r, 3), meaning, border=True)
        put(ws, (r, 4), ", ".join(names), border=True, align=WRAP)
        inp(ws, (r, 5), None)
        chain = "NA()"
        for n in reversed(names):
            chain = f'IFERROR(MATCH("{n}",\'{table}\'!$1:$1,0),{chain})'
        if optional:
            chain = f'IFERROR({chain},"-")'
        put(ws, (r, 6), f'=IF(E{r}<>"",IFERROR(MATCH(E{r},\'{table}\'!$1:$1,0),NA()),{chain})', border=True)
        put(ws, (r, 7), f'=IF(ISNUMBER(F{r}),"FOUND",' + ('"not in feed (OK)")' if optional else '"MISSING")'),
            border=True)
        put(ws, (r, 8), dname, border=True)
        wb.defined_names[dname] = DefinedName(dname, attr_text=f"INDEX('{table}'!$A:$CZ,0,{sheet_title}!$F${r})")
        out[dname] = f"{sheet_title}!$F${r}"
        r += 1
    put(ws, (r + 1, 1), "Missing fields:", font=F_BOLD)
    put(ws, (r + 1, 2), f'=COUNTIF(G5:G{r - 1},"MISSING")')
    wb.defined_names["MissingFields"] = DefinedName("MissingFields", attr_text=f"{sheet_title}!$B${r + 1}")
    from openpyxl.formatting.rule import CellIsRule
    ws.conditional_formatting.add(f"G5:G{r - 1}", CellIsRule(operator="equal", formula=['"MISSING"'],
                                                            fill=PatternFill("solid", fgColor="FEE4E2"),
                                                            font=Font(name=FONT, bold=True, color="B42318")))
    ws.conditional_formatting.add(f"G5:G{r - 1}", CellIsRule(operator="equal", formula=['"FOUND"'],
                                                            fill=PatternFill("solid", fgColor="D1FADF")))
    ws.freeze_panes = "A5"
    return out


def landing(wb, name: str, df: pd.DataFrame | None, why: str):
    """A sheet the OData query loads into (cell A1). Pre-filled with demo rows (DATA_SOURCE = SIMULATED)."""
    ws = wb.create_sheet(name)
    ws.sheet_properties.tabColor = "98A2B3"
    if df is None or df.empty:
        ws["A1"] = "(load the OData table here, at cell A1)"
        return ws
    ws.append(list(df.columns))
    for c in ws[1]:
        c.font = F_BOLD
    for row in df.itertuples(index=False):
        ws.append([None if (isinstance(v, float) and pd.isna(v)) else (v.item() if hasattr(v, "item") else v) for v in row])
    ws.freeze_panes = "A2"
    for i, col in enumerate(df.columns, start=1):
        ws.column_dimensions[L(i)].width = max(10, min(28, len(str(col)) + 2))
    ws["A1"].comment = Comment(f"{why}\n\nOData: load the '{name}' table HERE (Load To… → Table → Existing worksheet → "
                               f"={name}!$A$1). Before that, clear these demo rows (select all → Delete). Never delete "
                               "or rename this sheet: the formulas point to it.", "ERPsim Co-pilot")
    return ws
