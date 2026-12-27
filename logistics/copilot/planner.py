"""Demand planner: simulate the rest of the game many times to compare ordering and trucking rhythms.

Each simulated day: store orders arrive per region x product (Poisson count, lumpy sizes as in the rehearsals);
regions sell first, then the main warehouse fills orders of at least Min Qty (fee + carbon per order); Pull trucks run
every Ts days; a full PO every Tp days orders up to the MD61 target, trimmed so the peak stays under 4,000 units;
stock above 4,000 pays rent and reefer carbon; every kg is taxed at the round's rate.

It starts from TODAY's stock, open POs and demand estimate (copilot/demand.py), so its answer changes as the game
does. Calibrated on four games: order sizes, lead times (V04: 1 day 57%, 2 days 43%), lines per order, carbon
factors, and the fact that a delivery only reaches the regions on the NEXT day's truck (game 4: the day-31 delivery
missed the day-31 truck).
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from .config import CENTRAL, ORDER_SIZE, PRODUCT_KEYS, REGION_KEYS, REGIONS

LEAD_P = {"V04": {1: 0.57, 2: 0.43}, "V08": {1: 0.25, 2: 0.25, 3: 0.33, 4: 0.17}}
LINES_PER_REGION_ORDER = 1.7
LINES_PER_MAIN_ORDER = 2.0


@dataclass
class Policy:
    po_every: int = 4
    truck_every: int = 2
    region_cover: float = 3.0      # safety days on top of truck interval + 1 day transit
    main_cover: float = 2.5        # safety days on top of PO cycle + lead + transit
    main_sales: bool = True
    min_qty: float = 100.0
    margin_eur: float | None = None   # None = today's planned prices; a number = full cost + this


def _inputs(st, policy: Policy):
    from . import engine
    costs = engine.product_costs(st)
    planned = engine.plan_prices(st)
    dm = st.demand_model
    prices = np.array([planned[k] if policy.margin_eur is None else costs[k]["true_cost"] + policy.margin_eur
                       for k in PRODUCT_KEYS], float)
    demand = np.array([[dm.rate(k, rg, prices[i]) for rg in REGION_KEYS] for i, k in enumerate(PRODUCT_KEYS)], float)
    unit = np.array([st.s.product(k)[engine.chosen_vendor(st, k)] for k in PRODUCT_KEYS], float)
    vendor = engine.chosen_vendor(st, PRODUCT_KEYS[0])
    main = np.array([st.stock_now(CENTRAL, k) for k in PRODUCT_KEYS], float)
    reg = np.array([[st.stock_now(REGIONS[rg]["loc"], k) for rg in REGION_KEYS] for k in PRODUCT_KEYS], float)
    pipe = {}
    o = st.open_pos()
    if not o.empty and "gr_day" in o:
        for _, row in o.iterrows():
            if row.get("product") in PRODUCT_KEYS:
                d = int(row["gr_day"]) if row["gr_day"] == row["gr_day"] else st.day + 2
                pipe.setdefault(max(d, st.day + 1), np.zeros(6))[PRODUCT_KEYS.index(row["product"])] += float(row["qty"])
    if st.day == 0:
        main = np.array([st.s.product(k)["initial_stock"] for k in PRODUCT_KEYS], float)
    return prices, demand, unit, vendor, main, reg, pipe


def simulate(st, policy: Policy, n: int = 200, seed: int = 3) -> dict:
    r, p, lg = st.r, st.p, st.s.logistics
    prices, demand, unit, vendor, main0, reg0, pipe0 = _inputs(st, policy)
    end = r.rounds * r.days_per_round
    start = max(1, st.day + 1)
    if start > end:
        return {}
    rng = np.random.default_rng(seed)
    size = np.array([ORDER_SIZE[k] for k in PRODUCT_KEYS], float)
    lam = demand / size[:, None]
    D = demand.sum(axis=1)
    lead_days = r.lead_days.get(vendor, 2)
    target_reg = np.maximum(size[:, None], np.ceil(demand * (policy.truck_every + r.transit_days + policy.region_cover) / 10) * 10)
    S_main = D * (policy.po_every + lead_days + r.transit_days + policy.main_cover)
    main = np.repeat(main0[None], n, 0)
    reg = np.repeat(reg0[None], n, 0)
    transit = np.zeros((n, 6, 3))
    pipe = {d: np.repeat(q[None], n, 0) for d, q in pipe0.items()}
    keys = ["rev", "cogs", "po_fee", "truck_fee", "main_fee", "over_fee", "tax", "kg", "units", "want", "pos", "trucks",
            "over_days", "peak", "empty"]
    acc = {k: np.zeros(n) for k in keys}
    lp = LEAD_P.get(vendor, LEAD_P["V04"])
    for day in range(start, end + 1):
        tax = st.s.base_tax((day - 1) // r.days_per_round + 1) + (p.tax - st.s.base_tax(max(1, st.round))) * (st.round > 0)
        kg = np.zeros(n)
        reg += transit
        transit[:] = 0
        arriving = pipe.pop(day) if day in pipe else None      # lands today, usable from tomorrow's truck
        # PO day: order up to target on the total position, trimmed to fit storage
        if (day - 1) % policy.po_every == 0 and day <= end - 2:
            on_order = (sum(pipe.values()) if pipe else 0.0) + (arriving if arriving is not None else 0.0)
            pos = main + reg.sum(axis=2) + on_order
            left = end - day
            S = np.minimum(S_main, D * (left + 2)) if left < policy.po_every + lead_days + 1 else S_main
            q = np.maximum(0.0, S[None] - pos)
            peak = (main + reg.sum(axis=2) + on_order + q).sum(1) - D.sum() * 1.0
            over = np.maximum(0.0, peak - lg.storage_free)
            tot = q.sum(1)
            keep = np.where(tot > 0, np.maximum(0.0, 1 - over / np.maximum(tot, 1)), 1.0)
            q = np.floor(q * keep[:, None])
            placed = q.sum(1) > 0
            u = rng.random(n)
            cum, lead = 0.0, np.full(n, max(lp))
            for L, pr in sorted(lp.items()):
                lead = np.where((u >= cum) & (u < cum + pr), L, lead)
                cum += pr
            for L in sorted(lp):
                arr = np.where((lead == L)[:, None], q, 0.0)
                if arr.any():
                    pipe[day + L] = pipe.get(day + L, 0) + arr
            acc["po_fee"] += placed * p.po_fee[vendor]
            kg += placed * p.po_kg[vendor] + (q * np.array([p.unit_kg[vendor][k] for k in PRODUCT_KEYS])).sum(1)
            acc["pos"] += placed
        # customers
        N = rng.poisson(np.broadcast_to(lam, (n, 6, 3)))
        want = N * size[None, :, None] * rng.uniform(0.75, 1.25, (n, 6, 3))
        sold_reg = np.minimum(reg, want)
        reg -= sold_reg
        unmet = want - sold_reg
        sold_main = np.zeros_like(unmet)
        if policy.main_sales:
            elig = unmet * ((size * LINES_PER_MAIN_ORDER) >= policy.min_qty)[None, :, None]
            need = elig.sum(2)
            frac = np.where(need > 0, np.minimum(1, main / np.maximum(need, 1e-9)), 0)
            sold_main = elig * frac[:, :, None]
            main -= sold_main.sum(2)
            orders_main = np.ceil(np.where(sold_main > 0.5, sold_main / size[None, :, None], 0)).sum((1, 2)) / LINES_PER_MAIN_ORDER
            acc["main_fee"] += orders_main * p.central_fee
            kg += orders_main * p.central_kg
        sold = sold_reg + sold_main
        acc["rev"] += (sold * prices[None, :, None]).sum((1, 2))
        acc["cogs"] += (sold * unit[None, :, None]).sum((1, 2))
        acc["units"] += sold.sum((1, 2))
        acc["want"] += want.sum((1, 2))
        orders_reg = np.ceil(np.where(sold_reg > 0.5, sold_reg / size[None, :, None], 0)).sum((1, 2)) / LINES_PER_REGION_ORDER
        kg += orders_reg * p.region_kg
        acc["empty"] += (reg <= 0.5).sum((1, 2))
        # Pull trucks
        if day >= 2 and (day - 2) % policy.truck_every == 0 and day < end:
            need = np.maximum(0.0, target_reg[None] - reg)
            tot = need.sum(2)
            frac = np.where(tot > 0, np.minimum(1, main / np.maximum(tot, 1e-9)), 0)
            ship = np.floor(need * frac[:, :, None])
            main -= ship.sum(2)
            transit += ship
            trucks = (ship.sum(1) > 0).sum(1)
            acc["truck_fee"] += trucks * p.transfer_fee
            kg += trucks * p.transfer_kg
            acc["trucks"] += trucks
        if arriving is not None:
            main += arriving
        stock = main.sum(1) + reg.sum((1, 2)) + transit.sum((1, 2))
        blocks = np.ceil(np.maximum(0, stock - lg.storage_free) / 1000)
        acc["over_fee"] += blocks * p.overflow_fee
        kg += blocks * p.overflow_kg + p.energy_kg_day + p.other_kg_day
        acc["over_days"] += blocks > 0
        acc["peak"] = np.maximum(acc["peak"], stock)
        acc["kg"] += kg
        acc["tax"] += kg * tax
    profit = acc["rev"] - acc["cogs"] - acc["po_fee"] - acc["truck_fee"] - acc["main_fee"] - acc["over_fee"] - acc["tax"]
    days = end - start + 1
    m = lambda k: float(np.mean(acc[k]))
    return {"profit": round(float(np.mean(profit))), "profit_low": round(float(np.percentile(profit, 10))),
            "profit_per_day": round(float(np.mean(profit)) / days), "units_per_day": round(m("units") / days),
            "fill_pct": round(100 * m("units") / max(1.0, m("want")), 1),
            "empty_shelf_pct": round(100 * m("empty") / (18 * days), 1), "peak_stock": round(m("peak")),
            "overflow_days": round(m("over_days"), 1), "pos": round(m("pos"), 1), "trucks": round(m("trucks")),
            "main_orders": round(m("main_fee") / max(1.0, p.central_fee), 1),
            "kg_per_unit": round(m("kg") / max(1.0, m("units")), 2), "days": days,
            "valuation_gain": None}


def compare_policies(st, n: int = 150) -> dict:
    """The current settings vs nearby rhythms, from today to the end of the game."""
    r = st.r
    cur = Policy(po_every=int(st.po_cycle), truck_every=int(r.transfer_interval), region_cover=r.region_safety_days,
                 main_cover=r.main_safety_days, main_sales=True, min_qty=r.central_min_qty)
    if st.r.rounds * st.r.days_per_round - st.day < 2:
        return {"rows": [], "best": None, "current": None, "note": "Game over: nothing left to plan."}
    rows = []
    for tp in sorted({3, 4, 5, 6, 8, cur.po_every}):
        for ts in sorted({2, 3, 4, cur.truck_every}):
            pol = Policy(po_every=tp, truck_every=ts, region_cover=cur.region_cover, main_cover=cur.main_cover,
                         min_qty=cur.min_qty)
            res = simulate(st, pol, n=n)
            rows.append({"po_every": tp, "truck_every": ts, "current": tp == cur.po_every and ts == cur.truck_every, **res})
    rows.sort(key=lambda x: -x["profit"])
    best = rows[0]
    current = next((x for x in rows if x["current"]), None)
    gap = (best["profit"] - current["profit"]) if current else 0
    note = ("Your current rhythm is the best of these." if current is best or gap < 500 else
            f"Ordering every {best['po_every']} days and trucking every {best['truck_every']} days would add about "
            f"€{gap:,.0f} by the end (≈ €{gap * 16:,.0f} of valuation). Change it in the sidebar's Planning settings.")
    return {"rows": rows, "best": best, "current": current, "note": note}


def compare_margins(st, margins=(5.0, 5.5, 6.0, 6.5, 7.0, 8.0), n: int = 150) -> list[dict]:
    """What if every product carried a different euro margin over its full cost? (current rhythm)"""
    r = st.r
    out = []
    for mgn in margins:
        pol = Policy(po_every=int(st.po_cycle), truck_every=int(r.transfer_interval), region_cover=r.region_safety_days,
                     main_cover=r.main_safety_days, min_qty=r.central_min_qty, margin_eur=mgn)
        res = simulate(st, pol, n=n)
        if res:
            out.append({"margin_eur": mgn, **res})
    return out


def capacity_check(st) -> dict:
    """Does the plan fit in 4,000 units? Peak after the next PO lands vs free space, and the regional targets' share."""
    from . import engine
    pp = engine.purchase_plan(st)
    tp = engine.transfer_plan(st)
    D = sum(x["demand_per_day"] for x in pp["rows"])
    return {"demand_per_day": round(D), "sustainable_per_day": round(engine.sustainable_units_per_day(st)),
            "peak_after_next_po": pp["projected_peak_stock"], "free_space": st.s.logistics.storage_free,
            "regional_targets_total": tp["total_regional_targets"],
            "days_of_stock_at_peak": round(pp["projected_peak_stock"] / D, 1) if D else None,
            "trimmed": pp["trimmed_to_fit_storage"],
            "verdict": ("Fits: room to spare." if pp["projected_peak_stock"] < 0.85 * st.s.logistics.storage_free else
                        "At the limit: the PO was trimmed to keep the peak under 4,000." if pp["trimmed_to_fit_storage"] else
                        "Close to the limit but fits.")}


def demand_plan(st, simulate_policies: bool = True) -> dict:
    """Everything the demand planner needs on one page."""
    from . import engine
    dm = st.demand_model
    pa = engine.price_advice(st)
    planned = engine.plan_prices(st)
    rows = []
    for x in pa["products"]:
        k = x["product"]
        row = {"product": k, "name": x["name"], "price_now": x["price"], "planned_price": planned[k],
               "target_price": x["target_price"], "full_cost": x["floor"]}
        for rg in REGION_KEYS:
            row[f"{rg}_per_day"] = round(dm.rate(k, rg, planned[k]), 1)
            row[f"{rg}_source"] = dm.info[(k, rg)]["source"]
        row["total_per_day"] = round(sum(row[f"{rg}_per_day"] for rg in REGION_KEYS), 1)
        row["profit_per_day"] = round(row["total_per_day"] * (planned[k] - x["floor"]))
        row["ladder"] = x["ladder"]
        rows.append(row)
    tot = sum(r_["total_per_day"] for r_ in rows) or 1.0
    for r_ in rows:
        r_["share_of_units_pct"] = round(100 * r_["total_per_day"] / tot, 1)
        r_["region_split_pct"] = {rg: round(100 * r_[f"{rg}_per_day"] / max(r_["total_per_day"], 1e-9)) for rg in REGION_KEYS}
    out = {"day": st.day, "products": rows, "market_level_vs_rehearsals": round(dm.level, 2),
           "units_lost_per_eur_pct": round(dm.units_change_per_eur() * 100, 1),
           "capacity": capacity_check(st), "targets": pa["targets"]}
    if simulate_policies:
        out["policies"] = compare_policies(st)
        out["margins"] = compare_margins(st)
    return out
