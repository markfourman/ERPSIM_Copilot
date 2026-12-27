"""The market, read from the Market table (all teams, weekly): size, our share, rivals' prices, gaps.

Rivals = market minus our own sales. The Market table has every team's sales by product, channel and region, one row
per week (5 game days). There is no per-team breakdown, so 'rivals' are all other teams together.
"""
from __future__ import annotations

import pandas as pd

from . import engine
from .model import GameState


def _ours(st, wk):
    s = st.f.get("Sales", pd.DataFrame())
    return s[s.SIM_PERIOD == wk] if not s.empty and "SIM_PERIOD" in s else pd.DataFrame()


def weekly(st: GameState) -> list[dict]:
    m = st.f.get("Market", pd.DataFrame())
    if m.empty:
        return []
    out = []
    for wk in sorted(int(w) for w in m.SIM_PERIOD.unique() if w <= st.day // 5):
        tot = float(m.loc[m.SIM_PERIOD == wk, "NET_VALUE"].sum())
        o = _ours(st, wk)
        ours = float(o.NET_VALUE.sum()) if not o.empty else 0.0
        out.append({"week": wk, "days": f"{(wk - 1) * 5 + 1}–{wk * 5}", "market_eur": round(tot), "ours_eur": round(ours),
                    "share": round(ours / tot, 3) if tot else 0.0})
    return out


def by(st: GameState, col: str, wk: int | None = None) -> list[dict]:
    """Market vs us for one week, split by product (MATERIAL_DESCRIPTION), channel or AREA."""
    m = st.f.get("Market", pd.DataFrame())
    wk = wk or st.market_week()
    if m.empty or not wk or col not in m:
        return []
    mw = m[m.SIM_PERIOD == wk].groupby(col).agg(market_boxes=("QUANTITY", "sum"), market_eur=("NET_VALUE", "sum"))
    o = _ours(st, wk)
    if not o.empty and col in o:
        ow = o.groupby(col).agg(our_boxes=("QUANTITY", "sum"), our_eur=("NET_VALUE", "sum"))
        mw = mw.join(ow, how="left")
    mw = mw.fillna(0)
    for c in ("our_boxes", "our_eur"):
        if c not in mw:
            mw[c] = 0.0
    mw["rival_boxes"] = (mw.market_boxes - mw.our_boxes).clip(lower=0)
    mw["rivals_price"] = ((mw.market_eur - mw.our_eur) / mw.rival_boxes.where(mw.rival_boxes > 500)).round(2)
    mw["our_price"] = (mw.our_eur / mw.our_boxes.where(mw.our_boxes > 0)).round(2)
    mw["share"] = (mw.our_eur / mw.market_eur.where(mw.market_eur > 0)).round(3)
    mw = mw.reset_index().rename(columns={col: "key"}).sort_values("market_eur", ascending=False)
    return engine._py(mw.to_dict("records"))


def market_view(st: GameState) -> dict:
    wk = st.market_week()
    prods = by(st, "MATERIAL_DESCRIPTION", wk)
    gaps = [p["key"] for p in prods if p["our_boxes"] == 0 and p["market_boxes"] > 0]
    undercut = [p for p in prods if p["our_boxes"] > 0 and p["rivals_price"] and p["our_price"]
                and p["our_price"] - p["rivals_price"] >= st.r.undercut_gap]
    return engine._py({"week": wk, "weeks": weekly(st), "products": prods, "channels": by(st, "DISTRIBUTION_CHANNEL", wk),
                       "regions": by(st, "AREA", wk), "products_only_rivals_sell": gaps,
                       "we_are_dearer_by_1_or_more": [{"product": p["key"], "ours": p["our_price"], "rivals": p["rivals_price"]}
                                                      for p in undercut],
                       "note": "Weekly, all teams. Rivals = market − our sales. A week's numbers appear after its 5th day."})


engine.TOOLS["market_view"] = (market_view, "The market (all teams, weekly): size, our share, rivals' prices and boxes by "
                               "product, channel and region; products only rivals sell; where we are €1+ dearer.")
