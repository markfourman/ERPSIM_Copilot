"""Find the columns we need in whatever the OData feed calls them, and tidy every table into one shape.

Names follow the ERPsim OData reference guides (Simulation and Analytics services, revision 12, Sept 2025), then
older or alternative names. The Logistics feed itself is checked at the Dec 1 practice. If a real name differs,
add it in config.yaml:
    columns:
      Sales:
        qty: QUANTITY_SOLD
The Schema tab shows what was found and what is missing.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .config import NAME_TO_KEY, REGIONS, Settings

# Tables we read. Several have older/newer names on different ERPsim versions.
ENTITY_ALIASES = {
    "Company_Valuation": ["Company_Valuation"],
    "Sales": ["Sales"],
    "Inventory": ["Inventory"],
    "Purchase_Orders": ["Purchase_Orders"],
    "Stock_Transfers": ["Stock_Transfers"],
    "Pricing_Conditions": ["Pricing_Conditions", "Current_Pricing_Conditions"],
    "Carbon_Emissions": ["Carbon_Emissions", "Carbon_Operations"],
    "Market": ["Market"],
    "Independent_Requirements": ["Independent_Requirements"],
    "Current_Suppliers_Prices": ["Current_Suppliers_Prices", "Suppliers_Prices"],
    "Financial_Postings": ["Financial_Postings"],
    "Goods_Movements": ["Goods_Movements"],
    "Current_Game_Rules": ["Current_Game_Rules"],
}
ENTITIES = list(ENTITY_ALIASES)
REQUIRED = ["Company_Valuation", "Sales", "Inventory"]

_DAY = ["SIM_ELAPSED_STEPS", "SIM_ELAPSED_STEP", "ELAPSED_STEPS", "GAME_DAY"]   # Carbon_Emissions: ..._STEP
_ROUND = ["SIM_ROUND", "SIMULATION_ROUND", "ROUND", "Simulation Round"]   # Financial_Postings: SIMULATION_*
_STEP = ["SIM_STEP", "SIMULATION_STEP", "STEP", "DAY", "Simulation Day"]
_MAT = ["MATERIAL_NUMBER", "MATERIAL", "Material"]
_DESC = ["MATERIAL_DESCRIPTION", "DESCRIPTION", "Material Description", "Description"]
_COMPANY = ["COMPANY_CODE", "COMPANY", "COMPANYCODE", "BUKRS", "TEAM"]
_LOC = ["STORAGE_LOCATION", "LOCATION", "Storage Location", "Location"]

FIELDS = {
    "Sales": {"day": _DAY, "round": _ROUND, "step": _STEP, "order": ["SALES_ORDER_NUMBER", "SALES_ORDER", "ORDER", "Order"],
              "area": ["AREA", "REGION", "Area"], "loc": _LOC, "material": _MAT, "desc": _DESC,
              "qty": ["QUANTITY", "QUANTITY_DELIVERED", "Quantity"], "price": ["NET_PRICE", "PRICE", "Net Price"],
              "value": ["NET_VALUE", "VALUE", "Net Value"], "cost": ["COST", "COGS", "Cost"], "company": _COMPANY},
    "Inventory": {"day": _DAY, "round": _ROUND, "step": _STEP, "loc": _LOC, "material": _MAT, "desc": _DESC,
                  "stock": ["INVENTORY_OPENING_BALANCE", "STOCK", "INVENTORY", "QUANTITY", "Stock"], "company": _COMPANY},
    "Purchase_Orders": {"day": _DAY, "round": _ROUND, "step": _STEP,
                        "po": ["PURCHASING_ORDER", "PURCHASING_DOCUMENT", "PURCHASE_ORDER", "PURCHASE_ORDER_NUMBER", "PO_NUMBER", "ORDER"],
                        "vendor": ["VENDOR", "SUPPLIER", "VENDOR_NUMBER", "Vendor"], "material": _MAT, "desc": _DESC,
                        "qty": ["QUANTITY", "ORDER_QUANTITY", "Quantity"], "price": ["UNIT_PRICE", "NET_PRICE", "PRICE"],
                        "status": ["STATUS", "ORDER_STATUS", "Status"],
                        "gr_day": ["GOODS_RECEIPT_ELAPSED_STEPS", "RECEPTION_ELAPSED_STEPS"],
                        "gr_round": ["GOODS_RECEIPT_ROUND", "RECEPTION_ROUND"],
                        "gr_step": ["GOODS_RECEIPT_STEP", "RECEPTION_STEP"], "company": _COMPANY},
    "Stock_Transfers": {"day": _DAY, "round": _ROUND, "step": _STEP, "material": _MAT, "desc": _DESC,
                        "loc": ["RECEIVING_STORAGE_LOCATION", "TO_STORAGE_LOCATION", "DESTINATION", "STORAGE_LOCATION"],
                        "qty": ["QUANTITY", "Quantity"], "company": _COMPANY},
    "Pricing_Conditions": {"day": _DAY, "round": _ROUND, "step": _STEP, "material": _MAT, "desc": _DESC,
                           "price": ["PRICE", "AMOUNT", "CONDITION_VALUE", "NET_PRICE"],
                           "channel": ["DISTRIBUTION_CHANNEL"], "company": _COMPANY},
    "Company_Valuation": {"day": _DAY, "round": _ROUND, "step": _STEP, "valuation": ["COMPANY_VALUATION"],
                          "profit": ["PROFIT", "NET_INCOME"], "cash": ["BANK_CASH_ACCOUNT", "CASH"],
                          "loan": ["BANK_LOAN", "LOAN"], "receivable": ["ACCOUNTS_RECEIVABLE"],
                          "payable": ["ACCOUNTS_PAYABLE"], "rating": ["CREDIT_RATING"],
                          "risk": ["COMPANY_RISK_RATE_PCT"], "market_risk": ["MARKET_RISK_RATE_PCT"], "company": _COMPANY},
    "Carbon_Emissions": {"day": _DAY, "round": _ROUND, "step": _STEP,
                         "activity": ["ACTIVITY", "ACTIVITY_TYPE", "CARBON_ACTIVITY", "OPERATION", "ACTIVITY_DESCRIPTION",
                                      "DESCRIPTION"],
                         "scope": ["SCOPE", "GHG_SCOPE"],
                         # TOTAL_CO2_EMISSIONS = kg for all repeats that day; CO2E_EMISSIONS is ONE instance only
                         "kg": ["TOTAL_CO2E_EMISSIONS", "TOTAL_CO2_EMISSIONS", "CO2E_KG", "CO2E", "CARBON_KG", "EMISSIONS", "CO2_EQUIVALENT",
                                "TOTAL_EMISSIONS", "CO2E_EMISSIONS"],   # last = per-instance, a fallback
                         # ONE instance: kg per unit bought, per truck, per order, per delivery, per day. Disruptions
                         # change exactly these numbers, so detect.py reads them (Dec 1 evening game).
                         "factor": ["CO2E_EMISSIONS", "CO2_EMISSIONS"],
                         "material": ["PRODUCT", "MATERIAL_NUMBER"], "doc": ["DOCUMENT"],
                         "ctype": ["TYPE"], "subtype": ["SUBTYPE"], "origin": ["ORIGIN"], "dest": ["DESTINATION"],
                         "tax": ["CARBON_TAX_EUR", "CARBON_TAX", "TAX_AMOUNT", "AMOUNT"], "company": _COMPANY},
    "Market": {"period": ["SIM_PERIOD", "PERIOD"], "round": _ROUND, "desc": _DESC, "area": ["AREA", "REGION"],
               "qty": ["QUANTITY"], "value": ["NET_VALUE", "VALUE"], "avg_price": ["AVERAGE_PRICE", "AVG_PRICE"],
               "company": _COMPANY},
    "Financial_Postings": {"day": _DAY, "round": _ROUND, "step": _STEP, "account": ["GL_ACCOUNT_NAME", "ACCOUNT_NAME"],
                           "gl": ["GL_ACCOUNT_NUMBER", "GL_ACCOUNT", "ACCOUNT_NUMBER"],
                           "level1": ["FS_LEVEL_1"], "amount": ["AMOUNT"], "company": _COMPANY},
    "Independent_Requirements": {"day": _DAY, "round": _ROUND, "step": _STEP, "material": _MAT, "qty": ["QUANTITY"],
                                 "company": _COMPANY},
    "Current_Suppliers_Prices": {"vendor": ["VENDOR_CODE", "VENDOR", "SUPPLIER"], "material": _MAT, "desc": _DESC,
                                 "price": ["NET_PRICE", "PRICE", "GROSS_PRICE", "UNIT_PRICE"],
                                 "kg": ["CO2E_PER_UNIT", "CARBON_PER_UNIT", "CO2E"], "company": _COMPANY},
}
NUMERIC_FIELDS = {"day", "round", "step", "qty", "price", "value", "cost", "stock", "gr_day", "gr_round", "gr_step",
                  "valuation", "profit", "cash", "loan", "receivable", "payable", "risk", "market_risk", "kg", "tax",
                  "period", "avg_price", "channel", "amount", "factor"}


def pick(frames: dict, entity: str) -> pd.DataFrame:
    """The table under any of its names."""
    for name in ENTITY_ALIASES.get(entity, [entity]):
        df = frames.get(name)
        if df is not None and not df.empty:
            return df
    return pd.DataFrame()


def resolve(df: pd.DataFrame, entity: str, overrides: dict | None = None) -> dict:
    """field -> actual column name (or None). Matching ignores case and spaces/underscores."""
    norm = lambda s: str(s).upper().replace(" ", "").replace("_", "")
    cols = {norm(c): c for c in df.columns}
    out = {}
    over = (overrides or {}).get(entity, {}) if overrides else {}
    for f, names in FIELDS.get(entity, {}).items():
        chosen = None
        for n in ([over[f]] if over.get(f) else []) + names:
            if norm(n) in cols:
                chosen = cols[norm(n)]
                break
        out[f] = chosen
    return out


def team_from_code(code) -> str | None:
    """'EE' -> 'E', 'EE-T01' -> 'E', 'E' -> 'E', 'C4' -> 'C' (real company codes, practice Nov 25 2026).
    Anything else: as given (upper case)."""
    if code is None or (isinstance(code, float) and np.isnan(code)):
        return None
    c = str(code).strip().upper()
    if not c:
        return None
    c = c.split("-")[0]
    if len(c) >= 2 and c[0] == c[1] and c[0].isalpha():
        return c[0]
    if len(c) == 1 and c.isalpha():
        return c
    if len(c) >= 2 and c[0].isalpha() and c[1:].isdigit():   # company code / plant: letter + number
        return c[0]
    return c


def product_key(material=None, desc=None) -> str | None:
    if material is not None and isinstance(material, str) and material.strip():
        tail = material.split("-")[-1].strip().upper()      # 'CC-T01' or the carbon table's bare 'T01'
        if tail.startswith("T") and len(tail) == 3 and tail[1:].isdigit():
            return tail
    if desc is not None and isinstance(desc, str):
        return NAME_TO_KEY.get(desc.strip().lower())
    return None


def region_of(area=None, loc=None) -> str | None:
    if loc is not None and isinstance(loc, str):
        l = loc.strip().upper()
        for k, r in REGIONS.items():
            if l == r["loc"]:
                return k
    if area is not None and isinstance(area, str):
        a = area.strip().upper()
        for k, r in REGIONS.items():
            if a in r["areas"] or a.startswith(r["name"].upper()[:2]):
                return k
    return None


def canon(frames: dict, settings: Settings) -> tuple[dict, dict]:
    """Every table in one tidy shape (short column names, numbers as numbers, day/product/region/team added).

    Returns (tables, report). report[entity] = {"source": name or None, "rows": n, "fields": {field: column}}.
    """
    dpr = int(settings.rules.days_per_round)
    out, report = {}, {}
    for entity, fields in FIELDS.items():
        raw = pick(frames, entity)
        raw, dropped = drop_repeats(raw)
        src = next((n for n in ENTITY_ALIASES[entity] if frames.get(n) is not None and not frames[n].empty), None)
        cols = resolve(raw, entity, settings.columns) if not raw.empty else {f: None for f in fields}
        report[entity] = {"source": src, "rows": int(len(raw)), "fields": cols, "repeats_removed": dropped}
        if raw.empty:
            out[entity] = pd.DataFrame(columns=list(fields) + ["product", "region", "team"])
            continue
        df = pd.DataFrame({f: raw[c].values for f, c in cols.items() if c is not None})
        for f in df.columns:
            if f in NUMERIC_FIELDS:
                df[f] = pd.to_numeric(df[f].replace({"": np.nan, " ": np.nan}), errors="coerce")
        if "day" not in df and {"round", "step"} <= set(df.columns):
            df["day"] = (df["round"] - 1) * dpr + df["step"]
        if "round" not in df and "day" in df:
            df["round"] = (df["day"] - 1) // dpr + 1
        if entity == "Purchase_Orders" and "gr_day" not in df and {"gr_round", "gr_step"} <= set(df.columns):
            df["gr_day"] = (df["gr_round"] - 1) * dpr + df["gr_step"]
        for f in ("material", "desc", "area", "loc", "vendor", "status", "company", "activity", "scope", "rating",
                  "ctype", "subtype", "origin", "dest", "gl", "doc"):
            if f in df:
                df[f] = df[f].astype(object).where(df[f].notna(), "").astype(str).str.strip().replace({"nan": "", "None": ""})
        if entity == "Carbon_Emissions" and "activity" not in df and ("subtype" in df or "ctype" in df):
            df["activity"] = [carbon_activity(t, s_, o) for t, s_, o in
                              zip(df.get("ctype", [""] * len(df)), df.get("subtype", [""] * len(df)),
                                  df.get("origin", [""] * len(df)))]
        df["product"] = [product_key(m, d) for m, d in zip(df.get("material", [None] * len(df)),
                                                            df.get("desc", [None] * len(df)))]
        df["region"] = [region_of(a, l) for a, l in zip(df.get("area", [None] * len(df)), df.get("loc", [None] * len(df)))]
        if "material" in df and df["material"].str.contains("-").any():
            df["team"] = [team_from_code(m) for m in df["material"]]
        elif "company" in df:
            df["team"] = [team_from_code(c) for c in df["company"]]
        else:
            df["team"] = None
        if entity == "Inventory" and {"day", "loc", "product"} <= set(df.columns):
            # one opening balance per day x warehouse x product x team; a second copy means a repeated download
            n0 = len(df)
            df = df.drop_duplicates(subset=[c for c in ("day", "loc", "material", "product", "team") if c in df],
                                    keep="last").reset_index(drop=True)
            report[entity]["repeats_removed"] += n0 - len(df)
        out[entity] = df
    return out, report


def drop_repeats(raw: pd.DataFrame) -> tuple[pd.DataFrame, int]:
    """Rows that arrived twice (same ID / ROW_ID). Live mode during a Data Breach once downloaded a whole day twice
    (Dec 2 friendly: stock read 5,922, really 2,961), so every table is cleaned here, whatever the source."""
    if raw is None or raw.empty:
        return raw, 0
    key = next((c for c in ("ID", "ROW_ID") if c in raw), None)
    if key is None:
        return raw, 0
    try:
        out = raw.drop_duplicates(subset=[key], keep="last")
    except TypeError:
        return raw, 0
    return out, int(len(raw) - len(out))


def carbon_activity(ctype: str, subtype: str, origin: str) -> str:
    """Readable activity from the guide's TYPE / SUBTYPE / ORIGIN (Simulation guide pp. 7-10)."""
    clean = lambda x: "" if x is None or (isinstance(x, float) and np.isnan(x)) else str(x).strip()
    ctype, st, o = clean(ctype), clean(subtype).lower(), clean(origin).upper()
    if st == "deliveries":
        return "Sales from main warehouse (03)" if o == "03" else "Sales from regional warehouses"
    if st == "goods receipt":
        return f"Goods receipt from supplier ({o})" if o else "Goods receipt from supplier"
    if st == "internal transfers":
        return "Stock transfers (main -> regions)"
    if st.startswith("upstream"):
        return f"Products purchased ({o})" if o else "Products purchased"
    if st == "purchased energy":
        return "Overhead - purchased energy"
    if st == "other" and ctype.lower() == "overhead":
        return "Overhead - other"
    if ctype.lower() == "overstock":
        return "Overstocking (extra storage)"
    return " - ".join(x for x in (ctype, subtype) if x) or "(unknown)"


def teams_in(tables: dict) -> list:
    seen = set()
    for e in ("Sales", "Inventory", "Company_Valuation", "Purchase_Orders"):
        df = tables.get(e)
        if df is not None and not df.empty and "team" in df:
            seen |= {t for t in df["team"].dropna().unique() if t}
    return sorted(seen)


def own_rows(df: pd.DataFrame, team: str) -> pd.DataFrame:
    """Only our team's rows (matters during a Data Breach, when the feed shows every team)."""
    if df is None or df.empty or "team" not in df or df["team"].isna().all():
        return df
    vals = [v for v in df["team"].dropna().unique() if v]
    if len(vals) <= 1:                      # only one company in the table: it is ours
        return df
    m = df["team"] == team
    if not m.any():                         # company codes in another format (e.g. 'E100')
        m = df["team"].astype(str).str.upper().str.startswith(team)
    return df[m].reset_index(drop=True)
