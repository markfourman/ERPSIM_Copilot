"""Data Breach mode: when OData shows every team's data, compare strategies and find gaps (deck slide 18).

Teams are told apart by the material-code prefix (AA-T01 = team A) or the company code. Every number here
is computed from the breached feed; the countermeasures are simple rules for the team to judge, not orders.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .config import CENTRAL, PRODUCT_KEYS, REGION_KEYS, REGIONS


def _py(x):
    from .engine import _py as conv
    return conv(x)


def analyse(st, window: int = 3) -> dict:
    if not st.breach:
        return {"available": False, "message": "Only one team in the feed: no Data Breach yet. This tab fills in by "
                                               "itself when the feed starts showing other teams."}
    A = st.all
    s, inv, po, tr, cv, ce = (A.get(x, pd.DataFrame()) for x in ("Sales", "Inventory", "Purchase_Orders",
                                                                    "Stock_Transfers", "Company_Valuation",
                                                                    "Carbon_Emissions"))
    day = st.day
    lo = day - window + 1
    teams = st.teams
    rows, price_board = [], {k: {} for k in PRODUCT_KEYS}
    sw = s[(s["day"] >= lo) & (s["day"] <= day)] if not s.empty else s
    total_rev = float(sw["value"].sum()) if not sw.empty and "value" in sw else 0.0
    for t in teams:
        x = sw[sw["team"] == t] if not sw.empty else sw
        units = float(x["qty"].sum()) if not x.empty else 0.0
        rev = float(x["value"].sum()) if not x.empty and "value" in x else 0.0
        cost = float(x["cost"].sum()) if not x.empty and "cost" in x else 0.0
        row = {"team": t, "ours": t == st.team, "units_per_day": round(units / window),
               "revenue_share": round(rev / total_rev, 3) if total_rev else None,
               "gross_margin_pct": round((rev - cost) / rev * 100, 1) if rev else None}
        for k in PRODUCT_KEYS:
            y = x[x["product"] == k] if not x.empty else x
            q = float(y["qty"].sum()) if not y.empty else 0.0
            pr = round(float(y["value"].sum()) / q, 2) if q else None
            price_board[k][t] = pr
            row[f"price_{k}"] = pr
            row[f"units_{k}"] = round(q / window)
        if not x.empty:
            row["central_share"] = round(float(x.loc[x["loc"].astype(str).str.strip() == CENTRAL, "qty"].sum()) / units, 3) if units and "loc" in x else None
            for r in REGION_KEYS:
                row[f"share_{r}"] = round(float(x.loc[x["region"] == r, "qty"].sum()) / units, 3) if units else None
        # stock and stock-outs today
        if not inv.empty:
            iv = inv[(inv["team"] == t) & (inv["day"] == day)]
            row["stock_total"] = int(iv["stock"].sum()) if not iv.empty else None
            reg = iv[iv["loc"].isin([REGIONS[r]["loc"] for r in REGION_KEYS])] if not iv.empty else iv
            row["regional_stockouts"] = int((reg["stock"] <= 0).sum()) if not reg.empty else None
        # purchasing
        if not po.empty:
            p10 = po[(po["team"] == t) & (po["day"] > day - 10)]
            q = float(p10["qty"].sum()) if not p10.empty else 0.0
            if "vendor" in p10 and q:
                row["share_V08"] = round(float(p10.loc[p10["vendor"].str.upper() == "V08", "qty"].sum()) / q, 2)
            key = "po" if "po" in p10 else "day"
            row["pos_last_10d"] = int(p10[key].nunique()) if not p10.empty else 0
        if not tr.empty:
            t10 = tr[(tr["team"] == t) & (tr["day"] > day - 10) & (tr["qty"] > 0)]
            locc = "loc" if "loc" in t10 else "region"
            row["trucks_last_10d"] = int(t10.groupby(["day", locc]).ngroups) if not t10.empty else 0
        # carbon per unit (game table if it has team info)
        if not ce.empty and "team" in ce and "kg" in ce and ce["team"].notna().any() and ce["kg"].notna().any():
            c5 = ce[(ce["team"] == t) & (ce["day"] > day - 5)]
            u5 = float(s[(s["team"] == t) & (s["day"] > day - 5)]["qty"].sum()) if not s.empty else 0.0
            row["kg_per_unit"] = round(float(c5["kg"].sum()) / u5, 2) if u5 else None
        # valuation
        if not cv.empty and "team" in cv and cv["team"].notna().any():
            v = cv[cv["team"] == t]
            if not v.empty:
                last = v[v["day"] == v["day"].max()].iloc[-1]
                row["valuation"] = round(float(last.get("valuation", np.nan)), 0) if "valuation" in v else None
                row["profit"] = round(float(last.get("profit", np.nan)), 0) if "profit" in v else None
                row["rating"] = last.get("rating") if "rating" in v else None
        rows.append(row)
    df = pd.DataFrame(rows)
    rivals = df[~df["ours"]] if not df.empty else df
    ours = df[df["ours"]].iloc[0].to_dict() if (not df.empty and df["ours"].any()) else {}

    from .engine import product_costs
    costs = product_costs(st)
    products, measures = [], []
    for k in PRODUCT_KEYS:
        rp = [v for t, v in price_board[k].items() if t != st.team and v]
        our_p = price_board[k].get(st.team) or st.price_now(k)[0]
        cost = costs[k]["true_cost"]
        med = float(np.median(rp)) if rp else None
        cheapest_team = min(((v, t) for t, v in price_board[k].items() if t != st.team and v), default=(None, None))
        products.append({"product": k, "name": st.name(k), "our_price": our_p, "rivals_median": round(med, 2) if med else None,
                         "rivals_min": round(min(rp), 2) if rp else None, "rivals_max": round(max(rp), 2) if rp else None,
                         "cheapest_rival": cheapest_team[1], "our_true_cost": cost})
        name = st.name(k)
        # customers react to euros, not percent (Dec 1: ~19% of units per €1 on every product), so the steps are in €
        if med and our_p - med > 1.5:
            measures.append(f"{name}: we're €{our_p - med:.2f} above the rivals' median (€{med:.2f}). Each €1 costs ~19% "
                            "of its units: if they're slipping, step down €1-2; if we still sell out, stay.")
        if med and med - our_p > 1.0:
            measures.append(f"{name}: we're €{med - our_p:.2f} below the median (€{med:.2f}): room to raise €0.50-1 "
                            "without being the dearest.")
        if rp and min(rp) < cost:
            measures.append(f"{name}: Team {cheapest_team[1]} sells at €{min(rp):.2f}, below our true cost €{cost:.2f}. "
                            "Don't follow: they lose money on every unit (or let them run out).")
    gaps = []
    if not inv.empty:
        today_inv = inv[inv["day"] == day]
        active_rivals = [t for t in teams if t != st.team]
        for k in PRODUCT_KEYS:
            for r in REGION_KEYS:
                x = today_inv[(today_inv["product"] == k) & (today_inv["loc"] == REGIONS[r]["loc"]) & (today_inv["team"] != st.team)]
                empty = sorted(x.loc[x["stock"] <= 0, "team"].unique().tolist())
                if active_rivals and len(empty) >= max(2, len(active_rivals) / 2):
                    gaps.append({"product": st.name(k), "region": REGIONS[r]["name"], "rivals_out": empty,
                                 "rivals_total": len(active_rivals)})
                    measures.append(f"Gap: {len(empty)} of {len(active_rivals)} rivals are out of {st.name(k)} in "
                                    f"{REGIONS[r]['name']}. Keep ours stocked there (raise its pull target) and "
                                    "consider +€0.50-1.")
    if "kg_per_unit" in df and ours.get("kg_per_unit") and rivals["kg_per_unit"].notna().any():
        med_kg = float(rivals["kg_per_unit"].median())
        if ours["kg_per_unit"] > med_kg * 1.15:
            measures.append(f"Rivals are greener ({med_kg:.1f} vs our {ours['kg_per_unit']:.1f} kg CO2e per unit sold). "
                            "Customers pay more for greener firms: cut central orders, trucks and POs first.")
    if "valuation" in df and df["valuation"].notna().any():
        lead = df.sort_values("valuation", ascending=False).iloc[0]
        if lead["team"] != st.team:
            bits = []
            if lead.get("gross_margin_pct") is not None and ours.get("gross_margin_pct") is not None:
                bits.append(f"gross margin {lead['gross_margin_pct']}% vs our {ours['gross_margin_pct']}%")
            if lead.get("share_V08") is not None:
                bits.append(f"{lead['share_V08']:.0%} of units from V08")
            if lead.get("central_share") is not None:
                bits.append(f"{lead['central_share']:.0%} of units from the main warehouse")
            measures.append(f"Leader is Team {lead['team']}: " + ", ".join(bits) + ".")
    measures.append("They can see our data too: expect copying. Small, frequent price steps are harder to read.")
    rank = None
    if "valuation" in df and df["valuation"].notna().any():
        order = df.sort_values("valuation", ascending=False)["team"].tolist()
        rank = order.index(st.team) + 1 if st.team in order else None
    return _py({"available": True, "window_days": window, "teams": rows, "products": products, "gaps": gaps,
                "countermeasures": measures, "our_rank_by_valuation": rank, "teams_count": len(teams)})


def summary(st, window: int = 5) -> dict:
    """The Data Breach view in one screen: who leads, a few plain numbers per ACTIVE team, and at most four things
    to do. Teams that sold nothing lately are listed apart (Dec 1 evening: C and E never played). The full analyse()
    output stays available for the detail tables."""
    full = analyse(st, window=3)
    if not full.get("available"):
        return full
    A = st.all
    s, po, ce, fp = (A.get(x, pd.DataFrame()) for x in ("Sales", "Purchase_Orders", "Carbon_Emissions", "Financial_Postings"))
    day = st.day
    upto = lambda df: df[df["day"] <= day] if (not df.empty and "day" in df and day) else df
    s, po, ce, fp = upto(s), upto(po), upto(ce), upto(fp)
    active = set()
    if not s.empty and "team" in s:
        active = {t for t in s[s["day"] > day - window]["team"].dropna().unique() if t}
    rows = {r["team"]: r for r in full["teams"]}
    inactive = sorted(t for t in rows if t not in active and t != st.team)
    cards = []
    for t, r in rows.items():
        if t in inactive:
            continue
        x = s[s["team"] == t] if not s.empty else s
        units = float(x["qty"].sum()) if not x.empty else 0.0
        recent = x[x["day"] > day - window] if not x.empty else x
        kg = float(ce.loc[ce["team"] == t, "kg"].sum()) if not ce.empty and "team" in ce and "kg" in ce else None
        tax = None
        if not fp.empty and {"team", "account", "amount"} <= set(fp.columns):
            f_ = fp[(fp["team"] == t) & fp["account"].astype(str).str.contains("Carbon", case=False, na=False)]
            tax = round(float(f_["amount"].abs().sum())) if not f_.empty else 0
        sup = None
        if not po.empty and {"team", "vendor", "qty"} <= set(po.columns):
            p_ = po[po["team"] == t]
            q = float(p_["qty"].sum())
            if q:
                v8 = float(p_.loc[p_["vendor"].astype(str).str.upper() == "V08", "qty"].sum()) / q
                sup = "V08" if v8 >= 0.7 else "V04" if v8 <= 0.3 else f"both ({v8:.0%} V08)"
        cards.append({"team": t, "ours": t == st.team, "valuation": r.get("valuation"), "profit": r.get("profit"),
                      "units_per_day": round(float(recent["qty"].sum()) / window) if not recent.empty else 0,
                      "margin_pct": round((float(x["value"].sum()) - float(x["cost"].sum())) / float(x["value"].sum()) * 100, 1)
                      if not x.empty and "cost" in x and float(x["value"].sum()) else None,
                      "kg_per_unit": round(kg / units, 2) if kg and units else None, "carbon_tax": tax,
                      "supplier": sup, "trucks_10d": r.get("trucks_last_10d"), "pos_10d": r.get("pos_last_10d"),
                      "main_wh_share": r.get("central_share"), "empty_shelves": r.get("regional_stockouts")})
    cards.sort(key=lambda c: -(c["valuation"] if c["valuation"] is not None else -1e12))
    for i, c in enumerate(cards, 1):
        c["rank"] = i
    ours = next((c for c in cards if c["ours"]), None)
    rivals_active = [c["team"] for c in cards if not c["ours"]]
    todo = []
    lead = cards[0] if cards else None
    if lead and ours and lead["team"] != ours["team"]:
        gap = (lead["valuation"] or 0) - (ours["valuation"] or 0)
        why = []
        if lead.get("carbon_tax") is not None and ours.get("carbon_tax") is not None and lead["carbon_tax"] < ours["carbon_tax"] * 0.8:
            why.append(f"less carbon tax (€{lead['carbon_tax']:,} vs our €{ours['carbon_tax']:,})")
        if lead.get("units_per_day") and ours.get("units_per_day") is not None and lead["units_per_day"] > ours["units_per_day"] * 1.15:
            why.append(f"sells more ({lead['units_per_day']:,} vs our {ours['units_per_day']:,} units a day)")
        if lead.get("margin_pct") is not None and ours.get("margin_pct") is not None and lead["margin_pct"] > ours["margin_pct"] + 2:
            why.append(f"wider margin ({lead['margin_pct']:.0f}% vs our {ours['margin_pct']:.0f}%)")
        todo.append(f"Team {lead['team']} leads by ~€{gap:,.0f}" + (": " + ", ".join(why) if why else "") + ".")
    elif ours and len(cards) > 1:
        nxt = cards[1]
        todo.append(f"We lead Team {nxt['team']} by ~€{(ours['valuation'] or 0) - (nxt['valuation'] or 0):,.0f}. A big carbon "
                    "bill is the quickest way to lose it (Dec 1 evening: −€227k in one day).")
    gaps = []
    for g in full["gaps"]:
        out_ = [t for t in g["rivals_out"] if t in rivals_active]
        if rivals_active and len(out_) >= max(2, (len(rivals_active) + 1) // 2):
            gaps.append({**g, "rivals_out": out_, "rivals_total": len(rivals_active)})
    if gaps:
        g = gaps[0]
        todo.append(f"{g['product']} in {g['region']}: {len(g['rivals_out'])} of {len(rivals_active)} active rivals are out. "
                    "Keep ours stocked there (raise its Pull target); +€0.50-1 is fine.")
    todo += [m for m in full["countermeasures"] if "below our true cost" in m][:1]
    todo += [m for m in full["countermeasures"] if "above the rivals' median" in m or "below the median" in m][:1]
    todo.append("They see our data too: small, frequent price steps are harder to copy.")
    chart = [{"team": f"Team {c['team']}" + (" (us)" if c["ours"] else ""), "valuation": c["valuation"] or 0,
              "ours": c["ours"]} for c in cards]
    return _py({"available": True, "teams_in_feed": full["teams_count"], "active": len(cards), "inactive": inactive,
                "our_rank": ours["rank"] if ours else None, "cards": cards, "todo": todo[:4], "chart": chart,
                "products": full["products"], "gaps": gaps, "full_rows": full["teams"],
                "window_days": full["window_days"]})
