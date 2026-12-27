"""Game review: load an exported game (one sheet per OData table, all teams) and compare every active team.

This automates the post-game analysis done by hand after each practice game (Nov 25 and 27): who made money, why, and
what to change. Inactive teams (no POs and no trucks) are left out: they only sell their opening stock at list price.
`compare_games` lines several games up for one team (how did Team C do across the practice games?).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .config import CENTRAL, PRODUCT_KEYS, REGIONS
from .model import GameState

PREMIUM = ("T02", "T04", "T06")        # Cream, Cheese, Ice Cream
REG_LOCS = [REGIONS[r]["loc"] for r in REGIONS]


def _market_avg(m: pd.DataFrame) -> dict:
    """(product, period) -> all-team average price (one copy of the Market table)."""
    if m is None or m.empty or not {"period", "product", "qty"} <= set(m.columns):
        return {}
    if "team" in m and m["team"].nunique() > 1:
        m = m[m["team"] == m["team"].dropna().iloc[0]]
    g = m.groupby(["product", "period"])[["qty", "value"]].sum()
    return {k: float(v["value"] / v["qty"]) for k, v in g.iterrows() if v["qty"] > 0}


def team_metrics(st: GameState) -> list[dict]:
    a = st.all
    S, I, T, P = a.get("Sales"), a.get("Inventory"), a.get("Stock_Transfers"), a.get("Purchase_Orders")
    CV, C, F = a.get("Company_Valuation"), a.get("Carbon_Emissions"), a.get("Financial_Postings")
    mk = _market_avg(a.get("Market"))
    last_day = int(S["day"].max()) if S is not None and not S.empty else 0
    teams = sorted(t for t in (S["team"].dropna().unique() if S is not None and not S.empty else []) if t)
    out = []
    for t in teams:
        s = S[S["team"] == t]
        po = P[P["team"] == t] if P is not None and not P.empty else pd.DataFrame()
        tr = T[(T["team"] == t) & (T["qty"] > 0)] if T is not None and not T.empty else pd.DataFrame()
        if po.empty and tr.empty:
            continue                                     # idle team
        units, rev, cogs = float(s["qty"].sum()), float(s["value"].sum()), float(s["cost"].sum())
        row = {"team": t, "units": round(units), "revenue": round(rev),
               "gross_margin_pct": round((1 - cogs / rev) * 100, 1) if rev else None}
        cv = CV[CV["team"] == t] if CV is not None and not CV.empty else pd.DataFrame()
        if not cv.empty:
            lastv = cv[cv["day"] == cv["day"].max()].iloc[-1]
            row.update(profit=round(float(lastv.get("profit", np.nan))), valuation=round(float(lastv.get("valuation", np.nan))),
                       rating=lastv.get("rating"))
            d10 = cv[cv["day"] <= 10]
            row["profit_day10"] = round(float(d10[d10["day"] == d10["day"].max()]["profit"].iloc[-1])) if not d10.empty else None
        # price vs market
        if mk and not s.empty:
            s2 = s.assign(period=((s["day"] - 1) // 5 + 1).astype(int))
            mval = sum(q * mk.get((k, p_), np.nan) for q, k, p_ in zip(s2["qty"], s2["product"], s2["period"])
                       if (k, p_) in mk)
            row["price_vs_market_pct"] = round((rev / mval - 1) * 100, 1) if mval else None
        sold_days = set(s["day"].astype(int))
        row["no_sale_days"] = sum(1 for d in range(3, last_day + 1) if d not in sold_days)
        inv = I[(I["team"] == t) & I["loc"].astype(str).isin(REG_LOCS) & I["day"].between(3, last_day)] \
            if I is not None and not I.empty else pd.DataFrame()
        row["empty_shelf_pct"] = round(100 * float((inv["stock"] <= 0).mean()), 1) if not inv.empty else None
        if not inv.empty:                               # empty while the main warehouse HAD the product = a targets problem
            main = I[(I["team"] == t) & (I["loc"].astype(str) == CENTRAL)].groupby(["day", "product"])["stock"].sum()
            emp = inv[inv["stock"] <= 0]
            had = sum(1 for d, k in zip(emp["day"], emp["product"]) if main.get((d, k), 0) > 0)
            row["empty_main_had_it_pct"] = round(100 * had / max(1, len(emp)), 0) if len(emp) else 0.0
            # stock parked where it hardly sells while another region of the same product ran empty (game 5, Team A:
            # Yoghurt West held ~200-340 selling ~7/day; Yoghurt South, its main region, was empty 14 days)
            n_days = max(1, last_day - 2)
            parked = []
            for k in PRODUCT_KEYS:
                cells = {}
                for loc in REG_LOCS:
                    ci = inv[(inv["product"] == k) & (inv["loc"].astype(str) == loc)]
                    sold = float(s[(s["product"] == k) & (s["loc"].astype(str) == loc)]["qty"].sum()) / n_days
                    cells[loc] = (float(ci["stock"].mean()) if not ci.empty else 0.0, sold, int((ci["stock"] <= 0).sum()))
                for loc, (avg, sold, _) in cells.items():
                    starved = [l2 for l2, (_, _, e) in cells.items() if l2 != loc and e >= 5]
                    if avg >= 100 and avg > 15 * max(sold, 0.5) and starved:
                        parked.append(f"{st.name(k)} {loc[-1]} (~{avg:.0f} on the shelf, sold ~{sold:.0f}/day; "
                                      f"{', '.join(l2[-1] for l2 in starved)} ran empty)")
            row["parked_stock"] = "; ".join(parked)
        row["premium_units"] = round(float(s[s["product"].isin(PREMIUM)]["qty"].sum()))
        row["milk_yoghurt_share_pct"] = round(100 * float(s[s["product"].isin(("T01", "T03"))]["qty"].sum()) / units, 1) if units else None
        if not tr.empty:
            per_truck = tr.groupby(["day", "loc"])["qty"].sum()
            trucks = int(per_truck.shape[0])
            row.update(trucks=trucks, units_per_truck=round(float(tr["qty"].sum()) / trucks), truck_days=tr["day"].nunique(),
                       small_trucks=int((per_truck < st.r.small_truck_units).sum()))
        if not po.empty:
            n_po = po["po"].nunique() if "po" in po else len(po)
            v8 = po[po.get("vendor", "") == "V08"]
            row.update(pos=n_po, units_per_po=round(float(po["qty"].sum()) / max(1, n_po)),
                       v08_unit_pct=round(100 * float(v8["qty"].sum()) / max(1.0, float(po["qty"].sum())), 1),
                       v08_extra_eur=round(sum(float(q) * (st.s.product(k)["V08"] - st.s.product(k)["V04"])
                                               for k, q in zip(v8["product"], v8["qty"]) if k in PRODUCT_KEYS)))
        cen = s[s["loc"].astype(str) == CENTRAL]
        row["main_wh_orders"] = int(cen["order"].nunique()) if "order" in cen else len(cen)
        if F is not None and not F.empty and "account" in F:
            f = F[F["team"] == t]
            row["overflow_fees"] = round(float(f[f["account"].astype(str).str.contains("Warehousing Costs", na=False)]["amount"].sum()))
        if C is not None and not C.empty:
            c = C[C["team"] == t]
            kg = float(c["kg"].sum())
            row["kg_per_unit"] = round(kg / units, 2) if units else None
            if "ctype" in c:
                row["overstock_kg"] = round(float(c[c["ctype"].astype(str).str.contains("Overstock", na=False)]["kg"].sum()))
        pr = s[s["qty"] > 0].groupby(["product", "day"]).apply(lambda z: round(z["value"].sum() / z["qty"].sum(), 2),
                                                              include_groups=False)
        changes = 0
        for k, ser in pr.groupby(level=0):
            v = ser.values
            changes += int(np.sum(np.abs(np.diff(v)) > 0.05))
        row["price_changes"] = changes
        out.append(row)
    return out


def lessons(rows: list[dict], team: str) -> list[str]:
    if not rows:
        return []
    best = max(rows, key=lambda r: r.get("profit") or -1e9)
    me = next((r for r in rows if r["team"] == team), None)
    if me is None:
        return [f"Team {team} isn't among the active teams in this file."]
    if me is best:
        out = [f"Team {team} made the most profit (€{me.get('profit', 0):,}). Keep what worked; check the gaps below anyway."]
    else:
        out = [f"Team {best['team']} won with €{best.get('profit', 0):,} profit vs our €{me.get('profit', 0):,} "
               f"(gap €{(best.get('profit') or 0) - (me.get('profit') or 0):,} ≈ €{((best.get('profit') or 0) - (me.get('profit') or 0)) * 16:,} of valuation)."]
    if me.get("profit_day10") is not None and best.get("profit_day10") is not None and best["profit_day10"] - me["profit_day10"] > 5000:
        out.append(f"Slow start: €{me['profit_day10']:,} by day 10 vs €{best['profit_day10']:,} for {best['team']}. "
                   "Day 1: target prices, a full first PO, Pull targets for every product in every region.")
    if (me.get("no_sale_days") or 0) >= 3:
        out.append(f"{me['no_sale_days']} days with no sales at all: prices were above what customers would pay, or shelves were empty.")
    if me.get("price_vs_market_pct") is not None and me["price_vs_market_pct"] < -2:
        out.append(f"Prices averaged {me['price_vs_market_pct']:+.1f}% vs the market: more units for less money. "
                   "Use full cost + the euro margin instead of undercutting.")
    if me.get("price_vs_market_pct") is not None and me["price_vs_market_pct"] > 8:
        out.append(f"Prices averaged {me['price_vs_market_pct']:+.1f}% vs the market: volume collapses above ~+7%.")
    good = [r for r in rows if (r.get("profit") or 0) > 0] or rows
    top_prem = max(r.get("premium_units", 0) for r in good)
    if me.get("premium_units", 0) < 0.6 * top_prem:
        out.append(f"Only {me['premium_units']:,} Cheese + Cream + Ice Cream sold (best profitable team: {top_prem:,}): "
                   "keep them in every region at their target price (about list).")
    if (me.get("overflow_fees") or 0) > 1500:
        out.append(f"€{me['overflow_fees']:,} paid for stock above 4,000 units (+{me.get('overstock_kg', 0):,} kg of reefer carbon). "
                   "Trim POs to fit; overstock was the biggest avoidable carbon.")
    if me.get("empty_shelf_pct") is not None and me["empty_shelf_pct"] > 25:
        out.append(f"Shelves empty {me['empty_shelf_pct']}% of region-product-days: raise Pull targets (about 6 days of each "
                   "region's demand) and keep every product in every region.")
    if (me.get("v08_extra_eur") or 0) > 500:
        out.append(f"€{me['v08_extra_eur']:,} extra paid for {me.get('v08_unit_pct')}% of units bought from V08 (+5% a unit). "
                   "Check every ME59N line says V04.")
    if (me.get("empty_main_had_it_pct") or 0) >= 50 and (me.get("empty_shelf_pct") or 0) > 10:
        out.append(f"{me['empty_main_had_it_pct']:.0f}% of the empty shelves happened while the main warehouse HAD the "
                   "product: the Pull targets were too low or not retyped. Retype the cells marked CHANGE.")
    if me.get("parked_stock"):
        out.append("Stock sat where it hardly sells while the same product ran empty elsewhere: " + me["parked_stock"]
                   + ". Pull targets must follow each region's sales, never the same number for all three.")
    if (me.get("small_trucks") or 0) >= 10:
        out.append(f"{me['small_trucks']} trucks under 100 units: those regions sat near a low target. Size targets to "
                   "demand; keep trucks every 2 days (more trucks went with more profit across 14 team-games).")
    if (me.get("price_changes") or 0) > 1.4 * max(1, best.get("price_changes") or 1):
        out.append(f"{me['price_changes']} price changes vs {best.get('price_changes')} for {best['team']}: hold prices "
                   "2+ days after a change; chasing sell-outs causes stop-start sales.")
    if me.get("pos") and best.get("pos") and me["pos"] > 1.6 * best["pos"]:
        out.append(f"{me['pos']} POs vs {best['pos']} for {best['team']} (each €1,000 + 100 kg, added to stock cost): "
                   "one full PO per cycle, about 2,000 units each.")
    if (me.get("main_wh_orders") or 0) > 20:
        out.append(f"{me['main_wh_orders']} main-warehouse orders (€350 + 300 kg each): set Min Qty ≈ 100.")
    return out


def review(frames: dict, settings, team: str | None = None) -> dict:
    st = GameState(frames, settings)
    rows = team_metrics(st)
    team = (team or settings.rules.team or "C").upper()[:1]
    rows.sort(key=lambda r: -(r.get("profit") or -1e9))
    return {"teams": rows, "our_team": team, "lessons": lessons(rows, team),
            "active_teams": [r["team"] for r in rows],
            "note": "Profit, valuation and rating come from Company_Valuation; prices vs the Market table average; "
                    "empty shelves = region x product x day with zero opening stock (days 3+)."}


def compare_games(games: dict, settings, team: str) -> list[dict]:
    """One row per game for `team`: profit, rank, and the habits that decided games 1-4.
    games = {"label": frames}."""
    out = []
    for label, frames in games.items():
        rv = review(frames, settings, team)
        rows = rv["teams"]
        me = next((r for r in rows if r["team"] == team), None)
        if me is None:
            continue
        best = rows[0] if rows else me
        out.append({"game": label, "rank": [r["team"] for r in rows].index(team) + 1, "active_teams": len(rows),
                    "profit": me.get("profit"), "winner": best["team"], "gap_to_winner": (best.get("profit") or 0) - (me.get("profit") or 0),
                    "units_per_day": round((me.get("units") or 0) / 50), "empty_shelf_pct": me.get("empty_shelf_pct"),
                    "empty_main_had_it_pct": me.get("empty_main_had_it_pct"), "v08_unit_pct": me.get("v08_unit_pct"),
                    "small_trucks": me.get("small_trucks"), "pos": me.get("pos"), "price_vs_market_pct": me.get("price_vs_market_pct"),
                    "kg_per_unit": me.get("kg_per_unit")})
    return out
