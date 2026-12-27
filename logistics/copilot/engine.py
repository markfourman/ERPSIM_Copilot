"""The co-pilot's calculator for the Logistics Sustainability game. Deterministic rules; the chat explains them.

Every public function takes a GameState and returns a plain JSON-safe dict, so the AI can read it as a tool.
The rule of thumb behind everything: judge decisions by PROFIT PER DAY (units x true margin), never by units
sold or by margin % alone, and never price below the true cost (end-of-game stock is valued at cost).
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

from . import detect
from . import economics as eco
from .config import CENTRAL, DEMAND_PRIOR_AT_LIST, ORDER_SIZE, PRODUCT_KEYS, REGION_KEYS, REGIONS
from .disruptions import CATALOG, COLD_SPELL_KG_UNIT, DECREE_TAX, describe, supplier_size, warehouse_name
from .elasticity import best_price, in_stock_days, price_response, price_tests
from .model import GameState


def _py(x):
    if isinstance(x, dict):
        return {str(k): _py(v) for k, v in x.items()}
    if isinstance(x, (list, tuple, set)):
        return [_py(v) for v in x]
    if hasattr(x, "item"):
        x = x.item()
    if isinstance(x, float) and (math.isnan(x) or math.isinf(x)):
        return None
    return x


def _r(x, n=2):
    return None if x is None else round(float(x), n)


# ------------------------------------------------------------------ vendors and costs
def chosen_vendor(st: GameState, key: str) -> str:
    v = st.s.vendor_choice.get(key)
    if v in ("V04", "V08"):
        return v
    return recommended_vendors(st)["choice"].get(key, "V04")


def recommended_vendors(st: GameState) -> dict:
    cache = st.__dict__.setdefault("_vendor_plan", None)
    if cache is None:
        units = {k: max(1.0, st.demand(k)["units_per_day"]) * st.po_cycle for k in PRODUCT_KEYS}
        cache = eco.supplier_plan(st.s, st.p, units)
        st.__dict__["_vendor_plan"] = cache
    return cache


def vendor_decision(st: GameState, units: dict | None = None) -> dict:
    """V04 or V08 for the PO about to be made (units = product -> qty; default: one PO cycle of planned demand).

    Game 4: 4,296 units went to V08 on days 14/17/19 and cost about €4,900 more than V04 (net of the lower fee).
    V08 is ~5% dearer per unit and saves 0.4 kg a unit; it only wins per unit above ~€2.90/kg of tax (Milk).
    """
    s, p = st.s, st.p
    if units is None:
        units = {k: max(1.0, st.demand(k)["units_per_day"]) * st.po_cycle for k in PRODUCT_KEYS}
    units = {k: max(0.0, float(units.get(k, 0) or 0)) for k in PRODUCT_KEYS}
    all4 = {k: "V04" for k in PRODUCT_KEYS}
    all8 = {k: "V08" for k in PRODUCT_KEYS}
    c4, c8 = eco.cycle_cost(s, p, units, all4), eco.cycle_cost(s, p, units, all8)
    table = eco.vendor_table(s, p)
    plan = recommended_vendors(st)
    choice = plan["choice"]
    all04 = all(choice.get(k, "V04") == "V04" for k in PRODUCT_KEYS if units[k] > 0)
    hits = {v: st.p.counts.get(f"supplier_{v.lower()}", 0) for v in ("V04", "V08")}
    be = [r["break_even_tax"] for r in table if r["break_even_tax"]]
    lowest = min(be) if be else None
    rows = [{"product": r["name"], "units": round(units[r["product"]]),
             "V04 €": r["V04_price"], "V08 €": r["V08_price"], "V04 all-in €": r["V04_all_in"], "V08 all-in €": r["V08_all_in"],
             "cheaper per unit": r["cheaper_per_unit"], "V08 wins above tax €/kg": r["break_even_tax"]} for r in table]
    q = sum(units.values())
    if all04:
        verdict = "V04 on every line"
        why = (f"V08 would cost about €{c8 - c4:,.0f} more on this order ({q:,.0f} units): ~5% dearer per unit, and its "
               f"lower PO fee doesn't cover that. V08 only wins per unit above €{lowest:.2f}/kg of carbon tax "
               f"(now €{p.tax:.2f}).") if lowest else "V04 is cheaper."
        cheaper8 = [r["product"] for r in rows if r["cheaper per unit"] == "V08"]
        if cheaper8:   # Dec 2: rows said V08 for Milk/Yoghurt, the team split the PO, and it cost ~€1,350 more
            why += (" " + " and ".join(cheaper8) + " look cheaper at V08 per unit, but moving them adds a second PO "
                    "(fee + kg) that costs more than it saves. Keep the whole PO on V04.")
    else:
        verdict = "Split: " + ", ".join(f"{st.name(k)} {v}" for k, v in choice.items() if units[k] > 0)
        why = (f"With the current tax/disruptions the cheapest mix saves €{plan['saving_vs_all_V04']:,.0f} vs all-V04. "
               "ME59N makes one PO per vendor (one more fee).")
    return {"verdict": verdict, "all_v04": all04, "v08_extra_eur": round(c8 - c4), "units": round(q),
            "tax": p.tax, "lowest_break_even_tax": lowest, "why": why, "rows": rows, "choice": choice,
            "check": "Before MD01: supplier V04 for all six products. After ME59N: every PO line says V04."
                     if all04 else "Before MD01: set each product's supplier as listed. After ME59N: check each line."}


def actual_unit_cost(st: GameState, key: str, days: int | None = None) -> float | None:
    """The game's own cost per unit sold (Sales COST / QUANTITY). It includes the PO fees the game adds to stock
    value and the real supplier mix, so it catches costs our model can't see (practice Nov 25: Cheese)."""
    s = st.sales
    if s.empty or "cost" not in s or s["cost"].isna().all():
        return None
    days = days or st.r.actual_cost_days
    x = s[(s["product"] == key) & (s["day"] > st.day - days) & (s["day"] <= st.day) & (s["qty"] > 0)]
    q = float(x["qty"].sum())
    return round(float(x["cost"].sum()) / q, 2) if q >= 10 else None


def product_costs(st: GameState) -> dict:
    cache = st.__dict__.get("_costs")
    if cache is None:
        vol = st.volumes()
        cache = {}
        for k in PRODUCT_KEYS:
            c = eco.true_cost(st.s, st.p, k, chosen_vendor(st, k), vol)
            c["cost_source"] = "model (Job Aid prices + fee shares)"
            game = actual_unit_cost(st, k)
            if game is not None:
                # swap the modelled purchase price + PO share for the game's own cost; keep carbon, truck, order shares
                game_total = round(game + c["product_carbon"] + c["truck_share"] + c["order_share"], 2)
                c["game_unit_cost"] = game
                if game_total > c["true_cost"]:
                    c["true_cost"] = game_total
                    c["floor"] = round(game_total * (1 + st.r.floor_margin), 2)
                    c["cost_source"] = "game's own cost per unit (COGS) + carbon and transport shares"
            cache[k] = c
        st.__dict__["_costs"] = cache
    return cache


def supplier_table(st: GameState) -> dict:
    rows = eco.vendor_table(st.s, st.p)
    plan = recommended_vendors(st)
    for r in rows:
        r["recommended"] = plan["choice"].get(r["product"])
        r["you_set"] = st.s.vendor_choice.get(r["product"], "")
    return _py({"tax_now": st.p.tax, "products": rows, "cycle_plan": plan,
                "po_cost": {v: round(eco.po_cost(st.p, v), 2) for v in ("V04", "V08")},
                "how_to_read": "all_in = unit price + kg x tax. break_even_tax = the tax at which V08 becomes cheaper "
                               "per unit. The cycle plan adds the PO fees: each vendor used is one more PO."})


# ------------------------------------------------------------------ snapshot and product table
def snapshot(st: GameState) -> dict:
    v = st.valuation_row()
    lg = st.s.logistics
    total = st.total_stock()
    over_eur, over_kg = eco.storage_cost(st.p, total, lg.storage_free)
    c = st.carbon
    kg_last = float(c.loc[c["day"] == st.day, "kg"].sum()) if not c.empty else None
    last_units = st.sold(days=1)
    return _py({
        "day": st.day, "round": st.round, "day_in_round": st.day_in_round, "rounds": st.r.rounds,
        "days_left": max(0, st.r.rounds * st.r.days_per_round - st.day), "team": st.team, "team_code": st.s.team_code,
        "data": "SIMULATED demo data" if st.demo else "live/saved game data", "breach_mode": st.breach,
        "teams_in_feed": st.teams, "valuation": v.get("valuation"), "profit": v.get("profit"), "cash": v.get("cash"),
        "loan": v.get("loan"), "rating": v.get("rating"), "company_risk_pct": v.get("risk"),
        "units_sold_today": last_units, "revenue_today": round(st.revenue(1)), "gross_profit_today": round(st.gross_profit(1)),
        "units_per_day_3d": round(st.sold(days=3) / max(1, min(3, st.day))),
        "total_stock": round(total), "storage_free": lg.storage_free, "storage_use": round(total / lg.storage_free, 2),
        "overflow_cost_per_day": over_eur, "overflow_kg_per_day": over_kg,
        "stock_peak_so_far": _peak_so_far(st), "days_started_over_4000_so_far": _days_over(st),
        "carbon_tax_per_kg": st.p.tax, "carbon_kg_today": kg_last, "tax_detected_by_round": st.implied_tax(),
        "carbon_tax_today": round(kg_last * st.p.tax, 2) if kg_last is not None else None,
        "active_disruptions": [describe(d) for d in st.s.disruptions + st.extra + st.auto],
        "valuation_per_euro_profit": round(eco.valuation_multiplier(st.s, float(v.get("risk") or 3.0)), 1),
    })


def _days_over(st: GameState) -> int:
    free = st.s.logistics.storage_free
    return sum(1 for d in range(1, st.day + 1) if st.opening(None, None, d) > free)


def _peak_so_far(st: GameState) -> int:
    return round(max([st.opening(None, None, d) for d in range(1, st.day + 1)] or [0]))


def product_table(st: GameState) -> list[dict]:
    costs = product_costs(st)
    rows = []
    for k in PRODUCT_KEYS:
        price, src = st.price_now(k)
        c = costs[k]
        dem = st.demand(k)
        stock = st.stock_now(key=k)
        margin = price - c["true_cost"]
        regions = {}
        for r in REGION_KEYS:
            dr = st.demand(k, r)["units_per_day"]
            sr = st.stock_now(REGIONS[r]["loc"], k)
            regions[r] = {"stock": round(sr), "demand": dr, "cover_days": round(sr / dr, 1) if dr > 0 else None}
        rows.append({
            "product": k, "name": st.name(k), "code": st.code(k), "price": price, "price_source": src,
            "vendor": chosen_vendor(st, k), "true_cost": c["true_cost"], "floor": c["floor"],
            "cost_source": c.get("cost_source"), "game_unit_cost": c.get("game_unit_cost"),
            "margin": round(margin, 2), "margin_pct": round(margin / price * 100, 1) if price else None,
            "demand_per_day": dem["units_per_day"], "demand_is_lower_bound": dem["lower_bound"],
            "demand_source": dem.get("source"),
            "sold_today": st.sold(k, 1), "sold_3d": st.sold(k, 3), "profit_per_day": round(dem["units_per_day"] * margin),
            "stock_total": round(stock), "stock_central": round(st.stock_now(CENTRAL, k)), "regions": regions,
            "on_order": round(st.on_order(k)), "next_arrival_day": st.next_arrival(k),
            "cover_days": round(stock / dem["units_per_day"], 1) if dem["units_per_day"] > 0 else None,
            "carbon_share_of_margin": round(st.p.unit_kg[c["vendor"]][k] * st.p.tax / margin * 100, 1) if margin > 0 else None,
        })
    return _py(rows)


# ------------------------------------------------------------------ prices
def sustainable_units_per_day(st: GameState) -> float:
    """Roughly the most units/day we can keep on the shelves with 4,000 units of space: one PO cycle plus the lead
    time and the regional buffers must fit (rehearsal simulation: ~470/day with a 5-day PO cycle)."""
    r = st.r
    return 0.95 * st.s.logistics.storage_free / max(1.0, st.po_cycle + 3.0)


def target_prices(st: GameState) -> dict:
    """PRICE = full unit cost + the same euro margin on every product (+ the same euros on all if storage binds).

    Why the same euros: customers react to the euro gap (16-22% fewer units per €1, every product, every game), so
    the profit-maximising margin per unit is the same for all products: about 1 / 0.21 = €4.75 in the Dec 1-2 market
    (1 / 0.17 = €5.90 in practice); setting €5.00. Dec 2: our flat ~€7.50 gross a unit sold 2,391 Cheese; Team A's
    €11.38 sold 1,006.
    Milk and Yoghurt end up ~25% above cost, Cheese and Cream ~7-8% (about their list price). Rivals' prices barely
    matter (a rival €10 cheaper costs us ~10-14% of units), so a fire sale next door is no reason to cut."""
    cache = st.__dict__.get("_targets")
    if cache is not None:
        return cache
    r = st.r
    costs = product_costs(st)
    dm = st.demand_model
    base = {k: costs[k]["true_cost"] + r.target_margin_eur for k in PRODUCT_KEYS}
    want = sum(dm.rate(k, price=base[k]) for k in PRODUCT_KEYS)
    cap = sustainable_units_per_day(st)
    adj = 0.0
    if want > cap > 0 and st.day >= 3:      # before day 3 nothing has sold from a region yet: the level is mostly prior
        adj = min(4.0, math.log(want / cap) / dm.alpha)
    cache = {"prices": {k: round(base[k] + adj, 2) for k in PRODUCT_KEYS}, "capacity_raise_eur": round(adj, 2),
             "units_per_day_at_target": round(sum(dm.rate(k, price=base[k] + adj) for k in PRODUCT_KEYS)),
             "sustainable_units_per_day": round(cap), "margin_eur": r.target_margin_eur}
    st.__dict__["_targets"] = cache
    return cache


def price_severity(price: float, target: float, floor: float) -> str:
    """How far a price is from where it should be: critical = below cost, high = more than €2 off target (≈30% of the
    units or of the margin), medium = €0.50-2 off, ok = within €0.50."""
    if price < floor - 0.005:
        return "critical"
    gap = abs(price - target)
    return "high" if gap > 2.0 else "medium" if gap > 0.5 else "ok"


def price_war(st: GameState) -> list[dict]:
    """Products the rest of the market sells below OUR full cost (last full week of the Market table). Games 3-4: the
    newcomers fire-sold at a loss; our own sales hardly moved (-1 to -1.5% per €1 they undercut), so hold the target."""
    costs = product_costs(st)
    out = []
    for k, m in st.market_prices().items():
        riv = m.get("rivals_avg_price")
        if riv is not None and riv < costs[k]["true_cost"] - 0.5:
            out.append({"product": k, "name": st.name(k), "rivals_avg_price": riv, "our_cost": costs[k]["true_cost"],
                        "week": m.get("week")})
    return out


def vendor_check(st: GameState, days: int = 3) -> list[dict]:
    """POs in the feed that went to a vendor other than the plan (games 1, 2 and 4: 26-54% of our units came from V08
    at +5% a unit; game 4 alone: +€6,267, most of the gap to the winner)."""
    po = st.pos_all
    if po.empty or "vendor" not in po:
        return []
    out = []
    recent = po[po["day"] > st.day - days] if "day" in po else po
    for (d, v), g in recent.groupby(["day", "vendor"]):
        v = str(v).upper()
        plan = {k: chosen_vendor(st, k) for k in g["product"].unique()}
        wrong = g[[plan.get(k) != v for k in g["product"]]]
        if wrong.empty:
            continue
        extra = sum(float(q) * (st.s.product(k)[v] - st.s.product(k)[plan[k]]) for k, q in zip(wrong["product"], wrong["qty"])
                    if v in ("V04", "V08"))
        out.append({"day": int(d), "vendor": v, "units": int(wrong["qty"].sum()), "extra_eur": round(extra),
                    "products": sorted({st.name(k) for k in wrong["product"]})})
    return out


def price_ladder(st: GameState, key: str, center: float, true_cost: float) -> list[dict]:
    dm = st.demand_model
    out = []
    for d in (-2, -1, 0, 1, 2):
        p = round(center + d, 2)
        u = dm.rate(key, price=p)
        out.append({"price": p, "units_per_day": round(u, 1), "profit_per_day": round(u * (p - true_cost))})
    return out


STUCK_P0 = 0.05          # nothing sold although the practice games would give < 5% odds of that: the price is the problem


def stuck_products(st: GameState) -> dict:
    """Products that sold NOTHING anywhere (regions and main warehouse) for the last complete days while at least one
    region had at least half an order's worth on the shelf.

    Game 4: our Cheese reached the regions on day 3 and sold nothing until day 12 (priced far above target), while its
    650 units took space Milk could have used. Orders are lumpy (Cheese ~19 units an order, Cream ~22), so one region
    with no sale in a day is normal; the whole map for days in a row is not. The odds come from the practice games'
    demand at the price we charged (P(no order) = exp(-expected orders)), not this game's model, which would learn
    "no demand" from the same empty days.

    Fires when: 2 days with no sale, odds < 5% and the price is over target (go back to target); or 3 days with odds
    < 5% (cut €1); or 4+ days whatever the odds (cut €2). Backtest (4 games, all teams): the 2-day rule alone on
    prices AT target would also have cut Milk on two ordinary quiet days in game 3, so at target it waits a 3rd day.
    """
    cache = st.__dict__.get("_stuck")
    if cache is not None:
        return cache
    out = {}
    dm = st.demand_model
    s = st.sales
    tg = target_prices(st)["prices"]
    for k in PRODUCT_KEYS:
        half = 0.5 * ORDER_SIZE.get(k, 20)
        zero, lam, regs = 0, 0.0, set()
        for d in range(st.day, max(0, st.day - 10), -1):
            if not dm._day_complete(d):
                continue
            sold = float(s[(s["product"] == k) & (s["day"] == d)]["qty"].sum()) if not s.empty else 0.0
            stocked = [rg for rg in REGION_KEYS if st.opening(REGIONS[rg]["loc"], k, d) >= half]
            if sold > 0 or not stocked:
                break
            zero += 1
            regs |= set(stocked)
            p = dm._prices.get((k, d), dm.list[k])
            f = math.exp(-dm.alpha * max(-10.0, min(10.0, p - dm.list[k])))
            lam += sum(DEMAND_PRIOR_AT_LIST[k][rg] * dm.level for rg in stocked) * f / max(1, ORDER_SIZE.get(k, 20))
        if zero < 2:
            continue
        p0 = math.exp(-lam)
        over = st.price_now(k)[0] > tg[k] + 0.5
        if (zero >= 2 and p0 < STUCK_P0 and over) or (zero >= 3 and p0 < STUCK_P0) or zero >= 4:
            out[k] = {"product": k, "name": st.name(k), "days": zero, "p_no_sale": round(p0, 3), "over_target": over,
                      "regions": [REGIONS[rg]["name"] for rg in REGION_KEYS if rg in regs],
                      "stock": round(st.stock_now(key=k))}
    st.__dict__["_stuck"] = out
    return out


MARKET_SHIFT_FLAG = 0.30  # same-client practice games drifted up to 25 points from the practice split (stocking,
                          # stockouts); 30+ points means this market really differs


def _market_frame(st: GameState):
    m = st.df("Market")
    if m is None or m.empty or not {"period", "qty", "product", "region"} <= set(m.columns):
        return None
    if "company" in m and m["company"].nunique() > 1:           # exports hold one identical copy per company
        m = m[m["company"] == m["company"].iloc[0]]
    m = m[m["period"] <= st.day // 5]
    return m if not m.empty else None


from .demand import market_shares  # noqa: E402  (re-exported: engine.market_shares)


def market_check(st: GameState) -> dict:
    """What the whole market (Market table) says that our own sales can't: where each product sells, the product mix,
    the market's average price, and whether this market differs from the four practice games."""
    m = _market_frame(st)
    if m is None:
        return {"available": False, "why": "The Market table appears after the first 5 days (one row per product × "
                                           "region, every 5 days)."}
    ms = market_shares(st) or {"share": {}}
    last = int(m["period"].max())
    days = 5 * m["period"].nunique()
    prior_tot = {k: sum(DEMAND_PRIOR_AT_LIST[k].values()) for k in PRODUCT_KEYS}
    mtot = float(m["qty"].sum()) or 1.0
    teams = len(st.teams) if st.teams else None
    costs = product_costs(st)
    tg = target_prices(st)["prices"]
    rows, notes = [], []
    for k in PRODUCT_KEYS:
        x = m[m["product"] == k]
        y = x[x["period"] == last]
        q = float(y["qty"].sum())
        avg = float(y["value"].sum()) / q if q and "value" in y else None
        sh = ms["share"].get(k)
        pr_sh = {rg: DEMAND_PRIOR_AT_LIST[k][rg] / prior_tot[k] for rg in REGION_KEYS}
        mix = float(x["qty"].sum()) / mtot
        ours = 0.0
        if not st.sales.empty:
            y_ = st.sales[(st.sales["product"] == k) & (st.sales["day"] <= days)]
            ours = float(y_["qty"].sum())
        share = ours / float(x["qty"].sum()) if float(x["qty"].sum()) else None
        row = {"product": k, "name": st.name(k), "market units/day": round(float(x["qty"].sum()) / days, 1),
               "mix %": round(100 * mix, 1), "our share %": round(100 * share, 1) if share is not None else None,
               "split N/S/W %": "/".join(f"{100 * sh[rg]:.0f}" for rg in REGION_KEYS) if sh else "—",
               "practice N/S/W %": "/".join(f"{100 * pr_sh[rg]:.0f}" for rg in REGION_KEYS),
               "market avg €": round(avg, 2) if avg else None, "our target €": tg[k],
               "full cost €": costs[k]["true_cost"]}
        if sh:
            diff = max(abs(sh[rg] - pr_sh[rg]) for rg in REGION_KEYS)
            row["region shift"] = round(100 * diff)
            if diff >= MARKET_SHIFT_FLAG:
                top_m = max(REGION_KEYS, key=lambda rg: sh[rg])
                top_p = max(REGION_KEYS, key=lambda rg: pr_sh[rg])
                where = (f"{REGIONS[top_m]['name']} now ({100 * sh[top_m]:.0f}%), practice said {REGIONS[top_p]['name']}"
                         if top_m != top_p else
                         f"{REGIONS[top_m]['name']} {100 * sh[top_m]:.0f}% vs practice {100 * pr_sh[top_m]:.0f}%")
                notes.append({"level": "do", "product": k, "text": f"{st.name(k)} sells mostly in {where}. Pull targets "
                              "already follow the market's split (demand model); check the Transfers tab."})
        if avg and avg < costs[k]["true_cost"] - 0.5:
            notes.append({"level": "watch", "product": k, "text": f"Market average for {st.name(k)} €{avg:.2f} is below "
                          f"our full cost €{costs[k]['true_cost']:.2f}: someone is fire-selling. Hold our target: each "
                          "€1 rivals undercut costs us only ~1% of units."})
        rows.append(row)
    shares = [r_["our share %"] for r_ in rows if r_.get("our share %")]
    if shares and st.sales is not None and not st.sales.empty:
        avg_sh = sum(shares) / len(shares)
        for r_ in rows:
            if r_.get("our share %") is not None and avg_sh > 0 and r_["our share %"] < 0.5 * avg_sh:
                notes.append({"level": "watch", "product": r_["product"], "text": f"We sold only {r_['our share %']:.0f}% of "
                              f"the market's {r_['name']} (vs ~{avg_sh:.0f}% on our other products): check its price "
                              "vs target and that every region has it."})
    shifted = [r_ for r_ in rows if (r_.get("region shift") or 0) >= 100 * MARKET_SHIFT_FLAG]
    verdict = ("Same pattern as the four practice games." if not shifted else
               f"Different from practice for {', '.join(r_['name'] for r_ in shifted)}: the demand model blends the "
               "market's split in (weight grows with every 5 days).")
    return _py({"available": True, "periods": int(m["period"].nunique()), "last_period": last,
                "days_covered": f"days 1-{5 * last}", "market_units_per_day": round(mtot / days),
                "teams_selling": teams, "rows": rows, "notes": notes, "verdict": verdict,
                "how": "Market = every team's sales by product and region, totalled every 5 days. Units are what SOLD, "
                       "so a product everyone ran out of looks smaller than its demand (Milk in practice): use the split, "
                       "not the mix, to judge demand. The average price "
                       "tells you what rivals charge, but in four games our sales hardly reacted to it (+1% units per "
                       "€1 rivals charge more) while our own price vs list moved sales 16% per €1. So price off our "
                       "own cost + margin; use the Market table for WHERE and HOW MUCH customers buy."})


def price_advice(st: GameState, product: str | None = None) -> dict:
    r = st.r
    out = []
    market = st.market_prices()
    end_day = r.rounds * r.days_per_round
    tg = target_prices(st)
    dm = st.demand_model
    stk = stuck_products(st) if st.day > 1 else {}
    for x in product_table(st):
        k = x["product"]
        if product and product.upper() not in (k, x["name"].upper(), x["code"].upper()):
            continue
        price, floor = x["price"], x["floor"]
        target = tg["prices"][k]
        safe = round(floor + r.min_margin_eur, 2)              # lowest price we will ever suggest
        flags = {rg: st.region_flags(k, rg) for rg in REGION_KEYS}
        never = [REGIONS[rg]["name"] for rg in REGION_KEYS if flags[rg]["never_stocked"]]
        soldout = [REGIONS[rg]["name"] for rg in REGION_KEYS if flags[rg]["sold_out"]]
        stuck = [REGIONS[rg]["name"] for rg in REGION_KEYS if flags[rg]["stuck"]]
        arrival = x["next_arrival_day"]
        total_cover = x["cover_days"]
        changed = st.price_changed_recently(k, r.hold_days)
        gap = target - price
        sig, new, why = "HOLD", price, ""
        far = abs(gap) > 4.0      # more than €4 off target (≈ ±45% units): go straight there, no small steps
        step = lambda g: g if far else max(-r.max_step_eur, min(r.max_step_eur, g))
        if st.day <= 1:
            sig, new, why = "SET", target, ("Day 1: start every product at its target price (full cost + "
                                            f"€{r.target_margin_eur:.2f}). The list prices are only ~10% over cost.")
        elif price < floor - 0.005:
            sig, new = "FLOOR", max(target, safe)
            why = (f"BELOW COST: €{price:.2f} vs cost €{floor:.2f} ({x.get('cost_source')}). Every unit loses "
                   f"€{floor - price:.2f}. Go to €{new:.2f}.")
        elif price < safe - 0.005:
            sig, new = "THIN", max(target, safe)
            why = (f"Thin: only €{price - floor:.2f} above cost €{floor:.2f}. A unit should earn about "
                   f"€{r.target_margin_eur:.2f}; go to €{new:.2f}. Never cut it.")
        elif k in stk and price > safe + 0.005:
            z = stk[k]
            new = round(max(safe, min(target, price - 1.0) if price > target + 0.5 else price - (1.0 if z["days"] < 4 else 2.0)), 2)
            sig = "LOWER"
            why = (f"NOT SELLING: nothing sold anywhere for {z['days']} days although it was on the shelf in "
                   f"{', '.join(z['regions'])} (practice demand gives "
                   + ("under 1%" if z["p_no_sale"] < 0.01 else f"{100 * z['p_no_sale']:.0f}%") + " odds of that). "
                   + (f"Back to target €{target:.2f} now" if price > target + 0.5 else f"−€{price - new:.2f}")
                   + f": its {z['stock']:,} units are blocking space Milk and Yoghurt could use. Don't reorder it until it moves.")
        elif st.day >= end_day - 1:
            sig, why = "HOLD", "Last day(s): hold. Leftover stock is valued at cost; never sell under cost."
        elif changed and not far:
            sig, why = "HOLD", (f"Price changed in the last {r.hold_days} days: wait and read the effect before moving "
                                "again (chasing every day caused the stop-start sales on Nov 25).")
        elif soldout and len(soldout) >= 2 and (arrival is None or arrival > st.day + 2) and (
                total_cover is not None and total_cover < 1.5) and price < target + 2.0:
            sig, new = "STRETCH", round(min(target + 2.0, price + 1.0), 2)
            why = (f"Sold out in {', '.join(soldout)} and almost nothing left anywhere until day {arrival or '?'}: "
                   f"+€1 for now to stretch the stock, back to €{target:.2f} when it lands. Fix supply (Buying).")
        elif stuck and price > target + r.min_step_eur:
            sig, new = "LOWER", round(price + step(gap), 2)
            why = (f"Stock is sitting in {', '.join(stuck)} with no sales for {r.hold_days} days and we are "
                   f"€{price - target:.2f} above target: back toward €{target:.2f}.")
        elif abs(gap) >= r.min_step_eur:
            sig = "RAISE" if gap > 0 else "LOWER"
            new = round(price + step(gap), 2)
            why = (f"Target €{target:.2f} = full cost €{floor:.2f} + €{r.target_margin_eur:.2f}"
                   + (f" + €{tg['capacity_raise_eur']:.2f} (storage can't keep up)" if tg["capacity_raise_eur"] else "")
                   + f". Move €{new - price:+.2f} (≈{(math.exp(-dm.alpha * (new - price)) - 1) * 100:+.0f}% units)."
                   + (" Far off target: go straight there." if far else ""))
        else:
            why = f"At target (€{target:.2f}): hold."
        if soldout and sig in ("HOLD", "RAISE"):
            why += f" Sold out in {', '.join(soldout)}: that's a supply problem: ship/order more, don't chase the price."
        if never:
            why += f" Not stocked in {', '.join(never)}: add Pull targets there (Transfers). Not a price signal."
        if new < safe and sig not in ("FLOOR", "THIN"):
            new, why = max(price, safe), why + f" Kept at or above €{safe:.2f} (cost + €{r.min_margin_eur:.0f})."
        mk = market.get(k, {})
        out.append({**{f: x[f] for f in ("product", "name", "code", "price", "floor", "true_cost", "margin",
                                          "margin_pct", "demand_per_day", "profit_per_day", "cover_days")},
                    "signal": sig, "move_pct": round((new / price - 1) * 100, 1) if price else 0.0,
                    "move_eur": round(new - price, 2), "new_price": round(new, 2), "target_price": target,
                    "why": why.strip(), "lowest_ok_price": safe,
                    "cost_source": x.get("cost_source"), "game_unit_cost": x.get("game_unit_cost"),
                    "sensitivity": f"-{dm.units_change_per_eur() * 100:.0f}% units per €1",
                    "model": x.get("demand_source"), "model_quality": x.get("demand_source"),
                    "best_price_estimate": target, "rivals_avg_price": mk.get("rivals_avg_price"),
                    "market_avg_price": mk.get("market_avg_price"),
                    "not_stocked_in": never, "sold_out_in": soldout, "stuck_in": stuck,
                    "not_selling": k in stk and sig == "LOWER" and why.startswith("NOT SELLING"),
                    "gap_eur": round(price - target, 2), "severity": price_severity(price, target, x["floor"]),
                    "ladder": price_ladder(st, k, target, x["true_cost"])})
    return _py({"day": st.day, "products": out, "targets": tg,
                "rule": f"Target = full cost + €{r.target_margin_eur:.2f} on EVERY product (customers react to euros, "
                        f"not %). Move in steps of at most €{r.max_step_eur:.0f}, hold {r.hold_days} days after a change. "
                        "Sold out = fix supply, not price. One price list for all regions (VK32, channel 16)."})


def price_test_table(st: GameState) -> dict:
    costs = product_costs(st)
    ev = price_tests(st)
    for e in ev:
        c = costs[e["product"]]["true_cost"]
        e["profit_day_before"] = round(e["units_before"] * (e["old_price"] - c))
        e["profit_day_after"] = round(e["units_after"] * (e["new_price"] - c))
        e["verdict"] = ("unclear (sold out during the test)" if e["sold_out_in_window"] else
                        "better" if e["profit_day_after"] > e["profit_day_before"] * 1.02 else
                        "worse" if e["profit_day_after"] < e["profit_day_before"] * 0.98 else "about the same")
    models = {k: price_response(st, k) for k in PRODUCT_KEYS}
    return _py({"tests": ev, "models": models,
                "how": "Raise one group of products 3% for 2 days while the other group holds, then swap. "
                       "The 'adjusted' change removes what the unchanged products did over the same days."})


# ------------------------------------------------------------------ the price we're heading to
def planned_prices(st: GameState) -> dict:
    """Price per product after today's suggested VK32 move: plans for stock use the price customers will see."""
    cache = st.__dict__.get("_planned")
    if cache is None:
        cache = {x["product"]: x["new_price"] for x in price_advice(st)["products"]}
        st.__dict__["_planned"] = cache
    return cache


def plan_prices(st: GameState) -> dict:
    """The price to plan STOCK with. Today's suggested price, unless a price has sat more than €2 from its target for
    `stale_price_days` without being changed: then the price customers actually see (game 4: prices stayed €3-9 above
    target while buying assumed the target, so stock piled up)."""
    cache = st.__dict__.get("_plan_prices")
    if cache is None:
        cache = {}
        r = st.r
        for x in price_advice(st)["products"]:
            k = x["product"]
            stale = (st.day > r.stale_price_days and abs(x["price"] - x["target_price"]) > 2.0
                     and not st.price_changed_recently(k, r.stale_price_days))
            cache[k] = x["price"] if stale else x["new_price"]
        st.__dict__["_plan_prices"] = cache
    return cache


def planned_demand(st: GameState, key: str, region: str | None = None) -> float:
    return st.demand_model.rate(key, region, plan_prices(st).get(key))


def central_sales_advice(st: GameState) -> dict:
    """Main-warehouse direct sales: a safety net for big orders when a region runs out. Each order costs €350 +
    300 kg, so only orders with enough margin should qualify (simulation: Min Qty 100 ≈ same profit as OFF but ~3
    points better fill rate; Min Qty 0 lost €5-10k)."""
    p = st.p
    if st.p.counts.get("hub_gridlock", 0) or st.p.counts.get("carbon_decree", 0):
        return {"advice": "OFF", "min_qty": None,
                "why": "Hub Gridlock / Carbon Decree make each main-warehouse order much dearer in carbon."}
    be = eco.central_order_cost(p) / max(1.0, st.r.target_margin_eur)
    mq = int(max(st.r.central_min_qty, math.ceil(1.6 * be / 10) * 10))
    return {"advice": f"ON, Min Qty {mq}", "min_qty": mq, "break_even_units": round(be),
            "why": f"One main-warehouse order costs €{eco.central_order_cost(p):.0f} (fee + carbon); at about "
                   f"€{st.r.target_margin_eur:.2f} margin a unit it pays from ~{be:.0f} units. Min Qty {mq} keeps only "
                   "the orders that clearly pay. Regions always sell first."}


# ------------------------------------------------------------------ transfers
def transfer_plan(st: GameState, current: dict | None = None) -> dict:
    """ZMB1B Pull targets. current = {"T01|N": 120, ...}: what's typed in SAP now (the app remembers it). A cell is only
    flagged for retyping when the new target differs by more than max(20 units, 20%), so the plan stays stable.

    Game 4: 77% of our empty region-days happened while the main warehouse HAD the product (targets too low or flat,
    not updated as demand grew), and 28 of 61 trucks carried under 100 units. So the plan also shows each region's
    expected truck size and every region that is empty while 03 has stock."""
    from .config import ORDER_SIZE
    r = st.r
    end = r.rounds * r.days_per_round
    current = current if current is not None else (getattr(st.s, "current_targets", None) or {})
    hub = st.p.counts.get("hub_gridlock", 0) > 0 or st.p.counts.get("carbon_decree", 0) > 0
    interval = r.transfer_interval + (1 if hub else 0)
    days_cover = interval + r.transit_days + r.region_safety_days
    grid, flags, short, missing, empty_main = [], [], [], [], []
    trucks = st.truck_days()
    if trucks:
        next_truck = trucks[-1]
        while next_truck < st.day or (next_truck == st.day and st.transferred_on(st.day) > 0):
            next_truck += interval
    else:
        next_truck = st.day + ((interval - (st.day - 2) % interval) % interval) if st.day >= 2 else 2
    wait = (next_truck - st.day) + r.transit_days          # days until the next truck's stock can sell
    to_truck = max(0, next_truck - st.day)
    total_targets = changes = 0
    truck_need = {rg: 0.0 for rg in REGION_KEYS}
    main_left = {k: st.stock_now(CENTRAL, k) for k in PRODUCT_KEYS}
    for k in PRODUCT_KEYS:
        row = {"product": k, "name": st.name(k)}
        for rg in REGION_KEYS:
            d = planned_demand(st, k, rg)
            new = int(max(ORDER_SIZE.get(k, 20), math.ceil(d * days_cover / 10) * 10))
            cur = current.get(f"{k}|{rg}")
            change = cur is None or abs(new - cur) > max(20, r.target_change_pct * max(cur, 1))
            typed = new if change else int(cur)
            stock = st.stock_now(REGIONS[rg]["loc"], k)
            row[rg] = typed
            row[f"{rg}_new"] = new
            row[f"{rg}_current"] = cur
            row[f"{rg}_change"] = bool(change and cur is not None)
            row[f"{rg}_stock"] = round(stock)
            row[f"{rg}_demand"] = round(d, 1)
            row[f"{rg}_cover"] = round(stock / d, 1) if d > 0 else None
            in_sap = int(cur) if cur is not None else typed       # what the truck will actually top up to
            truck_need[rg] += max(0.0, in_sap - max(0.0, stock - d * to_truck))
            total_targets += typed
            changes += int(change and cur is not None)
            fl = st.region_flags(k, rg) if st.day >= 3 else {"never_stocked": False}
            if fl.get("never_stocked"):
                missing.append(f"{REGIONS[rg]['name']} has no {st.name(k)}")
            elif st.day >= 2 and stock <= 0 and main_left[k] > 0:
                empty_main.append({"product": st.name(k), "region": REGIONS[rg]["name"], "main_stock": round(main_left[k]),
                                   "target_now": cur, "target_new": new})
            elif st.day > 1 and d > 0 and stock / d < wait and main_left[k] > 0:
                flags.append(f"{REGIONS[rg]['name']} is nearly out of {st.name(k)} ({stock:.0f} left, sells "
                             f"~{d:.0f}/day; next truck sells from day {next_truck + r.transit_days}).")
                short.append(f"{REGIONS[rg]['name']} {st.name(k)} {stock:.0f} left")
        grid.append(row)
    main_total = sum(main_left.values())
    need_total = sum(truck_need.values())
    scale = min(1.0, main_total / need_total) if need_total > 0 else 1.0
    trucks_next = {REGIONS[rg]["name"]: int(round(truck_need[rg] * scale)) for rg in REGION_KEYS}
    small = ([f"{nm} ~{u} units" for nm, u in trucks_next.items() if 0 < u < r.small_truck_units]
             if next_truck < end else [])
    end_note = ""
    if next_truck == end:
        end_note = (f"The day-{end} truck arrives after the game ends: it can't sell anything. Set the Pull targets to 0 "
                    f"today to save ~€{3 * (st.p.transfer_fee + st.p.transfer_kg * st.p.tax):,.0f} (stock left over is "
                    "valued at cost anyway).")
    elif next_truck < end <= next_truck + interval and next_truck + interval == end:
        end_note = (f"Last useful truck: day {next_truck}. Right after it, set the Pull targets to 0 so no truck runs on "
                    f"day {end}, when nothing it carries can sell.")
    cs = central_sales_advice(st)
    trucks_cost = {i: round(3 * (st.p.transfer_fee + st.p.transfer_kg * st.p.tax) / i) for i in (1, 2, 3, 4)}
    return _py({"planning_mode": "Pull", "interval_days": interval, "targets_cover_days": days_cover,
                "grid": grid, "total_regional_targets": total_targets, "storage_free": st.s.logistics.storage_free,
                "central_stock_now": round(main_total), "flags": flags, "short": short, "missing": missing,
                "empty_while_main_has_it": empty_main, "next_truck_units": trucks_next, "small_trucks": small,
                "end_game_note": end_note, "truck_days_seen": trucks[-6:],
                "changes_to_type": changes, "has_current": bool(current), "next_truck_day": next_truck,
                "central_sales": {**cs, "cost_per_central_order": round(eco.central_order_cost(st.p), 2),
                                  "typical_units_per_order": round(st.units_per_order(), 1),
                                  "note": "The main warehouse only fills what a region lacks, and only orders of at "
                                          "least Min Qty (guide p.27)."},
                "transfer_cost_per_day_by_interval": trucks_cost,
                "how": f"ZMB1B → Pull → Scheduling {interval} days → type each target (units to keep in the region). "
                       f"Target = that region's demand/day at the price customers will see × {days_cover:g} days (truck "
                       f"interval + 1 day in transit + {r.region_safety_days:g} safety: store orders are lumpy). Every "
                       "product in every region. Set them once; retype only the cells marked CHANGE."
                       + (" Interval +1 day because of Hub Gridlock / Carbon Decree." if hub else "")})


def po_schedule(st: GameState) -> dict:
    """When the next full PO is due: one cycle (st.po_cycle: ~2,000 units of demand, 3-8 days) after the LAST PO we placed (in the feed, or marked placed here
    while the feed catches up), moved one day earlier when needed so it is placed the day before a truck day: a PO
    that lands ON a truck day misses that truck (game 4: the day-31 delivery waited two days for the next one)."""
    r = st.r
    end = r.rounds * r.days_per_round
    cyc = max(1, int(st.po_cycle))
    interval = max(1, int(r.transfer_interval))
    lead = int(r.lead_days.get("V04", 2))
    last = st.last_po_day()
    trucks = st.truck_days()
    if last is None:
        nxt, aligned = max(1, st.day), False
    else:
        nxt, aligned = last + cyc, False
        if trucks and interval > 1 and (nxt + 1 - trucks[-1]) % interval != 0 and nxt - 1 >= last + 2:
            nxt, aligned = nxt - 1, True
    last_useful = end - lead - r.transit_days - 2          # later goods can't reach the shelves with days left to sell
    locked = last is not None and 0 <= st.day - last < r.po_lock_days
    if trucks:
        t_next = trucks[-1]
        while t_next <= max(st.day, 1) or (t_next == st.day and st.transferred_on(st.day) > 0):
            t_next += interval
    else:
        t_next = max(2, st.day + ((interval - (st.day - 2) % interval) % interval)) if st.day >= 2 else 2
    return {"last_po_day": last, "next_po_day": max(nxt, 1), "cycle": cyc, "locked": locked,
            "locked_until": (last + r.po_lock_days) if last is not None else None, "aligned_to_trucks": aligned,
            "last_useful_po_day": last_useful, "next_truck_day": t_next, "pending": st.pending_pos()}


def purchase_plan(st: GameState) -> dict:
    """One full PO for every product every `po_cycle_days`, sized to demand at the price customers will see.

    Rules learned in games 3 and 4:
    - no small or back-to-back POs: a PO day that would order less than `min_po_units` is skipped, and for
      `po_lock_days` after a PO nothing new is suggested (the feed lags SAP, so a fresh PO can look missing);
    - a product about to run out does NOT get its own small PO: the whole next PO is brought forward;
    - a PO that lands today counts as stock (it is no longer on order but not yet in an opening balance);
    - near the end, buy only what can still sell; after the last useful PO day, nothing.
    """
    r = st.r
    lg = st.s.logistics
    costs = product_costs(st)
    end_day = r.rounds * r.days_per_round
    days_left = max(0, end_day - st.day)
    sch = po_schedule(st)
    cyc = sch["cycle"]
    stuck = stuck_products(st) if st.day > 1 else {}
    rows = []
    for k in PRODUCT_KEYS:
        v = chosen_vendor(st, k)
        lead = r.lead_days.get(v, 2)
        dem = max(0.0, planned_demand(st, k))
        stock = st.stock_now(key=k)
        oo = st.on_order(k)
        horizon = cyc + lead + r.transit_days + r.main_safety_days
        if days_left <= cyc + lead + r.transit_days:     # end of game: only what can still sell (+1 day)
            horizon = max(0.0, days_left + 1.0)
        S = int(math.ceil(dem * horizon))
        qty = max(0, S - int(stock + oo))
        not_selling = k in stuck and stock > 0
        if not_selling:                                   # it isn't moving: don't add more until it does
            S, qty = int(stock + oo), 0
        rows.append({"product": k, "name": st.name(k), "code": st.code(k), "vendor": v, "lead_days": lead,
                     "not_selling": not_selling,
                     "demand_per_day": round(dem, 1), "stock_now": round(stock), "on_order": round(oo),
                     "cover_days": round((stock + oo) / dem, 1) if dem else None,
                     "md61_target": S, "order_qty": qty, "margin": round(plan_prices(st)[k] - costs[k]["true_cost"], 2),
                     "order_now": False, "plan_price": plan_prices(st)[k]})
    # storage: peak right after delivery ~ (stock + on order + order) - demand x lead. Trim ALL orders by the same share
    peak = sum(max(0.0, x["stock_now"] + x["on_order"] + x["order_qty"] - x["demand_per_day"] * x["lead_days"]) for x in rows)
    trimmed = []
    over = peak - lg.storage_free
    total_order = sum(x["order_qty"] for x in rows)
    if over > 0 and total_order > 0:
        keep = max(0.0, 1.0 - over / total_order)
        for x in rows:
            new_q = int(math.floor(x["order_qty"] * keep))
            cut = x["order_qty"] - new_q
            if cut > 0:
                x["order_qty"] = new_q
                x["md61_target"] -= cut
                trimmed.append(f"{x['name']} −{cut}")
        peak = sum(max(0.0, x["stock_now"] + x["on_order"] + x["order_qty"] - x["demand_per_day"] * x["lead_days"])
                   for x in rows)
    total = int(sum(x["order_qty"] for x in rows))
    # who runs out before the next scheduled PO could reach the regional shelves?
    lead4 = int(r.lead_days.get("V04", 2))
    days_to_next = max(0, sch["next_po_day"] - st.day)
    reach = days_to_next + lead4 + 1 + r.transit_days                # lands, waits for a truck, 1 day in transit
    short = []
    for x in rows:
        d_, c_ = x["demand_per_day"], x["cover_days"]
        if d_ >= 15 and c_ is not None and c_ < reach - 1.0 and d_ * (reach - c_) >= 100:
            x["order_now"] = True
            short.append(x)
    status, why = "wait", f"Not today. Next PO day: {sch['next_po_day']}."
    if st.day > sch["last_useful_po_day"]:
        status, why = "no_more", (f"No more POs: goods ordered after day {sch['last_useful_po_day']} can't reach the "
                                  "shelves in time to sell. Sell down what you have.")
    elif sch["locked"]:
        status, why = "locked", (f"PO placed on day {sch['last_po_day']}: no new PO until day {sch['locked_until']} "
                                 "(the feed can lag SAP; a second PO now would be a small duplicate).")
    elif st.day >= sch["next_po_day"]:
        if total >= r.min_po_units or (total > 0 and short):
            status, why = "order", ("PO day: one full order for ALL products (MD61 → MD01 → ME59N)."
                                    + (" LAST useful PO of the game: buy only what can still sell." if
                                       st.day + cyc > sch["last_useful_po_day"] else ""))
        elif total > 0:
            status, why = "skip_small", (f"PO day, but stock already covers it (only {total} units needed, under "
                                         f"{r.min_po_units}). Skip; check again tomorrow.")
        else:
            status, why = "skip_small", "PO day, but stock already covers the cycle. Skip; check again tomorrow."
    elif short and days_to_next >= 2 and total >= max(300, r.min_po_units // 2):
        status, why = "bring_forward", ("Bring the next PO forward to TODAY (one full order, all products): "
                                        + ", ".join(f"{x['name']} runs out in ~{x['cover_days']:.0f} days" for x in short[:3])
                                        + f", before the day-{sch['next_po_day']} PO could reach the shelves.")
    order_today = status in ("order", "bring_forward") and total > 0
    units = {x["product"]: x["order_qty"] for x in rows}
    plan = eco.supplier_plan(st.s, st.p, units)
    next_po_day = st.day + cyc if order_today else sch["next_po_day"]
    lands = (st.day + 1, st.day + lead4) if order_today else (next_po_day + 1, next_po_day + lead4)
    v = st.valuation_row()
    cash = float(v.get("cash") or 0) + float(v.get("loan") or 0)
    projected = cash + abs(float(v.get("receivable") or 0)) - abs(float(v.get("payable") or 0))
    po_value = sum(x["order_qty"] * st.s.product(x["product"])[x["vendor"]] for x in rows)
    vendors = sorted({x["vendor"] for x in rows if x["order_qty"] > 0}) or ["V04"]
    return _py({"day": st.day, "rows": rows, "order_today": order_today, "status": status, "why": why,
                "po_cycle_days": cyc, "next_po_day": next_po_day, "last_po_day": sch["last_po_day"],
                "last_useful_po_day": sch["last_useful_po_day"], "locked": sch["locked"],
                "next_truck_day": sch["next_truck_day"], "lands_days": list(lands),
                "pending_pos": sch["pending"], "short": [x["name"] for x in short],
                "po_days": [d for d in range(next_po_day, min(end_day, sch["last_useful_po_day"]) + 1, cyc)],
                "units_total": total, "projected_peak_stock": round(peak),
                "storage_free": lg.storage_free, "trimmed_to_fit_storage": trimmed,
                "vendor_plan": plan, "vendors": vendors, "po_value": round(po_value), "cash_now": round(cash),
                "cash_after_bills": round(projected),
                "cash_warning": bool(v) and projected - po_value < 0,
                "how": "MD61: type md61_target in the 2nd column for each product → MD01 (Enter, Enter, Enter, Continue) "
                       "→ ME59N Execute, and check every line shows vendor V04. MRP orders target − (stock + on order). "
                       f"Target = demand/day at the price customers will see × {cyc + 2 + r.transit_days + r.main_safety_days:g} "
                       "days (cycle + lead + transit + safety), trimmed to keep the peak under 4,000. Then press "
                       "'I placed this PO' so the co-pilot counts it before the feed shows it.",
                "end_game": days_left <= cyc + 2})


# ------------------------------------------------------------------ carbon
def carbon_report(st: GameState) -> dict:
    c = st.carbon
    p = st.p
    units5 = st.sold(days=5)
    if not c.empty:
        last = c[c["day"] == st.day].groupby("activity")["kg"].sum().sort_values(ascending=False)
        rnd = c[c["round"] == st.round].groupby("activity")["kg"].sum().sort_values(ascending=False) if "round" in c else last
        kg5 = float(c[c["day"] > st.day - 5]["kg"].sum())
        src = "Carbon table from the game"
        by_activity = [{"activity": a, "kg_today": round(float(last.get(a, 0))), "kg_this_round": round(float(v))}
                       for a, v in rnd.items()]
    else:   # estimate from what we did
        o = st.orders_per_day
        t = st.trucks_per_day
        po = st.t.get("Purchase_Orders")
        rows = {}
        for d in range(max(1, st.day - 4), st.day + 1):
            if po is not None and not po.empty:
                x = po[po["day"] == d]
                for _, rr in x.iterrows():
                    v = str(rr.get("vendor", "V04")).upper() if "vendor" in x else "V04"
                    if rr.get("product") in PRODUCT_KEYS:
                        kg_u = p.unit_kg.get(v, p.unit_kg["V04"])[rr["product"]]
                        rows["Products purchased"] = rows.get("Products purchased", 0) + float(rr["qty"]) * kg_u
                n_po = x["po"].nunique() if "po" in x else (1 if len(x) else 0)
                rows["PO deliveries"] = rows.get("PO deliveries", 0) + n_po * p.po_kg["V04"]
            if not o.empty:
                rows["Sales from regions"] = rows.get("Sales from regions", 0) + float(o[(o["day"] == d) & (~o["central"])]["orders"].sum()) * p.region_kg
                rows["Sales from main warehouse"] = rows.get("Sales from main warehouse", 0) + float(o[(o["day"] == d) & (o["central"])]["orders"].sum()) * p.central_kg
            if not t.empty:
                rows["Transfers"] = rows.get("Transfers", 0) + float(t[t["day"] == d]["trucks"].sum()) * p.transfer_kg
            rows["Overhead"] = rows.get("Overhead", 0) + p.energy_kg_day + p.other_kg_day
        kg5 = float(sum(rows.values()))
        rep = st.schema.get("Carbon_Emissions", {})
        src = ("Estimate from our POs, trucks and orders (the carbon table's kg column wasn't recognised: see "
               "Data check, then map it in config.yaml under columns:)" if rep.get("rows") else
               "Estimate from our POs, trucks and orders (no carbon table in the feed)")
        by_activity = [{"activity": a, "kg_last_5_days": round(v)} for a, v in sorted(rows.items(), key=lambda z: -z[1])]
    per_unit = kg5 / units5 if units5 else None
    # whole game so far: where did the carbon come from, and which part could we have avoided?
    game, main_lever = [], None
    if not c.empty and "ctype" in c and c["ctype"].astype(str).str.len().gt(0).any():
        g = c.assign(t=c["ctype"].astype(str) + " / " + c.get("subtype", "").astype(str)).groupby("t")["kg"].sum()
        tot = float(g.sum()) or 1.0
        control = {"Overstock": "yes: stay under 4,000 units", "Overhead": "no (fixed for every team)",
                   "Products Purchased": "partly: buy what sells; V08 is 0.8 kg vs V04 1.2 kg",
                   "Deliveries": "partly: main-warehouse orders are 300 kg vs 75 kg from a region",
                   "Goods Receipt": "partly: fewer, fuller POs", "Internal Transfers": "partly: fuller trucks"}
        for t_, kg in g.sort_values(ascending=False).items():
            hint = next((v for k_, v in control.items() if k_ in t_), "")
            game.append({"source": t_, "kg": round(float(kg)), "share_pct": round(float(kg) / tot * 100, 1), "controllable": hint})
        units_all = st.sold(days=st.day or 1)
        over = float(g[[i for i in g.index if "Overstock" in i]].sum()) if any("Overstock" in i for i in g.index) else 0.0
        main = float(c[(c.get("subtype", "") == "Deliveries") & (c.get("origin", "").astype(str) == CENTRAL)]["kg"].sum()) \
            if "origin" in c else 0.0
        if over > 0.08 * tot:
            main_lever = (f"Overstock is {over / tot:.0%} of our carbon ({over:,.0f} kg): that's stock above 4,000 units. "
                          "Order less per PO; it's also €300/day per 1,000 units.")
        elif main > 0.10 * tot:
            main_lever = f"Main-warehouse orders are {main / tot:.0%} of our carbon: raise Min Qty or turn direct sales off."
        else:
            main_lever = "No big avoidable source: trucks and POs are small shares; most carbon follows the units we sell."
        game_kg_unit = round(tot / units_all, 2) if units_all else None
    else:
        game_kg_unit = None
    levers = [
        f"Each PO trip: {p.po_kg['V04']:.0f} kg (V04) / {p.po_kg['V08']:.0f} kg (V08) = €{p.po_kg['V04'] * p.tax:.0f} / "
        f"€{p.po_kg['V08'] * p.tax:.0f} of tax on top of the fee.",
        f"Each truck to a region: {p.transfer_kg:.0f} kg = €{p.transfer_kg * p.tax:.2f} + €{p.transfer_fee:.0f} fee.",
        f"Each central-warehouse order: {p.central_kg:.0f} kg = €{p.central_kg * p.tax:.0f} + €{p.central_fee:.0f} fee "
        f"(a regional order: {p.region_kg:.0f} kg = €{p.region_kg * p.tax:.2f}).",
        f"Overstock: {p.overflow_kg:.0f} kg + €{p.overflow_fee:.0f} per started 1,000 units per day above 4,000.",
        "Nov 25 evening (Team C): trucks were only ~5% of carbon; overstock was ~20% (10,000 kg vs ~1,000 for A).",
    ]
    return _py({"source": src, "tax_per_kg": p.tax, "tax_detected_by_round": st.implied_tax(),
                "kg_last_5_days": round(kg5), "tax_last_5_days": round(kg5 * p.tax),
                "kg_per_unit_sold": _r(per_unit), "kg_per_unit_game": game_kg_unit, "by_activity": by_activity,
                "game_breakdown": game, "main_lever": main_lever, "levers": levers,
                "greener_pays": "Guide p.20: a lower footprint raises customer utility, which lets you charge more. "
                                "It does not add units by itself."})


# ------------------------------------------------------------------ disruptions
FIRST_MOVE = {   # one line to act on when the feed shows a new disruption (the cards have the rest)
    "hub_gridlock": "Main-warehouse direct sales: Min Qty ~250 or off (each order now 600 kg + €350). Keep 2-day trucks.",
    "cold_spell": "Prices of the 2 products go up by ~5 kg x the tax (the Prices tab does it). Keep them stocked.",
    "carbon_decree": "Every target rises ~€0.50. Keep trucks every 2 days: empty shelves cost more than the extra tax.",
    "supplier": "Buy from the other supplier. Stock that already arrived has paid its carbon: price it to sell, don't "
                "raise prices to win the carbon back.",
    "flash_flood": "Refill from 03 on the next truck (or place a PO if 03 flooded). Raise prices a little on products "
                   "that will run out first.",
    "data_breach": "Competitors tab: read the summary, not every row.",
    "system_glitch": "Read the numbers here (OData) before paying €5,000 for a report.",
}


def detect_events(st: GameState) -> list[dict]:
    """What the feed showed by itself (detect.py), newest first, plus the old stock-vanished flood check."""
    ev = []
    for e in sorted(st.detected.get("found", []), key=lambda x: -int(x.get("day") or 0)):
        ev.append({"type": e["type"], "day": e.get("day"), "round": e.get("round"), "sure": e.get("sure"),
                   "warehouse": e.get("warehouse"), "vendor": e.get("vendor"), "products": e.get("products"),
                   "name": describe({k: v for k, v in e.items() if k != "auto"}),
                   "text": f"{describe({k: v for k, v in e.items() if k not in ('auto', 'round')})}: {e['evidence']}",
                   "first_move": FIRST_MOVE.get(e["type"], ""), "new": e in detect.new_today([e], st.day)})
    if any(e["type"] == "flash_flood" for e in ev):
        return ev
    i = st.inventory
    if not i.empty and st.day >= 2:
        for loc in [CENTRAL] + [REGIONS[r]["loc"] for r in REGION_KEYS]:
            before = st.opening(loc, day=st.day - 1)
            now = st.opening(loc)
            sold = sum(st.sold_from(loc, k, st.day - 1) for k in PRODUCT_KEYS)
            moved = 0.0
            tr = st.t.get("Stock_Transfers")
            if loc == CENTRAL and tr is not None and not tr.empty:
                moved = float(tr.loc[tr["day"] == st.day - 1, "qty"].sum())
            if before > 200 and now == 0 and before - sold - moved > 100:
                ev.append({"type": "flash_flood", "warehouse": loc, "day": st.day, "sure": False, "new": True,
                           "name": f"Flash Flood at {warehouse_name(loc)}?", "first_move": FIRST_MOVE["flash_flood"],
                           "text": f"Stock at {warehouse_name(loc)} went from {before:.0f} to 0 without sales: Flash Flood?"})
    return ev


def disruption_impacts(st: GameState) -> dict:
    """If each disruption hit right now, what would it cost? (Live numbers for the cards.)"""
    p, s = st.p, st.s
    costs = product_costs(st)
    margins = {k: st.price_now(k)[0] - costs[k]["true_cost"] for k in PRODUCT_KEYS}
    out = {}
    extra = COLD_SPELL_KG_UNIT * p.tax
    out["cold_spell"] = {"extra_cost_per_unit": round(extra, 2),
                         "share_of_margin": {st.name(k): (round(extra / margins[k] * 100) if margins[k] > 0 else None)
                                             for k in ("T01", "T02", "T03", "T05")},
                         "raise_price_by": round(extra, 2)}
    c = st.carbon
    kg_day = float(c[c["day"] > st.day - 5]["kg"].sum()) / 5 if not c.empty else None
    out["carbon_decree"] = {"new_tax": round(p.tax + DECREE_TAX, 2),
                            "extra_tax_per_day": round(kg_day * DECREE_TAX) if kg_day else None}
    flips = {}
    for k in PRODUCT_KEYS:
        gap_price = s.product(k)["V08"] - s.product(k)["V04"]
        gap_kg = p.unit_kg["V04"][k] + supplier_size("V04")[0] - p.unit_kg["V08"][k]
        flips[st.name(k)] = round(gap_price / gap_kg, 2) if gap_kg > 0 else None
    out["supplier"] = {"if_V04_hit_switch_to_V08_above_tax": flips, "tax_now": p.tax}
    out["hub_gridlock"] = {"central_order_cost": round(p.central_fee + (p.central_kg + 300) * p.tax, 2),
                           "truck_cost": round(p.transfer_fee + (p.transfer_kg + 100) * p.tax, 2)}
    out["system_glitch"] = {"report_cost": 5000, "valuation_impact": round(eco.report_unlock_value())}
    exposure = {}
    for loc in [CENTRAL] + [REGIONS[r]["loc"] for r in REGION_KEYS]:
        exposure[warehouse_name(loc)] = round(sum(st.stock_now(loc, k) * s.product(k)[chosen_vendor(st, k)]
                                                  for k in PRODUCT_KEYS))
    out["flash_flood"] = {"stock_value_at_risk": exposure}
    return _py(out)


def disruption_status(st: GameState) -> dict:
    act = st.s.disruptions + st.extra + st.auto
    cards = []
    for d in act:
        info = CATALOG.get(d.get("type"), {})
        cards.append({"active": describe(d), "type": d.get("type"), "auto": bool(d.get("auto")), "sure": d.get("sure", True),
                      "evidence": d.get("evidence"), "day": d.get("day"), "changes": info.get("changes"),
                      "first_moves": info.get("first_moves"), "watch": info.get("watch")})
    m = st.detected.get("measured", {})
    return _py({"active": cards, "detected": detect_events(st), "impacts_if_hit_now": disruption_impacts(st),
                "timeline": st.detected.get("timeline", []), "clashes": st.clashes,
                "notes": st.detected.get("notes", []), "measured_used": st.measured_used,
                "measured": {"transfer_kg": m.get("transfer_kg"), "central_kg": m.get("central_kg"),
                             "energy_kg_day": m.get("energy_kg_day"), "po_kg": m.get("po_kg"), "unit_kg": m.get("unit_kg"),
                             "tax_by_round": m.get("tax_by_round")},
                "effective": {"tax": st.p.tax, "po_kg": st.p.po_kg, "transfer_kg": st.p.transfer_kg,
                              "central_kg": st.p.central_kg, "unit_kg": st.p.unit_kg, "locked_reports": st.p.locked_reports},
                "note": "Effects stack. The co-pilot reads them from the feed; pick one in the sidebar only for what the "
                        "feed can't show (AI Innovation) or to correct it."})


def disruption_banner(st: GameState) -> list[dict]:
    """Short chips for the top of the page: every disruption in force, newest first."""
    out = []
    for d in sorted(st.s.disruptions + st.extra + st.auto, key=lambda x: -int(x.get("day") or (x.get("round") or 0) * 10)):
        t = d.get("type")
        if t == "data_breach" and not st.breach:
            continue
        out.append({"type": t, "name": describe({k: v for k, v in d.items() if k not in ("auto", "round")}),
                    "since": (f"day {d['day']}" if d.get("day") else (f"round {d['round']}" if d.get("round") else "")),
                    "auto": bool(d.get("auto")), "sure": d.get("sure", True),
                    "new": bool(d.get("auto")) and d in detect.new_today([d], st.day),
                    "first_move": FIRST_MOVE.get(t, ""), "evidence": d.get("evidence") or ""})
    return _py(out)


# ------------------------------------------------------------------ today's to-do list
LEVELS = {"act": 0, "do": 1, "watch": 2}


def daily_alerts(st: GameState) -> list[dict]:
    if not st.day:
        return [{"key": "start", "level": "do", "text": "Day 1: open the Day 1 plan: vendor V04, VK32 target prices, the "
                 "first full PO shaped to demand (Milk and Yoghurt heavy, never a flat amount per product) and ZMB1B Pull "
                 "targets for every product in every region.", "short": "day-1 setup"}]
    out = []

    def add(key, level, text, short):
        out.append({"key": key, "level": level, "text": text, "short": short})

    r = st.r
    pa = price_advice(st)["products"]
    pp = purchase_plan(st)
    tp = transfer_plan(st)
    if st.day == 1:
        add("day1", "act", "Day 1 setup (Day 1 plan tab has the checklist and numbers to copy): (1) vendor V04 for every "
            "product, (2) VK32 → target prices: " + ", ".join(f"{x['name']} €{x['target_price']:.2f}" for x in pa)
            + ", (3) MD61 → MD01 → ME59N, shaped to demand (game 4's flat +300 of everything left Milk short and Cream "
            "overstocked), (4) ZMB1B Pull, every product in every region, (5) direct sales from 03 on, Min Qty "
            + str(central_sales_advice(st).get("min_qty") or "off") + ".", "day-1 setup")
    for e in detect_events(st):
        if e.get("new") and e["type"] != "data_breach":
            key = e.get("vendor") or e.get("warehouse") or ""
            add(f"new:{e['type']}:{key}", "act", f"NEW, found in the feed: {e['text']} First move: {e['first_move']} "
                "(Disruptions tab has the card.)", f"new: {e['name']}")
    for c_ in st.clashes:
        add("clash", "watch", c_, "disruption pick differs from the feed")
    for vc in vendor_check(st):
        add(f"vendor:{vc['day']}", "act", f"The day-{vc['day']} PO went to {vc['vendor']}: {vc['units']:,} units of "
            f"{', '.join(vc['products'])} cost ~€{vc['extra_eur']:,} more than at V04. Before the next ME59N, check every "
            "line says V04.", f"PO went to {vc['vendor']}")
    for x in pa:
        if x.get("not_selling"):
            z = stuck_products(st)[x["product"]]
            add(f"stuck:{x['product']}", "act", f"{x['name'].upper()} NOT SELLING: nothing sold for {z['days']} days with "
                f"stock on the shelf ({', '.join(z['regions'])}). VK32 €{x['price']:.2f} → €{x['new_price']:.2f}. Its "
                f"{z['stock']:,} units block space for Milk and Yoghurt; the next PO skips it until it moves.",
                f"{x['name']} not selling")
    for x in pa:
        if x["signal"] == "FLOOR":
            add(f"floor:{x['product']}", "act", f"SELLING {x['name'].upper()} BELOW COST: €{x['price']:.2f} vs cost "
                f"€{x['floor']:.2f}. VK32 → €{x['new_price']:.2f}.", f"{x['name']} BELOW COST")
        elif x["signal"] == "THIN":
            add(f"thin:{x['product']}", "act", f"{x['name']} earns only €{x['price'] - x['floor']:.2f} a unit: VK32 → "
                f"€{x['new_price']:.2f}. Never cut it.", f"{x['name']} thin margin")
    if pp["status"] == "order":
        add("po_cycle", "act", ("LAST PO: " if "LAST" in pp["why"] else "PO day: ") + "MD61 targets "
            + ", ".join(f"{x['name']} {x['md61_target']}" for x in pp["rows"])
            + f" ({pp['units_total']:,} units, vendor V04), then MD01 → ME59N → press 'I placed this PO'.", "PO day")
    elif pp["status"] == "bring_forward":
        add("po_forward", "act", pp["why"] + " MD61 targets: " + ", ".join(f"{x['name']} {x['md61_target']}"
            for x in pp["rows"]) + ".", "PO today (brought forward)")
    elif pp["status"] == "locked" and pp["pending_pos"]:
        add("po_pending", "watch", f"PO marked placed on day {pp['pending_pos'][-1]['day']}: counted as on order until the "
            "feed shows it. Don't place it again.", "PO waiting for the feed")
    elif pp["status"] == "no_more" and st.day == pp["last_useful_po_day"] + 1:
        add("po_end", "watch", pp["why"], "no more POs")
    round_end = st.round * r.days_per_round
    lands = pp.get("lands_days") or [0, 0]
    roll = pp["order_today"] and st.round < r.rounds and lands[1] > round_end
    before = pp["order_today"] and st.round < r.rounds and round_end - 1 <= lands[0] <= round_end
    if roll and before:
        add("po_break", "do", f"This PO lands around the round break (day {lands[0]}-{lands[1]}). Landing before it, the "
            "stock sits in the main warehouse when a Flash Flood can hit (Dec 2: 4,057 units, €176k, in 03 on day 11); "
            "landing after it, the delivery pays any new supplier/Cold Spell carbon (Dec 1: +€4,160). If stock lasts "
            f"to day {round_end + 3}, order on day {round_end + 1} once the new disruption is announced. If not, order "
            "today from V04 and truck it out the day it lands.", "PO lands around the break")
    elif roll:
        add("po_roll", "do", f"This PO can land after the round break (day {lands[1]}): if the next roll "
            "hits its supplier, or brings a Cold Spell on its products, the delivery pays the NEW carbon. Dec 1 evening: "
            "Team A's day-30 V08 PO landed day 31, just after V08 was hit: +€4,160 of tax. Buy it from V04 (1-2 days) "
            f"and, when stock allows, order by day {round_end - 3}.", "PO lands after the roll")
    elif before:
        add("po_break", "do", f"This PO lands on day {lands[0]}" + (f"-{min(lands[1], round_end)}" if lands[1] > lands[0] else "")
            + ", right before the round break: it would sit in the main warehouse when a Flash Flood can hit. Dec 2: "
            "our day-8 PO landed day 10, so 4,057 units (€176k) were in 03 on day 11. Order a day earlier, or truck it "
            "out the day it lands.", "PO lands just before the break")
    if st.round < r.rounds and st.day_in_round >= r.days_per_round - 2:
        main_u = st.stock_now(CENTRAL)
        main_v = sum(st.stock_now(CENTRAL, k) * st.s.product(k)[chosen_vendor(st, k)] for k in PRODUCT_KEYS)
        if main_v >= 30000:
            when = ("on the last day before the break" if round_end == st.day else
                    f"{round_end - st.day} day{'' if round_end - st.day == 1 else 's'} before the break")
            add("break_main", "do", f"€{main_v:,.0f} ({main_u:,.0f} units) is in the main warehouse {when}. A Flash Flood "
                "empties one whole warehouse (Dec 1 North, Dec 2 West, both on day 21). Truck out what the regions "
                "can sell in ~6 days (ZMB1B Pull) so 03 is nearly empty at the break.", "stock parked in 03 at the break")
    if tp["missing"]:
        add("missing", "act", "Not stocked at all: " + "; ".join(tp["missing"][:6]) + ". Add ZMB1B Pull targets (Transfers). "
            "Customers there can't buy it, and it is NOT a reason to change the price.", "products missing in regions")
    if tp["empty_while_main_has_it"]:
        em = tp["empty_while_main_has_it"]
        add("empty_main", "act", "EMPTY although the main warehouse has it: " + "; ".join(
            f"{e['region']} {e['product']} (03 has {e['main_stock']}; target → {e['target_new']})" for e in em[:5])
            + (f" (+{len(em) - 5} more)" if len(em) > 5 else "") + f". Retype those ZMB1B targets; next truck day "
            f"{tp['next_truck_day']}. Game 4: 77% of our empty shelves were this.", "regions empty, 03 has stock")
    if tp["short"]:
        add("regions", "do", "Nearly out in a region (main warehouse has stock): " + "; ".join(tp["short"][:5])
            + (f" (+{len(tp['short']) - 5} more)" if len(tp["short"]) > 5 else "")
            + f". Next truck leaves day {tp['next_truck_day']}. If this repeats, the Pull target is too low.",
            "regions nearly out")
    if tp["has_current"] and tp["changes_to_type"]:
        add("zmb1b", "do", f"ZMB1B: {tp['changes_to_type']} Pull target(s) moved by more than 20%: retype only the cells "
            "marked CHANGE (Transfers), then press 'I typed these targets'.", "ZMB1B changes")
    if tp["small_trucks"] and st.day >= 3:
        add("small_truck", "watch", "Small truck coming: " + ", ".join(tp["small_trucks"]) + f" on day "
            f"{tp['next_truck_day']} (each truck €{st.p.transfer_fee:.0f} + {st.p.transfer_kg:.0f} kg). Fine if the region "
            "is well stocked; if it keeps happening, its targets are too low.", "small truck")
    if tp["end_game_note"]:
        add("truck_end", "do" if tp["next_truck_day"] == r.rounds * r.days_per_round else "watch", tp["end_game_note"],
            "end-of-game trucks")
    snap = snapshot(st)
    if snap["total_stock"] > st.s.logistics.storage_free:
        add("overflow", "act", f"Stock {snap['total_stock']:,} units is over the free 4,000: €{snap['overflow_cost_per_day']:.0f}/day "
            f"+ {snap['overflow_kg_per_day']:.0f} kg/day. Order less next PO; don't cut prices below target just to clear it.",
            "over storage")
    if pp.get("cash_warning"):
        add("cash", "act", f"Cash after bills (€{pp['cash_after_bills']:,}) may not cover the next PO (€{pp['po_value']:,}). "
            "Negative cash lowers the credit rating for the rest of the game: order less or wait for receivables.", "cash risk")
    moves = [x for x in pa if x["signal"] in ("RAISE", "LOWER", "STRETCH")]
    if moves and st.day > 1:
        add("prices", "do", "VK32: " + "; ".join(f"{x['name']} €{x['price']:.2f} → €{x['new_price']:.2f} ({x['signal'].lower()})"
                                                 for x in moves) + ". Then press 'I typed these prices'.",
            "VK32: " + ", ".join(f"{x['name']} €{x['new_price']:.2f}" for x in moves[:3]))
    bc = break_check(st)
    end_game = r.rounds * r.days_per_round
    if st.day >= 3 and bc["days_to_break"] in (1, 2) and bc["round_ends_day"] < end_game:
        lvl = "act" if (bc["days_of_stock"] or 0) > 7 or bc["parked"] else "watch"
        add("break", lvl, "Round-break check: " + bc["text"] + " Dec 1: the North flood took €39,820, two-thirds of it "
            "stock North wasn't selling.", "round-break stock check")
    elif st.day >= 12 and bc["parked"]:
        def _pk(p):
            why = "no sales in 10 days" if p["sold_10d"] <= 0 else f"~{p['days']} days of its sales"
            return (f"{p['region']} {p['name']} {p['stock']} units ({why})"
                    + (f", {', '.join(p['short_in'])} nearly out" if p["short_in"] else ""))
        p0 = bc["parked"][0]
        add("parked", "do", "Parked stock: " + "; ".join(_pk(p) for p in bc["parked"][:3])
            + ". Lower those Pull targets (Transfers) so trucks send it where it sells.", f"{p0['region']} {p0['name']} parked")
    ve = valuation_explain(st)
    if st.day >= 5 and (ve["billed_today"] or st.day % BILL_EVERY == BILL_EVERY - 1) and ve["bill_eur"] >= 300:
        add("bill", "watch", "Valuation: " + ve["text"], "valuation dip = 5-day bill")
    tg_ = [g for g in truck_gaps(st) if g["open"]]
    if tg_ and st.day < r.rounds * r.days_per_round - 1:
        add("truck_gap", "act", f"No truck to the regions for {tg_[0]['days']} days (since day {tg_[0]['from']}). ZMB1B: "
            f"scheduling every {r.transfer_interval} days and every Pull target set? Game 5's winner had two 8-day gaps: "
            "most of its empty shelves.", "no truck for days")
    mc = market_check(st)
    if mc.get("available") and st.day % 5 in (0, 1):          # once per Market update
        for n in [n for n in mc["notes"] if n["level"] == "do"][:3]:
            add(f"market:{n['product']}", "watch", "Market table: " + n["text"], f"{st.name(n['product'])}: market differs")
    pw = price_war(st)
    if pw:
        add("price_war", "watch", "Rivals are selling " + ", ".join(f"{w['name']} at ~€{w['rivals_avg_price']:.2f}"
            for w in pw[:4]) + " (below our full cost). Don't follow: over four games a rival's price barely moved our "
            "sales (about 1-1.5% per €1 they undercut). Hold the targets.", "rivals below cost")
    sp = recommended_vendors(st)
    set_ = {k: v for k, v in st.s.vendor_choice.items() if v}
    if set_ and any(set_.get(k) != sp["choice"].get(k) for k in set_) and sp["saving_vs_all_V04"] > 200:
        add("vendor", "do", f"Supplier plan: {sp['best']} saves about €{sp['saving_vs_all_V04']:,.0f} per PO cycle (ZME12).",
            "check ZME12")
    if st.breach:
        add("breach", "watch", f"The feed shows {len(st.teams)} teams (a Data Breach, or a saved all-teams export): "
            "the Competitors tab compares them.", "all teams visible")
    tg = target_prices(st)
    if tg["capacity_raise_eur"] >= 0.25:
        add("capacity", "watch", f"Demand at target prices (~{tg['units_per_day_at_target'] + 0:,}/day) is more than 4,000 units of "
            f"space can keep stocked (~{tg['sustainable_units_per_day']:,}/day): every target is €{tg['capacity_raise_eur']:.2f} "
            "higher (the same euros on all products).", "targets raised for storage")
    out.sort(key=lambda a: LEVELS[a["level"]])
    return out


def brief_line(alerts: list[dict], day: int, most: int = 3) -> str:
    items = [a["short"] for a in alerts if a["level"] != "watch"][:most] or [a["short"] for a in alerts][:1]
    return f"Day {day}: " + ("; ".join(items) if items else "nothing urgent, hold steady") + "."


def brief_facts(st: GameState, snap: dict, alerts: list[dict]) -> dict:
    return _py({"day": st.day, "round": st.round, "day_in_round": st.day_in_round, "valuation_eur": snap["valuation"],
                "profit_eur": snap["profit"], "total_stock": snap["total_stock"], "tax_per_kg": snap["carbon_tax_per_kg"],
                "active_disruptions": snap["active_disruptions"], "to_do": [f"[{a['level']}] {a['text']}" for a in alerts]})


def today(st: GameState) -> dict:
    alerts = daily_alerts(st)
    return _py({"day": st.day, "brief": brief_line(alerts, st.day), "alerts": alerts})


def explain_valuation(st: GameState) -> dict:
    v = st.valuation_row()
    risk = float(v.get("risk") or 3.0)
    mult = eco.valuation_multiplier(st.s, risk)
    return _py({"formula": "Valuation = (profit ÷ rounds played × 8) ÷ (market risk 7% + company risk)",
                "company_risk_pct": risk, "valuation_per_euro_profit_at_end": round(mult, 1),
                "report_purchase_cost_in_valuation": round(eco.report_unlock_value(risk)),
                "keep_rating": "Negative cash lowers the credit rating (higher company risk) for the rest of the game.",
                "source": "Preset 3 guide slide 20; HEC Leap Year Challenge 2024 FAQ (report costs counted once)."})


def competitor_report(st: GameState) -> dict:
    from .competitors import analyse
    return analyse(st)


def action_plan(st: GameState) -> dict:
    """Exactly what to type in SAP right now (only what changes), most urgent first."""
    pa = price_advice(st)["products"]
    pp = purchase_plan(st)
    tp = transfer_plan(st)
    vk32 = [{"product": x["name"], "from": x["price"], "to": x["new_price"], "why": x["why"]}
            for x in pa if x["signal"] in ("SET", "FLOOR", "THIN", "RAISE", "LOWER", "STRETCH")]
    md61 = ([{"product": x["name"], "MD61_target": x["md61_target"], "MRP_will_order": x["order_qty"], "vendor": x["vendor"]}
             for x in pp["rows"]] if pp["order_today"] else [])
    if tp["has_current"]:
        zmb = [{"product": g["name"], "region": REGIONS[r]["name"], "from": g[f"{r}_current"], "to": g[r]}
               for g in tp["grid"] for r in REGION_KEYS if g[f"{r}_change"]]
    else:
        zmb = [{"product": g["name"], "North": g["N"], "South": g["S"], "West": g["W"]} for g in tp["grid"]]
    return _py({"day": st.day,
                "VK32_prices": vk32 or "no change",
                "MD61_then_MD01_then_ME59N": md61 or pp["why"],
                "ZMB1B_pull": {"mode": "Pull", "scheduling_days": tp["interval_days"], "targets": zmb or "no change",
                               "direct_sales_from_03": tp["central_sales"]["advice"]},
                "empty_regions_with_main_stock": tp["empty_while_main_has_it"],
                "mistakes_so_far": [{k: m[k] for k in ("severity", "eur", "title", "fix")} for m in mistakes(st)["items"][:5]],
                "urgent": [a["text"] for a in daily_alerts(st) if a["level"] == "act"]})


SEVERITY_ORDER = {"critical": 0, "high": 1, "medium": 2, "low": 3, "ok": 4}


def severity_of(eur: float) -> str:
    return "critical" if eur >= 3000 else "high" if eur >= 1000 else "medium" if eur >= 300 else "low" if eur > 0 else "ok"


def truck_gaps(st: GameState) -> list[dict]:
    """Stretches with no truck to the regions for interval + 2 days or more (game 5's winner: days 2→10 and 25→33,
    when most of its 133 empty region-days happened although 03 had stock)."""
    days = st.truck_days()
    lim = st.r.transfer_interval + 2
    out = []
    pts = days + ([st.day] if days and st.day > days[-1] else [])
    for a_, b_ in zip(pts, pts[1:]):
        if b_ - a_ >= lim:
            out.append({"from": int(a_), "to": int(b_), "days": int(b_ - a_), "open": b_ == st.day and b_ not in days})
    return out


def parked_stock(st: GameState, min_units: int = 100, min_days: float = 12.0) -> list[dict]:
    """Regional stock that isn't selling there: at least `min_units` units and `min_days` days of that region's demand,
    or nothing sold there in the last 10 days. Dec 1 (Team E): North held 350 Yoghurt and 100 Cheese it hadn't sold in
    10 days when the flood took the warehouse (€24.8k of the €39.8k loss), while South, Yoghurt's main region, was empty."""
    tp = transfer_plan(st)
    s = st.sales
    out = []
    for g in tp["grid"]:
        k = g["product"]
        for rg in REGION_KEYS:
            stock, dem = float(g[f"{rg}_stock"] or 0), float(g[f"{rg}_demand"] or 0)
            if stock < min_units:
                continue
            loc = REGIONS[rg]["loc"]
            sold10 = float(s[(s["product"] == k) & (s["loc"].astype(str) == loc) & (s["day"] > st.day - 10)]["qty"].sum()) \
                if not s.empty and "loc" in s else 0.0
            days = stock / dem if dem > 0 else None
            if (days is not None and days >= min_days) or (st.day >= 12 and sold10 <= 0):
                short = [REGIONS[r2]["name"] for r2 in REGION_KEYS if r2 != rg and (g[f"{r2}_cover"] is not None and g[f"{r2}_cover"] < 2)]
                out.append({"product": k, "name": st.name(k), "region": REGIONS[rg]["name"], "stock": round(stock),
                            "days": round(days) if days is not None else None, "sold_10d": round(sold10),
                            "short_in": short, "value": round(stock * st.s.product(k)[chosen_vendor(st, k)])})
    out.sort(key=lambda x: -x["value"])
    return out


def break_check(st: GameState) -> dict:
    """What a Flash Flood at the next round break would take. A disruption is drawn at each break; the flood empties
    one warehouse (03, 03N, 03S or 03W) at once. Dec 1: €39,820 of North stock on day 21. Simulation on that game's
    demand: running lean before every break saves ~€2.8k of flood losses on average but loses ~€6k of sales, so the aim
    is no excess, not empty shelves: total stock ≤ ~7 days of sales and nothing parked where it doesn't sell."""
    r = st.r
    d = st.day
    end_of_round = ((d - 1) // r.days_per_round + 1) * r.days_per_round if d else r.days_per_round
    days_to_break = end_of_round - d
    vals = {}
    for loc, nm in [(CENTRAL, "03 main")] + [(REGIONS[rg]["loc"], REGIONS[rg]["name"]) for rg in REGION_KEYS]:
        vals[nm] = round(sum(st.stock_now(loc, k) * st.s.product(k)[chosen_vendor(st, k)] for k in PRODUCT_KEYS))
    s = st.sales
    per_day = float(s[s["day"] > d - 5]["qty"].sum()) / 5 if not s.empty and d >= 5 else \
        sum(st.demand(k)["units_per_day"] for k in PRODUCT_KEYS)
    total = st.total_stock()
    cover = total / per_day if per_day > 0 else None
    worst = max(vals, key=vals.get) if vals else None
    pk = parked_stock(st)
    return _py({"round_ends_day": end_of_round, "days_to_break": days_to_break, "stock": round(total),
                "sales_per_day": round(per_day), "days_of_stock": round(cover, 1) if cover else None,
                "value_by_warehouse": vals, "worst_warehouse": worst, "parked": pk,
                "text": (f"Round ends after day {end_of_round}: {total:,.0f} units on hand"
                         + (f" ≈ {cover:.0f} days of sales (aim ≤ 7)" if cover else "") + ". A Flash Flood takes ONE "
                         "warehouse: " + " · ".join(f"{k} €{v:,.0f}" for k, v in vals.items()) + "."
                         + (" Parked (not selling there): " + "; ".join(f"{p['region']} {p['name']} {p['stock']}"
                            for p in pk[:3]) + "." if pk else ""))})


BILL_EVERY = 5   # the game books carbon tax, main-warehouse order fees (€350 each) and overhead every 5 days


def valuation_explain(st: GameState) -> dict:
    """Why valuation jumps. Game 5 (Nov 30), Team A, from Company_Valuation: valuation = cumulative profit ÷ days played
    × 10 × 8 ÷ (7% market + company risk %) = average profit per day × 800 at AAA+. Every 5th day the game books 5
    days of carbon tax, the main-warehouse order fees and overhead at once (Financial_Postings), so profit dips and
    valuation drops (day 15: −€188k), then climbs back. Early in the game a few hundred euros swing it a lot because
    it is divided by so few days."""
    v = st.valuation_row()
    risk = float(v.get("risk") or 3.0)
    d = max(1, st.day)
    per_day = 10 * 8 / ((7.0 + risk) / 100.0)                  # € of valuation per € of average daily profit
    last_bill = (d // BILL_EVERY) * BILL_EVERY
    if last_bill == d:
        since, bill_day = d - BILL_EVERY, d
    else:
        since, bill_day = last_bill, last_bill + BILL_EVERY
    c = st.carbon
    kg = float(c[(c["day"] > since) & (c["day"] <= d)]["kg"].sum()) if not c.empty and "day" in c else 0.0
    sa = st.sales
    n_cen = 0
    if not sa.empty and "central" in sa:
        x = sa[sa["central"] & (sa["day"] > since) & (sa["day"] <= d)]
        n_cen = int(x["order"].nunique()) if "order" in x and not x.empty else int(len(x))
    bill = kg * st.p.tax + n_cen * st.p.central_fee
    dip = bill * per_day / max(1, bill_day)
    end = st.r.rounds * st.r.days_per_round
    # the biggest single piece of this bill (Dec 1 evening, day 35: one V08 delivery = €8,125 of €8,879)
    big = None
    if not c.empty and "day" in c and kg > 0:
        w = c[(c["day"] > since) & (c["day"] <= d)]
        g = w.groupby(["day", "activity"])["kg"].sum().sort_values(ascending=False)
        if not g.empty:
            (bd, ba), bkg = g.index[0], float(g.iloc[0])
            if bkg >= 0.4 * kg and bkg * st.p.tax >= 500:
                big = {"day": int(bd), "activity": str(ba), "kg": round(bkg), "eur": round(bkg * st.p.tax)}
    # earlier bills, to tell a normal bill (refills within the 5 days) from an unusual one (a real loss that stays)
    fp = st.df("Financial_Postings")
    usual = None
    if fp is not None and not fp.empty and {"account", "amount", "day"} <= set(fp.columns):
        car = fp[fp["account"].astype(str).str.contains("Carbon", case=False, na=False) & (fp["day"] <= since)]
        if not car.empty:
            per_bill = car.groupby("day")["amount"].sum().abs()
            usual = float(per_bill.tail(4).median()) if len(per_bill) else None
    unusual = usual is not None and usual > 0 and kg * st.p.tax > 2.5 * usual and kg * st.p.tax - usual >= 1000
    when = "Today" if bill_day == d else f"Day {bill_day}"
    text = (f"{when} the game books {'these' if bill_day == d else 'the'} 5 days of carbon tax (~{kg:,.0f} kg ≈ "
            f"€{kg * st.p.tax:,.0f}) and {n_cen} main-warehouse order{'' if n_cen == 1 else 's'} "
            f"(€{n_cen * st.p.central_fee:,.0f}) at once: valuation {'drops' if bill_day == d else 'will drop'} by "
            f"about €{dip:,.0f}.")
    if big:
        text += f" Biggest piece: {big['activity']} on day {big['day']}, {big['kg']:,} kg ≈ €{big['eur']:,}."
    if unusual:
        extra = kg * st.p.tax - usual
        text += (f" That's {kg * st.p.tax / usual:.0f}× a usual bill (~€{usual:,.0f}). The extra ~€{extra:,.0f} is a real "
                 f"loss: it stays in the average for the rest of the game (≈ €{extra * per_day / end:,.0f} of final "
                 "valuation), it doesn't bounce back.")
    else:
        text += (" A normal bill: the profit of the next 4 days (no tax booked on them) fills it back in. Only a bill "
                 "much bigger than usual is a lasting loss.")
    return _py({"formula": f"Valuation = profit so far ÷ days played × 10 × 8 ÷ (7% + {risk:.2f}% risk) = average "
                           f"profit per day × {per_day:,.0f}",
                "per_day_factor": round(per_day), "euro_now": round(per_day / d, 1),
                "euro_at_end": round(per_day / end, 1), "bill_day": bill_day, "billed_today": bill_day == d,
                "bill_eur": round(bill), "carbon_kg": round(kg), "central_orders": n_cen,
                "expected_dip": round(dip), "biggest": big, "usual_bill_eur": round(usual) if usual else None,
                "unusual": bool(unusual), "text": text})


def mistakes(st: GameState) -> dict:
    """What has cost us money so far, worst first, each with a € estimate and a severity (critical ≥ €3,000, high
    ≥ €1,000, medium ≥ €300, low below). Built from the feed only, so it works live and on any saved game.

    The list comes from games 3 and 4 (Nov 27): V08 purchases, prices left far from target, regions empty while the
    main warehouse had the product, small trucks, days over 4,000, back-to-back POs, trucks that ran too late."""
    cache = st.__dict__.get("_mistakes")
    if cache is not None:
        return cache
    r, lg = st.r, st.s.logistics
    tax = st.p.tax
    costs = product_costs(st)
    dm = st.demand_model
    items = []

    def add(key, eur, title, detail, fix, count=None):
        eur = max(0.0, float(eur))
        if eur <= 0 and not count:
            return
        items.append({"key": key, "severity": severity_of(eur), "eur": round(eur), "title": title, "detail": detail,
                      "fix": fix, "count": count})

    po = st.pos_all
    # 1. buying from the dearer vendor
    if not po.empty and "vendor" in po:
        v8 = po[po["vendor"].astype(str).str.upper() == "V08"]
        if not v8.empty:
            extra = sum(float(q) * (st.s.product(k)["V08"] - st.s.product(k)["V04"]) for k, q in zip(v8["product"], v8["qty"]))
            n_po = int(v8["po"].nunique()) if "po" in v8 else int(v8["day"].nunique())
            fee = n_po * (st.s.vendors["V04"]["po_fee"] - st.s.vendors["V08"]["po_fee"])
            kg = n_po * (st.s.vendors["V08"]["po_kg"] - st.s.vendors["V04"]["po_kg"]) - 0.4 * float(v8["qty"].sum())
            net = extra - fee + kg * tax
            add("v08", net, f"Bought {int(v8['qty'].sum()):,} units from V08",
                f"V08 charges ~5% more per unit (+€{extra:,.0f}); its lower PO fee saved €{fee:,.0f}. Days: "
                + ", ".join(str(int(d)) for d in sorted(v8["day"].unique())) + ".",
                "Before ME59N, check every line says V04 (the co-pilot never recommends V08 at these taxes).", n_po)
    # 2. selling below the game's own cost
    sa = st.sales
    if not sa.empty and "cost" in sa:
        b = sa[(sa["qty"] > 0) & (sa["value"] < sa["cost"] - 0.01)]
        if not b.empty:
            add("below_cost", float((b["cost"] - b["value"]).sum()), f"Sold {int(b['qty'].sum()):,} units below cost",
                "Products: " + ", ".join(sorted({st.name(k) for k in b["product"]})) + ".",
                "Never price under full cost: leftover stock is valued at cost, so a fire sale only loses money.",
                int(b["qty"].sum()))
    # 3. prices left more than €2 from target
    lost_by = {}
    for k in PRODUCT_KEYS:
        c = costs[k]["true_cost"]
        t = c + r.target_margin_eur                       # the plain target (no storage raise: that depends on today)
        prof = lambda x: dm.rate(k, price=x) * (x - c)
        for d in range(3, st.day + 1):
            pr = dm._prices.get((k, d))
            if pr is None or abs(pr - t) <= 2.0 or st.opening(None, k, d) <= 0:
                continue
            lost_by[k] = lost_by.get(k, 0.0) + max(0.0, prof(t) - prof(pr))
    if lost_by:
        tot = sum(lost_by.values())
        add("price_off", tot, "Prices more than €2 from target",
            "Estimated profit lost: " + ", ".join(f"{st.name(k)} €{v:,.0f}" for k, v in
                                                   sorted(lost_by.items(), key=lambda z: -z[1]) if v >= 50) + ".",
            "Follow the LOWER / RAISE signals within 2 days; a Cheese or Cream premium costs more units than it earns.")
    # 4-5. empty regional shelves
    op, cen = st._opening, st._central_by_region
    dist = sup = 0.0
    n_dist = n_sup = 0
    for d in range(3, st.day + 1):
        for k in PRODUCT_KEYS:
            main = float(op.get((d, CENTRAL, k), 0.0))
            pr = dm._prices.get((k, d), st.s.product(k)["initial_price"])
            m_ = max(0.0, pr - costs[k]["true_cost"])
            for rg in REGION_KEYS:
                if float(op.get((d, REGIONS[rg]["loc"], k), 0.0)) > 0:
                    continue
                lost = max(0.0, dm.rate(k, rg, pr) - float(cen.get((d, k, rg), 0.0))) * m_
                if main > 0:
                    dist += lost
                    n_dist += 1
                else:
                    sup += lost
                    n_sup += 1
    gaps = truck_gaps(st)
    gap_days = {d for g in gaps for d in range(g["from"] + 1, g["to"] + 1)}
    in_gap = sum(1 for d in range(3, st.day + 1) for k in PRODUCT_KEYS for rg in REGION_KEYS
                 if d in gap_days and float(op.get((d, REGIONS[rg]["loc"], k), 0.0)) <= 0
                 and float(op.get((d, CENTRAL, k), 0.0)) > 0)
    if n_dist:
        gap_txt = (f" {in_gap} of them during {len(gaps)} stretch{'es' if len(gaps) > 1 else ''} with no truck for "
                   f"{r.transfer_interval + 2}+ days (" + ", ".join(f"days {g['from']}→{g['to']}" for g in gaps[:4]) + ")."
                   if gaps and in_gap else "")
        add("empty_dist", dist, f"{n_dist} region-days empty while the main warehouse had the product",
            "The stock was in 03 but the Pull target was too low (or not retyped), so the truck didn't bring enough."
            + gap_txt,
            "Retype the cells marked CHANGE; never type a flat target for every product (demand differs 30x by region).",
            n_dist)
    if n_sup:
        add("empty_supply", sup, f"{n_sup} region-days with the product sold out everywhere",
            "Neither the region nor the main warehouse had it: the PO came too late or was too small.",
            "Order every 4 days, full size; when a product will run out first, bring the whole PO forward.", n_sup)
    # 6. small trucks
    tr = st._transfers
    per = {}
    for (d, l, k), q in tr.items():
        per[(d, l)] = per.get((d, l), 0.0) + q
    small = [v for v in per.values() if 0 < v < r.small_truck_units]
    if small:
        add("small_trucks", len(small) * (st.p.transfer_fee + st.p.transfer_kg * tax),
            f"{len(small)} truck{'' if len(small) == 1 else 's'} carried under {r.small_truck_units} units",
            f"Each costs €{st.p.transfer_fee:.0f} + {st.p.transfer_kg:.0f} kg however full it is. They happen when a "
            "region sits near a low target.",
            "Size targets to demand (Transfers tab); a region that needs <100 units on most trucks has too low a target.",
            len(small))
    # 7. days over 4,000
    over = []
    for d in range(1, st.day + 1):
        tot = st.opening(None, None, d)
        if tot > lg.storage_free:
            over.append(math.ceil((tot - lg.storage_free) / 1000))
    if over:
        add("over_4000", sum(over) * (st.p.overflow_fee + st.p.overflow_kg * tax), f"{len(over)} day{'' if len(over) == 1 else 's'} over 4,000 units",
            f"€{st.p.overflow_fee:.0f} + {st.p.overflow_kg:.0f} kg per started 1,000 extra units per day.",
            "Buy at the price customers actually see; the PO plan trims to 4,000.", len(over))
    # 8. back-to-back POs
    days = st.po_days()
    close = [b_ for a_, b_ in zip(days, days[1:]) if b_ - a_ < r.po_lock_days + 1]
    if close:
        add("extra_pos", len(close) * (st.s.vendors["V04"]["po_fee"] + st.s.vendors["V04"]["po_kg"] * tax),
            f"{len(close)} PO{'' if len(close) == 1 else 's'} placed within {r.po_lock_days} days of the previous one",
            "Days: " + ", ".join(str(d) for d in close) + ". Each PO costs €1,000 + 100 kg; small top-ups add up.",
            "One full PO per cycle. Press 'I placed this PO' so the co-pilot counts it before the feed shows it.",
            len(close))
    # 9. trucks too late to sell
    end = r.rounds * r.days_per_round
    late = [v for (d, l), v in per.items() if d >= end]
    if late:
        add("late_trucks", len(late) * (st.p.transfer_fee + st.p.transfer_kg * tax),
            f"{len(late)} truck{'' if len(late) == 1 else 's'} on the last day",
            f"They moved {sum(late):,.0f} units that could no longer sell.",
            "Set the Pull targets to 0 after the last useful truck.", len(late))
    items.sort(key=lambda x: (SEVERITY_ORDER[x["severity"]], -x["eur"]))
    total = sum(x["eur"] for x in items)
    cache = _py({"day": st.day, "items": items, "total_eur": round(total),
                 "valuation_eur": round(total * eco.valuation_multiplier(st.s, float(st.valuation_row().get("risk") or 3.0))),
                 "note": "Estimates from the feed. Lost sales use the demand model at the price you had that day; "
                         "severity: critical ≥ €3,000 · high ≥ €1,000 · medium ≥ €300 · low below."})
    st.__dict__["_mistakes"] = cache
    return cache


def demand_plan_tool(st: GameState) -> dict:
    from .planner import demand_plan
    dp = demand_plan(st, simulate_policies=True)
    pol = dp.get("policies", {})
    return _py({"products": [{k: v for k, v in r_.items() if k not in ("ladder",) and not k.endswith("_source")}
                             for r_ in dp["products"]],
                "capacity": dp["capacity"], "targets": dp["targets"], "market_level_vs_rehearsals": dp["market_level_vs_rehearsals"],
                "rhythm_advice": pol.get("note"), "best_rhythm": pol.get("best"), "current_rhythm": pol.get("current"),
                "margin_options": dp.get("margins")})


TOOLS = {
    "action_plan": (action_plan, "EXACTLY what to type in SAP now: VK32 price changes, MD61 targets if it's a PO day, "
                                 "ZMB1B Pull changes, direct-sales setting, urgent items. Use this first for 'what now?'."),
    "demand_plan": (demand_plan_tool, "Demand per product x region at planned prices, capacity vs 4,000, best PO/truck "
                                      "rhythm and margin to the end of the game (simulated)."),
    "todays_alerts": (today, "Today's to-do list, most urgent first (POs, stock-outs, floors, storage, cash, prices)."),
    "mistakes": (mistakes, "What has cost us money so far (V08 buys, prices off target, empty shelves, small trucks, "
                           "over-4,000 days, back-to-back POs), each with a € estimate and a severity."),
    "get_snapshot": (snapshot, "Headline numbers: day, valuation, profit, cash, rating, stock vs 4,000, carbon tax."),
    "product_table": (product_table, "Per product: price, true cost/floor, margin, demand/day (in-stock), stock by region, cover."),
    "price_advice": (price_advice, "Per product: target price (full cost + same euro margin), signal, new price, why, price ladder."),
    "price_tests": (price_test_table, "Each price change we made and what it did to units/day and profit/day (with control)."),
    "transfer_plan": (transfer_plan, "ZMB1B Pull targets per region x product (cells marked change), interval, missing "
                                     "products, direct-sales Min Qty."),
    "break_check": (break_check, "Round-break check: stock on hand vs days of sales, € per warehouse a Flash Flood "
                                 "would take, and stock parked where it isn't selling."),
    "valuation_explain": (valuation_explain, "Why valuation jumps: the formula (average profit per day x 800) and the "
                                             "5-day bill (carbon tax + main-warehouse fees) that makes it dip."),
    "market_check": (market_check, "Whole-market sales by product and region (Market table, every 5 days): regional "
                                   "split vs practice, product mix, market average price, suggestions."),
    "vendor_decision": (vendor_decision, "V04 vs V08 for the next PO: extra euros if it went to V08, break-even tax."),
    "purchase_plan": (purchase_plan, "MD61 targets per product, order quantities, vendor plan, storage and cash checks."),
    "supplier_table": (supplier_table, "V04 vs V08 all-in cost per unit at today's tax, break-even tax, cycle plan with PO fees."),
    "carbon_report": (carbon_report, "Carbon by source, tax, kg per unit sold, and the levers."),
    "disruption_status": (disruption_status, "Active disruptions with first moves, detected events, and the cost of each if it hit now."),
    "competitor_report": (competitor_report, "Data Breach only: rivals' prices, volumes, regions, suppliers, carbon, gaps, countermeasures."),
    "explain_valuation": (explain_valuation, "How valuation is computed and what €1 of profit or a €5,000 report is worth."),
}


# ------------------------------------------------------------------ the Overview tab: plain numbers and charts
def disruption_costs(st: GameState) -> dict:
    """Carbon tax each disruption has added for OUR team so far (our own carbon rows, detected start days, Job Aid
    normal values). Kg-type disruptions are priced at the round's tax before the decree; the Carbon Decree = its
    +€0.20/kg on every kg, minus the energy it saves. Dec 1 evening, Team A: Gridlock €770, Cold Spell €2,381,
    Decree €6,271, Supplier €2,311 (€11,733 of our €18,046 carbon tax)."""
    c = st.carbon
    if c.empty or "factor" not in c or c["factor"].isna().all() or "subtype" not in c:
        return {"available": False, "rows": [], "total_eur": 0}
    found = {e["type"] if e["type"] != "supplier" else f"supplier:{e.get('vendor')}": e
             for e in st.detected.get("found", [])}
    for d in st.s.disruptions + st.extra:          # typed ones count too (round start = day 1 of that round)
        k = d.get("type") if d.get("type") != "supplier" else f"supplier:{str(d.get('vendor', '')).upper()}"
        if k not in found and d.get("type"):
            found[k] = {**d, "day": (int(d.get("round") or 1) - 1) * st.r.days_per_round + 1}
    lg, dpr = st.s.logistics, st.r.days_per_round
    tax_seen = (st.detected.get("measured") or {}).get("tax_by_round") or st.implied_tax()
    grid = found.get("hub_gridlock")
    cold = found.get("cold_spell")
    dec = found.get("carbon_decree")
    sups = {k.split(":")[1]: v for k, v in found.items() if k.startswith("supplier:")}
    on = lambda e, d: e is not None and d >= int(e.get("day") or 1)
    eur = {"Hub Gridlock": 0.0, "Cold Spell": 0.0, "Carbon Decree": 0.0, "Supplier Disruption": 0.0}
    for _, r in c.iterrows():
        d = int(r["day"])
        rnd = int(r.get("round") or (d - 1) // dpr + 1)
        n_dec = int(dec.get("count", 1)) if on(dec, d) else 0
        t_full = float(tax_seen.get(rnd) or (st.s.base_tax(rnd) + 0.20 * n_dec))
        t_base = max(0.0, t_full - 0.20 * n_dec)
        f, kg = float(r["factor"] or 0), float(r["kg"] or 0)
        n = kg / f if f else 0.0
        sub = str(r["subtype"]).lower()
        origin = str(r.get("origin", "")).strip().upper()
        if n_dec:
            eur["Carbon Decree"] += 0.20 * n_dec * kg
        if sub.startswith("internal transfer") and on(grid, d):
            eur["Hub Gridlock"] += max(0.0, f - lg.transfer_kg) * n * t_base
        elif sub.startswith("deliver") and origin == CENTRAL and on(grid, d):
            eur["Hub Gridlock"] += max(0.0, f - lg.central_kg) * n * t_base
        elif sub.startswith("goods receipt") and origin in st.s.vendors:
            extra = f - float(st.s.vendors[origin]["po_kg"])
            g_part = 100.0 if on(grid, d) else 0.0
            eur["Hub Gridlock"] += min(max(0.0, extra), g_part) * n * t_base
            if on(sups.get(origin), d):
                eur["Supplier Disruption"] += max(0.0, extra - g_part) * n * t_base
        elif sub.startswith("upstream") and origin in st.s.vendors:
            q = n
            if on(sups.get(origin), d):
                eur["Supplier Disruption"] += float(sups[origin].get("kg_unit") or supplier_size(origin)[0]) * q * t_base
            if on(cold, d) and r.get("product") in (cold.get("products") or []):
                eur["Cold Spell"] += float(cold.get("kg_unit") or 5.0) * q * t_base
        elif sub.startswith("purchased energy"):
            if on(cold, d):
                eur["Cold Spell"] -= 25.0 * t_base
            if n_dec:
                eur["Carbon Decree"] -= 50.0 * n_dec * t_base
    per_day = 10 * 8 / ((7.0 + float(st.valuation_row().get("risk") or 3.0)) / 100.0)
    end = st.r.rounds * st.r.days_per_round
    rows = [{"disruption": k, "eur": round(v), "final_valuation_eur": round(v * per_day / end), "kind": "carbon tax"}
            for k, v in eur.items() if abs(v) >= 1]
    carbon_eur = sum(r_["eur"] for r_ in rows)
    # stock a Flash Flood scrapped (Dec 2: every team lost West on day 21; we lost €29,573, Team D €53,710)
    flood = sum(float(e.get("eur") or 0) for e in st.detected.get("found", []) if e.get("type") == "flash_flood")
    if flood >= 1:
        rows.append({"disruption": "Flash Flood (stock lost)", "eur": round(flood),
                     "final_valuation_eur": round(flood * per_day / end), "kind": "stock lost"})
    total_tax = float((c["kg"] * 0).sum())
    fp = st.df("Financial_Postings")
    if fp is not None and not fp.empty and {"account", "amount"} <= set(fp.columns):
        total_tax = float(fp.loc[fp["account"].astype(str).str.contains("Carbon", case=False, na=False), "amount"].abs().sum())
    tot = sum(r["eur"] for r in rows)
    return _py({"available": True, "rows": sorted(rows, key=lambda r: -r["eur"]), "total_eur": round(tot),
                "carbon_eur": round(carbon_eur), "stock_lost_eur": round(flood),
                "total_final_valuation_eur": round(tot * per_day / end), "carbon_tax_paid": round(total_tax),
                "how": "Carbon: extra tax vs the same moves with no disruption. Flood: the stock it scrapped. Each € = "
                       f"€{per_day / end:,.0f} of final valuation."})


def short_source(activity: str) -> str:
    """Short names for the carbon chart legend."""
    a = activity.lower()
    vendor = activity[activity.find("(") + 1:activity.find(")")] if "(" in activity and ")" in activity else ""
    if a.startswith("products purchased"):
        return f"Units bought{' ' + vendor if vendor else ''}"
    if a.startswith("goods receipt"):
        return f"Supplier deliveries{' ' + vendor if vendor else ''}"
    if "main warehouse" in a and a.startswith("sales"):
        return "Main-warehouse orders"
    if a.startswith("sales from regional"):
        return "Regional orders"
    if a.startswith("stock transfers"):
        return "Trucks"
    if "purchased energy" in a:
        return "Energy"
    if a.startswith("overhead"):
        return "Overhead"
    if a.startswith("overstock"):
        return "Over 4,000 units"
    return activity


def stock_history(st: GameState) -> dict:
    """Stock at the START of every day so far (what the game charges storage on), split by warehouse, plus the peak,
    the days over the free 4,000 and what they cost. Dec 2 friendly: the chat answered "0 days over 4,000" from
    today's stock alone; Team C really started days 11 and 12 over (4,653 and 4,270) and paid €300 + 1,000 kg."""
    lg = st.s.logistics
    locs = [(CENTRAL, "main")] + [(REGIONS[r]["loc"], REGIONS[r]["name"].lower()) for r in REGION_KEYS]
    rows = []
    for d in range(1, st.day + 1):
        row = {"day": d}
        for loc, nm in locs:
            row[nm] = round(st.opening(loc, None, d))
        row["total"] = sum(row[nm] for _, nm in locs)
        rows.append(row)
    tonight = round(st.total_stock()) if st.day else 0
    have = [r_ for r_ in rows if r_["total"] > 0]
    peak = max(have, key=lambda r_: r_["total"]) if have else None
    over = [r_ for r_ in rows if r_["total"] > lg.storage_free]
    blocks = sum(math.ceil((r_["total"] - lg.storage_free) / 1000) for r_ in over)
    paid_eur = paid_kg = None
    fp = st.df("Financial_Postings")
    if fp is not None and not fp.empty and "account" in fp:
        acc = fp["account"].astype(str)
        gl = fp["gl"].astype(str) if "gl" in fp else pd.Series([""] * len(fp), index=fp.index)
        wh = fp[acc.str.contains("Warehousing Costs", case=False, na=False) | gl.str.startswith("478100")]
        paid_eur = round(float(wh["amount"].abs().sum())) if not wh.empty else 0
    c = st.carbon
    if not c.empty and "activity" in c:
        paid_kg = round(float(c.loc[c["activity"].astype(str).str.startswith("Overstock"), "kg"].sum()))
    est = round(blocks * (st.p.overflow_fee + st.p.overflow_kg * st.p.tax))
    if not rows:
        text = "No stock data yet."
    elif over:
        lst = ", ".join(f"day {r_['day']} ({r_['total']:,})" for r_ in over[:6]) + (f" and {len(over) - 6} more" if len(over) > 6 else "")
        text = (f"{len(over)} day{'' if len(over) == 1 else 's'} started over {lg.storage_free:,} units: {lst}. "
                f"Peak {peak['total']:,} on day {peak['day']}. "
                + (f"The game charged €{paid_eur:,} of storage" + (f" and {paid_kg:,} kg of overstock carbon" if paid_kg else "")
                   + "." if paid_eur is not None else f"About €{est:,} of storage and carbon."))
    else:
        text = (f"Never over {lg.storage_free:,} units at the start of a day. Peak {peak['total']:,} on day "
                f"{peak['day']}." if peak else "No stock yet.")
    return _py({"by_day": rows, "after_today": tonight, "peak_units": peak["total"] if peak else 0,
                "peak_day": peak["day"] if peak else None, "days_over_free": [r_["day"] for r_ in over],
                "free_units": lg.storage_free, "overstock_paid_eur": paid_eur, "overstock_kg": paid_kg,
                "overstock_estimate_eur": est,
                "how_to_read": "Units at the START of each day (the game charges storage on this). after_today = "
                               "tomorrow's opening stock as far as the feed shows.",
                "text": text})


def overview(st: GameState) -> dict:
    """Plain numbers and chart data for the Overview tab (all for OUR team)."""
    snap = snapshot(st)
    s = st.sales
    vs = st.valuation_series()
    out = {"day": st.day, "round": st.round}
    # profit per day (from the valuation table: profit is cumulative)
    pdays = []
    if not vs.empty and "profit" in vs:
        v = vs.sort_values("day").reset_index(drop=True)
        prev = 0.0
        for _, r in v.iterrows():
            p_ = float(r["profit"] or 0)
            pdays.append({"day": int(r["day"]), "profit": round(p_ - prev), "valuation": round(float(r.get("valuation") or 0))})
            prev = p_
    out["profit_by_day"] = pdays
    worst = min(pdays, key=lambda x: x["profit"]) if pdays else None
    best = max(pdays, key=lambda x: x["profit"]) if pdays else None
    # sales by product: this round and the whole game
    rs = (st.round - 1) * st.r.days_per_round
    prod = []
    for k in PRODUCT_KEYS:
        x = s[s["product"] == k] if not s.empty else s
        xr = x[x["day"] > rs] if not x.empty else x
        q, qr = float(x["qty"].sum()) if not x.empty else 0.0, float(xr["qty"].sum()) if not xr.empty else 0.0
        val = float(x["value"].sum()) if not x.empty else 0.0
        cost = float(x["cost"].sum()) if not x.empty and "cost" in x else 0.0
        prod.append({"product": st.name(k), "units_round": round(qr), "units_game": round(q),
                     "revenue_round": round(float(xr["value"].sum())) if not xr.empty else 0, "revenue_game": round(val),
                     "avg_price": round(val / q, 2) if q else None, "margin_per_unit": round((val - cost) / q, 2) if q else None,
                     "gross_profit_game": round(val - cost)})
    out["by_product"] = prod
    # where we sold: regions and the main warehouse
    reg = []
    if not s.empty:
        for r_ in REGION_KEYS:
            x = s[(s["region"] == r_) & (~s["central"])]
            reg.append({"where": REGIONS[r_]["name"] + " warehouse", "units": round(float(x["qty"].sum()))})
        reg.append({"where": "Main warehouse (03)", "units": round(float(s.loc[s["central"], "qty"].sum()))})
    out["by_region"] = reg
    # carbon by source (game) and by 5-day bill
    c = st.carbon
    src = []
    if not c.empty:
        g = c.groupby("activity")["kg"].sum().sort_values(ascending=False)
        src = [{"source": short_source(str(a)), "kg": round(float(v))} for a, v in g.items() if v > 0]
    out["carbon_by_source"] = src
    bills = []
    fp = st.df("Financial_Postings")
    if fp is not None and not fp.empty and {"account", "amount", "day"} <= set(fp.columns):
        car = fp[fp["account"].astype(str).str.contains("Carbon", case=False, na=False)]
        bills = [{"day": int(d), "carbon_tax": round(float(a))} for d, a in car.groupby("day")["amount"].sum().abs().items()]
    out["carbon_bills"] = bills
    # stock now by product and location
    stock = []
    for k in PRODUCT_KEYS:
        for loc in [CENTRAL] + [REGIONS[r_]["loc"] for r_ in REGION_KEYS]:
            stock.append({"product": st.name(k), "where": warehouse_name(loc), "units": round(st.stock_now(loc, k))})
    out["stock"] = stock
    sh = stock_history(st)
    out["stock_history"] = sh
    # prices vs target
    pa = price_advice(st)["products"]
    out["prices"] = [{"product": x["name"], "price_now": x["price"], "target": x["target_price"], "full_cost": x["floor"],
                      "gap_eur": x["gap_eur"]} for x in pa]
    dc = disruption_costs(st)
    out["disruption_costs"] = dc
    units_game = float(s["qty"].sum()) if not s.empty else 0.0
    kg_game = float(c["kg"].sum()) if not c.empty else 0.0
    out["kpis"] = {
        "valuation": snap["valuation"], "profit": snap["profit"],
        "profit_today": pdays[-1]["profit"] if pdays else None,
        "units_today": snap["units_sold_today"], "units_round": round(sum(p_["units_round"] for p_ in prod)),
        "revenue_round": round(sum(p_["revenue_round"] for p_ in prod)),
        "carbon_tax_paid": dc.get("carbon_tax_paid") if dc.get("available") else round(sum(b["carbon_tax"] for b in bills)),
        "kg_per_unit": round(kg_game / units_game, 2) if units_game else None,
        "stock": snap["total_stock"], "cash": snap["cash"],
        "peak_stock": sh["peak_units"], "peak_day": sh["peak_day"], "days_over_4000": len(sh["days_over_free"]),
    }
    lines = []
    if best and worst and len(pdays) >= 3:
        money = lambda x: ("−" if x < 0 else "") + f"€{abs(x):,.0f}"
        lines.append(f"Best day so far: day {best['day']} ({money(best['profit'])}). Worst: day {worst['day']} "
                     f"({money(worst['profit'])})" + (": a 5-day carbon bill day." if worst["day"] % BILL_EVERY == 0 else "."))
    top = max(prod, key=lambda x: x["gross_profit_game"]) if prod else None
    if top and top["gross_profit_game"] > 0:
        lines.append(f"{top['product']} has earned the most gross profit (€{top['gross_profit_game']:,}).")
    slow = [p_ for p_ in prod if p_["units_game"] and p_["margin_per_unit"] and p_["margin_per_unit"] > 9]
    if slow:
        lines.append("Margin over €9 a unit on " + ", ".join(p_["product"] for p_ in slow) + ": customers react to "
                     "euros, so these sell slowly. Same € margin on every product (Prices tab).")
    if dc.get("available") and dc["total_eur"] >= 500:
        lines.append(f"Disruptions have cost ~€{dc['total_eur']:,} so far"
                     + (f" (€{dc['stock_lost_eur']:,} of it flooded stock)" if dc.get("stock_lost_eur") else "")
                     + f" ≈ €{dc['total_final_valuation_eur']:,} of final valuation.")
    if sh["days_over_free"]:
        lines.append(sh["text"])
    out["takeaways"] = lines
    return _py(out)


def competitor_summary(st: GameState) -> dict:
    from .competitors import summary
    return summary(st)


TOOLS.update({
    "overview": (overview, "Plain numbers and chart data: profit by day, sales by product and region, carbon by source "
                           "and by bill, stock by warehouse, prices vs target, and short takeaways."),
    "stock_history": (stock_history, "Stock at the start of EVERY day so far by warehouse, the peak, which days were "
                                     "over 4,000 and what that cost. Use for any question about stock in the past "
                                     "(never answer those from today's stock)."),
    "disruption_costs": (disruption_costs, "What each disruption has cost us so far (extra carbon tax; stock a flood "
                                           "scrapped), and what it means for "
                                           "final valuation."),
    "competitor_summary": (competitor_summary, "Data Breach, short: rank, a few numbers per active team, at most four "
                                               "things to do. Use this before competitor_report."),
})
TOOLS["disruption_status"] = (disruption_status, "Disruptions in force (found in the feed by themselves, or picked), "
                                                 "what the feed shows, first moves, when each started, and the cost of "
                                                 "each if it hit now.")
