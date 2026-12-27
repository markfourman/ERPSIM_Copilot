"""Day 1, before the feed has any data: what to type, in order, with numbers to copy.

The live feed only shows a game day once it is over, so during day 1 the co-pilot has nothing to read. Game 4 (Nov 27):
a flat +300 of every product in MD61 (1,800 units) added under 2 days of Milk (~166/day) but over 10 days of Cream
(~29/day, on top of the 10 days already in stock). This plan uses what four practice games showed instead:

- prices: full cost + the same euros on every product (engine.target_prices);
- demand per product and region at those prices (the four-game starting demand), tilted by two questions:
  which products to lean on, and how much to trust the practice regional pattern (Dec 1 / Dec 4 may differ);
- MD61 forecast = demand x (PO cycle + lead + transit + safety) days; MRP orders it minus the 3,000 starting units;
  trimmed so the first delivery doesn't push stock past 4,000 (on day 1 the regions are empty, so almost nothing
  sells before it lands);
- ZMB1B Pull targets for all 18 cells;
- the V04 / V08 decision, made before MRP runs.
"""
from __future__ import annotations

import copy
import math

from . import engine
from .config import DEMAND_PRIOR_AT_LIST, ORDER_SIZE, PRODUCT_KEYS, REGION_KEYS
from .model import GameState

MIX_OPTIONS = {
    "practice": "Practice mix (recommended): Milk ≈ a third, Yoghurt ≈ a quarter, the rest smaller",
    "stock": "Follow the starting stock (if this game's starting stock differs from 950/300/700/350/400/300)",
    "milk": "Lean harder on Milk and Yoghurt (+20%), less Cheese, Cream and Butter (−20%)",
    "premium": "Lean on Cheese and Cream (+25%), a little less Milk and Yoghurt (−10%)",
}
MIX_FACTORS = {
    "practice": {},
    "stock": {},
    "milk": {"T01": 1.2, "T03": 1.2, "T02": 0.8, "T04": 0.8, "T05": 0.8},
    "premium": {"T02": 1.25, "T04": 1.25, "T01": 0.9, "T03": 0.9},
}
REGION_OPTIONS = {
    "practice": "Practice pattern: Milk and Ice Cream North, Yoghurt and Cream South, Cheese West",
    "hedge": "Hedge (recommended): half practice pattern, half even thirds",
    "even": "Even thirds (no idea where demand is)",
}
# Dec 1 World Practice ("new market"): the regional split matched practice again (Milk 60% North, Yoghurt 52% South,
# Cheese 72% West). Share of day-1 stock in the wrong region: even thirds 20%, practice pattern 10%, hedge 8%.
JOB_AID_STOCK = {"T01": 950, "T02": 300, "T03": 700, "T04": 350, "T05": 400, "T06": 300}


def default_regions(settings) -> str:
    return "hedge" if getattr(settings.rules, "new_market", False) else "practice"
SOLD_BEFORE_LANDING = 0.25      # share of a day's demand that sells per day before the first delivery (regions empty)


def _settings_with_tax(settings, tax: float | None):
    s = copy.deepcopy(settings)
    if tax is not None:
        sched = list(s.rules.tax_by_round) or [0.10]
        sched[0] = float(tax)
        s.rules.tax_by_round = sched
    s.pending = {}
    s.current_targets = {}
    return s


def day_one_plan(settings, mix: str = "practice", regions: str | None = None, tax: float | None = None,
                 start_stock: dict | None = None) -> dict:
    s = _settings_with_tax(settings, tax)
    st = GameState({}, s)
    r = s.rules
    regions = regions or default_regions(s)
    tg = engine.target_prices(st)["prices"]
    costs = engine.product_costs(st)
    dm = st.demand_model
    stock = {k: float((start_stock or {}).get(k, s.product(k)["initial_stock"])) for k in PRODUCT_KEYS}
    fac = dict(MIX_FACTORS.get(mix, {}))
    if mix == "stock":                        # demand in proportion to this game's starting stock (same total)
        base = {k: dm.rate(k, None, tg[k]) for k in PRODUCT_KEYS}
        tot_d, tot_s = sum(base.values()), sum(stock.values()) or 1.0
        fac = {k: (tot_d * stock[k] / tot_s) / base[k] if base[k] > 0 else 1.0 for k in PRODUCT_KEYS}
    w = {"practice": 1.0, "hedge": 0.5, "even": 0.0}.get(regions, 1.0)
    dem = {}
    for k in PRODUCT_KEYS:
        tot = dm.rate(k, None, tg[k]) * fac.get(k, 1.0)       # product total (the split comes from the question)
        ptot = sum(DEMAND_PRIOR_AT_LIST[k].values()) or 1.0
        dem[k] = {rg: tot * (w * DEMAND_PRIOR_AT_LIST[k][rg] / ptot + (1 - w) / 3) for rg in REGION_KEYS}
    total = {k: sum(v.values()) for k, v in dem.items()}
    lead = int(r.lead_days.get("V04", 2))
    horizon = st.po_cycle + lead + r.transit_days + r.main_safety_days
    md61 = {k: int(math.ceil(total[k] * horizon)) for k in PRODUCT_KEYS}
    order = {k: max(0, md61[k] - int(stock[k])) for k in PRODUCT_KEYS}
    sold_before = {k: SOLD_BEFORE_LANDING * total[k] * lead for k in PRODUCT_KEYS}
    peak = sum(stock[k] + order[k] - sold_before[k] for k in PRODUCT_KEYS)
    free = s.logistics.storage_free
    trimmed = {}
    tot_order = sum(order.values())
    if peak > free and tot_order > 0:
        keep = max(0.0, 1.0 - (peak - free) / tot_order)
        for k in PRODUCT_KEYS:
            new = int(math.floor(order[k] * keep))
            if new < order[k]:
                trimmed[k] = order[k] - new
                md61[k] -= order[k] - new
                order[k] = new
        peak = sum(stock[k] + order[k] - sold_before[k] for k in PRODUCT_KEYS)
    days_cover = r.transfer_interval + r.transit_days + r.region_safety_days
    pull = {k: {rg: int(max(ORDER_SIZE.get(k, 20), math.ceil(dem[k][rg] * days_cover / 10) * 10)) for rg in REGION_KEYS}
            for k in PRODUCT_KEYS}
    vd = engine.vendor_decision(st, order)
    cs = engine.central_sales_advice(st)
    grand = sum(total.values()) or 1.0
    products = [{"product": k, "name": s.product(k)["name"], "price": tg[k], "full_cost": costs[k]["true_cost"],
                 "demand_per_day": round(total[k], 1), "mix_pct": round(100 * total[k] / grand, 1),
                 "start_stock": int(stock[k]), "start_days": round(stock[k] / total[k], 1) if total[k] else None,
                 "md61": md61[k], "mrp_orders": order[k], "trimmed": trimmed.get(k, 0),
                 "N": pull[k]["N"], "S": pull[k]["S"], "W": pull[k]["W"],
                 "N_day": round(dem[k]["N"], 1), "S_day": round(dem[k]["S"], 1), "W_day": round(dem[k]["W"], 1)}
                for k in PRODUCT_KEYS]
    steps = [
        ("Carbon price", "ZME12", f"Read the Carbon Price box and type it in the box above (used here: €{st.p.tax:.2f}/kg)."),
        ("Vendor first: V04 for every product", "ZME12 / ME59N",
         f"Before MRP runs, check every product's supplier is V04. V08 would cost about €{vd['v08_extra_eur']:,} more on "
         "this order. After ME59N, every line must say V04."),
        ("Prices", "VK32", "Type the six prices below (channel 16)."),
        ("Forecast", "MD61", f"Type the six MD61 numbers below. MRP will order {sum(order.values()):,} units "
                             f"(forecast minus your 3,000 starting units)."),
        ("Run MRP and make the PO", "MD01 → ME59N", "Run MRP, then convert the purchase requisitions. Check: one PO, "
                                                    "vendor V04 on every line. Then press 'I placed this PO'."),
        ("Pull targets", "ZMB1B", f"Planning mode Pull, scheduling every {r.transfer_interval} days, the 18 targets below "
                                  "(every product in every region). Then press 'I typed these targets'."),
        ("Direct sales from the main warehouse", "03", f"{cs['advice']}."),
        ("Days 2-5: learn this market", "", "Every truck day, compare where each product sells (Transfers: days left; "
                                            "Demand plan: Market check from day 5) and retype the targets that moved. "
                                            "From day 3, no product keeps the same target in all three regions."),
        ("Then wait", "", f"One change per thing per game day. Next PO: about day {st.po_cycle}, the day before a truck day "
                       "(one PO ≈ 2,000 units of demand)."),
    ]
    return {"tax": st.p.tax, "mix": mix, "regions": regions, "products": products, "steps": steps, "vendor": vd,
            "orders_total": int(sum(order.values())), "peak_after_delivery": round(peak), "free": free,
            "pull_total": int(sum(pull[k][rg] for k in PRODUCT_KEYS for rg in REGION_KEYS)),
            "demand_total": round(grand), "central_sales": cs["advice"], "horizon_days": horizon,
            "note": ("Starting demand comes from five practice games (one client). From day 3 the co-pilot "
                     "learns this market from your own sales, and from day 5 from the whole market's sales by region "
                     "(Market table); the Demand plan tab shows what differs.")}
