"""Auto-detect this game's conditions from the feed, so nobody has to type them.

What it reads (every item says where it came from):
- Current_Game_Rules: capacity, setup time, lead times, free storage and its cost, market size per team, payment terms.
- Production: the best day's output (capacity bought with ZFB50 shows up here).
- Production_Orders: setup hours per product change.  Company_Valuation: days per round, setup investment.
- BOM_Changes: the recipe each product uses NOW, and every recipe change (ZCS02) with its day.
- Current_Suppliers_Prices / Purchase_Orders: material prices.
- Market: € per week across all teams, so roughly how many teams are playing, and which products rivals make.
apply() returns a copy of the settings with these values in, unless you set them yourself in the sidebar.
"""
from __future__ import annotations

import copy
import re

import pandas as pd

from .config import DEFAULT_PRODUCTS


def _df(frames, name):
    df = frames.get(name)
    return df if df is not None else pd.DataFrame()


def _num(text):
    m = re.search(r"[\d][\d\s.,]*", str(text))
    if not m:
        return None
    raw = m.group(0).replace(" ", "").replace(" ", "").replace(",", "")
    try:
        return float(raw)
    except ValueError:
        return None


def rules_table(frames) -> dict:
    """(ELEMENT, DETAIL) -> VALUE from Current_Game_Rules."""
    gr = _df(frames, "Current_Game_Rules")
    if gr.empty or "ELEMENT" not in gr:
        return {}
    return {(str(r.ELEMENT), str(r.DETAIL)): r.VALUE for r in gr.itertuples()}


def product_names(frames) -> dict:
    """Material number -> description, from every table that has both."""
    out = {}
    for t in ("Inventory", "Sales", "Production", "Current_Pricing_Conditions", "Current_Inventory"):
        df = _df(frames, t)
        if not df.empty and {"MATERIAL_NUMBER", "MATERIAL_DESCRIPTION"} <= set(df.columns):
            out.update(dict(zip(df.MATERIAL_NUMBER, df.MATERIAL_DESCRIPTION)))
    gr = _df(frames, "Current_Game_Rules")
    if not gr.empty and "CATEGORY" in gr:
        for r in gr[gr.CATEGORY == "Product"].itertuples():
            out.setdefault(str(r.ELEMENT), str(r.DETAIL))
    return out


def game_recipes(frames, day: int | None = None) -> tuple[dict, list]:
    """Product name -> {material: qty per box} as the game's BOM stands now, plus recipe changes after day 0."""
    b = _df(frames, "BOM_Changes")
    if b.empty or not {"MATERIAL_NUMBER", "MATERIAL_DESCRIPTION", "QUANTITY"} <= set(b.columns):
        return {}, []
    if day is not None and "SIM_ELAPSED_STEPS" in b:
        b = b[b.SIM_ELAPSED_STEPS <= day]
    names = product_names(frames)
    by_code = {p["code"]: p["name"] for p in DEFAULT_PRODUCTS}
    step = "SIM_ELAPSED_STEPS" if "SIM_ELAPSED_STEPS" in b else None
    recipes, changes = {}, []
    for num, g in b.groupby("MATERIAL_NUMBER"):
        name = names.get(num) or by_code.get(str(num).split("-")[-1])
        if not name:
            continue
        last = g[g[step] == g[step].max()] if step else g
        recipes[name] = {str(r.MATERIAL_DESCRIPTION): round(float(r.QUANTITY), 4) for r in last.itertuples()}
        if step:
            for d in sorted(set(int(x) for x in g[step]) - {0}):
                changes.append({"day": d, "product": name})
    return recipes, sorted(changes, key=lambda c: c["day"])


def detect(frames: dict, settings, day: int | None = None) -> dict:
    r0 = settings.rules
    items, vals = [], {}

    def add(key, what, value, source, shown=None):
        vals[key] = value
        items.append({"what": what, "value": shown if shown is not None else value, "source": source})

    rt = rules_table(frames)
    cv = _df(frames, "Company_Valuation")
    if day is not None and not cv.empty:
        cv = cv[cv.SIM_ELAPSED_STEPS <= day]
    # team and version
    inv = _df(frames, "Inventory")
    team = next((str(c).split("-")[0] for c in inv.get("MATERIAL_NUMBER", pd.Series(dtype=str)).dropna() if "-" in str(c)), "")
    if team:
        add("team", "Team code", team, "material numbers")
    co2 = _df(frames, "Carbon_Emissions")
    add("version", "Game version", "Sustainability (CO₂ tracked)" if not co2.empty else "Manufacturing Extended",
        "Carbon_Emissions table" if not co2.empty else "no carbon data in the feed")
    # days per round
    if not cv.empty and {"SIM_ROUND", "SIM_STEP"} <= set(cv.columns) and cv.SIM_ROUND.max() >= 2:
        dpr = int(cv.loc[cv.SIM_ROUND == cv.SIM_ROUND.min(), "SIM_STEP"].max())
        add("days_per_round", "Days per round", dpr, "Company_Valuation (a full round seen)")
    else:
        add("days_per_round", "Days per round", r0.days_per_round, "default (needs a full round to measure)")
    # capacity
    base = _num(rt.get(("Production", "Daily Production Capacity")))
    prod = _df(frames, "Production")
    if day is not None and not prod.empty:
        prod = prod[prod.SIM_ELAPSED_STEPS <= day]
    best = float(prod.groupby("SIM_ELAPSED_STEPS").YIELD.sum().max()) if not prod.empty and "YIELD" in prod else 0.0
    cap, src = (int(base), "Current_Game_Rules") if base else (int(r0.capacity), "default")
    if best > cap * 1.01:
        cap, src = int(round(best / 500.0) * 500), f"best production day ({best:,.0f}): capacity was bought"
    add("capacity", "Factory capacity (boxes/day)", cap, src, f"{cap:,}")
    # setup
    po = _df(frames, "Production_Orders")
    st_rule = _num(rt.get(("Production", "Setup Time")))
    seen = po.loc[po.get("SETUP_TIME", pd.Series(dtype=float)) > 0, "SETUP_TIME"] if not po.empty and "SETUP_TIME" in po else pd.Series(dtype=float)
    if not seen.empty:
        add("setup_hours", "Setup per product change", float(seen.iloc[-1]), "your production orders", f"{float(seen.iloc[-1]):g} h")
    elif st_rule:
        add("setup_hours", "Setup per product change", float(st_rule), "Current_Game_Rules", f"{st_rule:g} h")
    else:
        add("setup_hours", "Setup per product change", r0.setup_hours, "default", f"{r0.setup_hours:g} h")
    if not cv.empty and "SETUP_TIME_INVESTMENT" in cv:
        inv_amt = float(cv.sort_values("SIM_ELAPSED_STEPS").SETUP_TIME_INVESTMENT.iloc[-1])
        add("setup_investment", "Setup reduction bought (ZFB50)", inv_amt, "Company_Valuation", f"€{inv_amt:,.0f}")
    # lead times, storage, market size per team
    lt = [f"{k[1]} {v}" for k, v in rt.items() if k[0] == "Lead_Time"]
    if lt:
        add("lead_times", "Supplier lead times", ", ".join(lt), "Current_Game_Rules")
    for key, what, cat in (("storage_free_fg", "Free storage, finished boxes", "Finished products"),
                           ("storage_free_raw", "Free storage, ingredients (kg)", "Perishable"),
                           ("storage_free_pack", "Free storage, packaging", "Packing")):
        v = _num(rt.get(("Storage_Capacity", cat)))
        if v:
            add(key, what, int(v), "Current_Game_Rules", f"{v:,.0f}")
    for key, cat in (("storage_cost_fg", "Finished products"), ("storage_cost_raw", "Perishable"), ("storage_cost_pack", "Packing")):
        v = _num(rt.get(("Storage_Extra_Capacity_Cost", cat)))
        if v is not None:
            vals[key] = float(v)
    step = _num(rt.get(("Storage_Extra_Capacity_Threshold", "Finished products")))
    if step:
        vals["storage_step"] = int(step)
    size = [_num(rt.get(("Approximate_Market_Size", c))) for c in ("DC10", "DC12", "DC14")]
    per_team = sum(x for x in size if x) if any(size) else float(r0.market_per_team_week)
    add("market_per_team_week", "Market per team per week", per_team,
        "Current_Game_Rules (DC10 + DC12 + DC14)" if any(size) else "default (2026 rules: €570k)", f"€{per_team:,.0f}")
    # market: € per week, teams
    m = _df(frames, "Market")
    if day is not None and not m.empty and "SIM_PERIOD" in m:
        m = m[m.SIM_PERIOD <= day // 5]
    if not m.empty and "NET_VALUE" in m and "SIM_PERIOD" in m:
        wk = int(m.SIM_PERIOD.max())
        week_eur = float(m.loc[m.SIM_PERIOD == wk, "NET_VALUE"].sum())
        teams = max(1, round(week_eur / per_team)) if per_team else None
        add("market_week", "Market, all teams (last full week)", week_eur, f"Market table, week {wk}", f"€{week_eur / 1e6:,.2f}M")
        if teams:
            add("teams", "Teams playing (estimate)", teams, f"market ÷ €{per_team / 1000:,.0f}k per team", f"≈ {teams}")
        sold = m[m.SIM_PERIOD == wk].groupby("MATERIAL_DESCRIPTION").QUANTITY.sum()
        add("market_products", "Products selling in the market", int((sold > 0).sum()), f"Market table, week {wk}")
    else:
        add("teams", "Teams playing (estimate)", settings.teams_active, "your setting (Market table has no full week yet)")
    # recipes and prices
    recipes, changes = game_recipes(frames, day)
    if recipes:
        add("recipes", "Recipes", recipes, "BOM_Changes (the game's own BOM)", f"{len(recipes)} products read")
        if changes:
            vals["recipe_changes"] = changes
            items.append({"what": "Recipe changes (ZCS02)", "value": "; ".join(f"day {c['day']} {c['product']}" for c in changes[-6:]),
                          "source": "BOM_Changes"})
    else:
        items.append({"what": "Recipes", "value": "not in the feed", "source": "add BOM_Changes to see the game's recipes; "
                      "using config.yaml or the game default"})
    sp = _df(frames, "Current_Suppliers_Prices")
    pu = _df(frames, "Purchase_Orders")
    items.append({"what": "Material prices", "value": "found" if (not sp.empty or not pu.empty) else "reference",
                  "source": "Current_Suppliers_Prices" if not sp.empty else ("purchase orders" if not pu.empty and "UNIT_PRICE" in pu
                                                                             else "2026 reference prices")})
    return {"values": vals, "items": items}


def apply(settings, cond: dict, keep: set | None = None):
    """A copy of the settings with the detected values in. `keep` = setting names the user typed (not overwritten)."""
    s = copy.deepcopy(settings)
    keep = keep or set()
    v, r = cond["values"], s.rules
    for key in ("capacity", "days_per_round", "setup_hours", "storage_free_fg", "storage_free_raw", "storage_free_pack",
                "storage_cost_fg", "storage_cost_raw", "storage_cost_pack", "storage_step", "market_per_team_week"):
        if key in v and key not in keep and hasattr(r, key):
            setattr(r, key, type(getattr(r, key))(v[key]))
    r.total_days = r.rounds * r.days_per_round
    r.last_forecast_day, r.last_po_day = r.total_days - 9, r.total_days - 6
    r.last_convert_day, r.sell_down_from = r.total_days - 5, r.total_days - 4
    if v.get("teams") and "teams_active" not in keep:
        s.teams_active = int(v["teams"])
    for name, rec in (v.get("recipes") or {}).items():
        s.product(name)  # make sure the product exists
        found = next((p for p in s.products if p["name"] == name), None)
        if found is None:
            found = {"name": name, "code": "?", "size": "1kg" if name.startswith("1kg") else "500g", "list_price": 4.5}
            s.products.append(found)
        found["recipe_game"] = rec
    return s
