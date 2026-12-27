"""Game review: day by day, round by round, and your past games side by side (history/)."""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from .model import GameState


def _df(st, name):
    return st.f.get(name, pd.DataFrame())


def daily(st: GameState) -> pd.DataFrame:
    days = list(range(1, st.day + 1))
    if not days:
        return pd.DataFrame(columns=["day", "sold", "revenue", "made", "finished_goods", "profit", "profit_day", "valuation"])
    s, p, cv, inv = _df(st, "Sales"), _df(st, "Production"), _df(st, "Company_Valuation"), _df(st, "Inventory")
    out = pd.DataFrame({"day": days})
    sold = s.groupby("SIM_ELAPSED_STEPS").agg(sold=("QUANTITY", "sum"), revenue=("NET_VALUE", "sum")) if not s.empty else pd.DataFrame()
    made = p.groupby("SIM_ELAPSED_STEPS").YIELD.sum().rename("made") if not p.empty else pd.Series(dtype=float, name="made")
    out = out.join(sold, on="day").join(made, on="day")
    fg_names = {x["name"] for x in st.s.products}
    if not inv.empty:
        fg = inv[inv.MATERIAL_DESCRIPTION.isin(fg_names)].groupby("SIM_ELAPSED_STEPS").INVENTORY_OPENING_BALANCE.sum()
        out = out.join(fg.rename("finished_goods"), on="day")
    if not cv.empty:
        v = cv.drop_duplicates("SIM_ELAPSED_STEPS", keep="last").set_index("SIM_ELAPSED_STEPS")
        for col, new in (("PROFIT", "profit"), ("COMPANY_VALUATION", "valuation"), ("BANK_CASH_ACCOUNT", "cash"),
                         ("DEBT_LOADING", "debt_loading")):
            if col in v:
                out = out.join(v[col].rename(new), on="day")
    for c in ("sold", "revenue", "made"):
        if c not in out:
            out[c] = 0.0
    out = out.fillna({"sold": 0, "revenue": 0, "made": 0})
    if "profit" in out:
        out["profit_day"] = out.profit.diff().fillna(out.profit)
    for c in out.columns:
        if c != "day":
            out[c] = pd.to_numeric(out[c], errors="coerce").round(0)
    return out


def product_daily(st: GameState) -> pd.DataFrame:
    """Per day and product: boxes sold, average price, stock."""
    s, inv = _df(st, "Sales"), _df(st, "Inventory")
    if s.empty:
        return pd.DataFrame(columns=["day", "product", "sold", "price", "stock"])
    x = s[s.SIM_ELAPSED_STEPS <= st.day].groupby(["SIM_ELAPSED_STEPS", "MATERIAL_DESCRIPTION"]).agg(
        sold=("QUANTITY", "sum"), value=("NET_VALUE", "sum")).reset_index()
    x["price"] = (x.value / x.sold.where(x.sold > 0)).round(2)
    x = x.rename(columns={"SIM_ELAPSED_STEPS": "day", "MATERIAL_DESCRIPTION": "product"}).drop(columns="value")
    if not inv.empty:
        names = set(x["product"])
        i = inv[inv.MATERIAL_DESCRIPTION.isin(names) & (inv.SIM_ELAPSED_STEPS <= st.day)]
        i = i.groupby(["SIM_ELAPSED_STEPS", "MATERIAL_DESCRIPTION"]).INVENTORY_OPENING_BALANCE.sum().reset_index()
        i.columns = ["day", "product", "stock"]
        x = x.merge(i, on=["day", "product"], how="outer").fillna({"sold": 0})
    return x.sort_values(["day", "product"]).reset_index(drop=True)


def product_changes(st: GameState, upto: int | None = None) -> list[int]:
    """Days on which the factory switched product (from the Production table)."""
    p = _df(st, "Production")
    if p.empty:
        return []
    p = p[(p.YIELD > 0) & (p.SIM_ELAPSED_STEPS <= (upto or st.day))].sort_values("SIM_ELAPSED_STEPS", kind="stable")
    days, last = [], None
    for d, g in p.groupby("SIM_ELAPSED_STEPS"):
        prods = list(dict.fromkeys(g.MATERIAL_DESCRIPTION))
        if last is not None and last in prods:          # yesterday's product finished first today
            prods.remove(last)
            prods.insert(0, last)
        for prod in prods:
            if last is not None and prod != last:
                days.append(int(d))
            last = prod
    return days


def rounds(st: GameState) -> list[dict]:
    d = daily(st)
    if d.empty:
        return []
    po = _df(st, "Production_Orders")
    changes = product_changes(st)
    out = []
    for rnd in range(1, st.round + 1):
        a, b = (rnd - 1) * st.dpr + 1, min(rnd * st.dpr, st.day)
        x = d[(d.day >= a) & (d.day <= b)]
        if x.empty:
            continue
        prof_end = x.profit.iloc[-1] if "profit" in x else None
        prev = d.loc[d.day == a - 1, "profit"] if "profit" in d else pd.Series(dtype=float)
        prof = (prof_end - (prev.iloc[0] if not prev.empty else 0)) if prof_end is not None else None
        n = len(x)
        row = {"round": rnd, "days": f"{a}–{b}", "profit": prof, "boxes_sold": int(x.sold.sum()),
               "avg_price": round(float(x.revenue.sum() / x.sold.sum()), 2) if x.sold.sum() else None,
               "boxes_made": int(x.made.sum()), "factory_use": round(float(x.made.sum()) / (n * st.r.capacity), 2),
               "idle_days": [int(v) for v in x.loc[x.made == 0, "day"]], "product_changes": sum(1 for c in changes if a <= c <= b),
               "finished_goods_peak": int(x.finished_goods.max()) if "finished_goods" in x else None}
        if not po.empty and "SIM_ELAPSED_STEPS" in po:
            o = po[(po.SIM_ELAPSED_STEPS >= a) & (po.SIM_ELAPSED_STEPS <= b)]
            row["orders"] = len(o)
            row["orders_under_batch"] = int((o.TARGET_QUANTITY < st.r.batch).sum())
            row["setup_hours"] = float(o.SETUP_TIME.sum()) if "SETUP_TIME" in o else None
        out.append(row)
    return out


def summary(st: GameState) -> dict:
    """One line per game: what history/ and the Game review tab show."""
    d = daily(st)
    po = _df(st, "Production_Orders")
    s = _df(st, "Sales")
    prods = []
    if not s.empty:
        k = s.groupby("MATERIAL_DESCRIPTION").QUANTITY.sum().sort_values(ascending=False)
        prods = [st.code(n).split("-")[-1] for n in k[k > 0].index]
    v = st.valuation_row()
    n = len(d)
    return {"last_day": st.day, "valuation": v.get("COMPANY_VALUATION"), "profit": v.get("PROFIT"),
            "rating": v.get("CREDIT_RATING"), "boxes_sold": int(d.sold.sum()) if n else 0,
            "avg_price": round(float(d.revenue.sum() / d.sold.sum()), 2) if n and d.sold.sum() else None,
            "factory_use": round(float(d.made.sum()) / (n * st.r.capacity), 2) if n else None,
            "idle_days": int((d.made == 0).sum()) if n else 0, "product_changes": len(product_changes(st)),
            "orders_under_batch": int((po.TARGET_QUANTITY < st.r.batch).sum()) if not po.empty else None,
            "setup_hours": float(po.SETUP_TIME.sum()) if not po.empty and "SETUP_TIME" in po else None,
            "finished_goods_left": round(st.finished_goods()), "products": " ".join(prods)}


def past_games(folder: Path, settings) -> list[dict]:
    """Every workbook in history/, summarised (cached by file time)."""
    from . import conditions
    from .odata import ExcelSource
    folder = Path(folder)
    cache_file = folder / "_review_cache.json"
    try:
        cache = json.loads(cache_file.read_text())
    except Exception:  # noqa: BLE001
        cache = {}
    rows = []
    for f in sorted(folder.glob("*.xlsx")):
        key = f"{f.name}:{f.stat().st_mtime}:v2"
        if key not in cache:
            try:
                fr = ExcelSource(f).load()
                s2 = conditions.apply(settings, conditions.detect(fr, settings))
                cache[key] = summary(GameState(fr, s2))
            except Exception as e:  # noqa: BLE001
                cache[key] = {"error": str(e)[:200]}
        rows.append({"game": f.stem, **cache[key]})
    try:
        cache_file.write_text(json.dumps(cache, indent=1, default=str))
    except OSError:
        pass
    return rows
