"""A practice market for the ERPsim Logistics Sustainability game (Preset 3 with Disruptors).

SIMULATED DATA. This is NOT HEC's market model. It is a simple stand-in so the team can learn the app and the
Excel workbooks before getting real OData access. Every table has a DATA_SOURCE column set to "SIMULATED".
Column names follow the ERPsim OData service as far as we know it (same service as the Manufacturing game);
check them against the real feed at the first practice (Schema tab / Map sheet).

What it models (roughly):
- 12 stores (4 per region) order every day; each region prefers some products (fixed for the game).
- Customers pick between teams by price (and a little by carbon footprint); higher prices shrink demand.
- Sales come from the regional warehouse first, then the main warehouse if a team allows it (Min Qty).
- POs arrive after 1-2 days (V04) or 1-4 days (V08); transfers take 1 day; storage over 4,000 units costs money.
- Carbon from every source in the Job Aid, taxed each day; disruptions change the parameters as in the deck.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from .config import CENTRAL, PRODUCTS, REGIONS, Settings
from .disruptions import effective

AREA_CODE = {"N": "NO", "S": "SO", "W": "WE"}
STORES_PER_REGION = 4


@dataclass
class Policy:
    letter: str
    price_factor: dict                    # product key -> multiplier on the initial price
    vendor: dict                          # product key -> V04 / V08
    po_cycle: int = 3
    cover_days: float = 5.0               # order-up-to = demand x this
    transfer_interval: int = 2
    pull_days: float = 3.0                # regional target = regional demand x this
    central: bool = False
    min_qty: int = 1
    central_day1: bool = True             # sell from 03 on day 1 while regions are empty
    explore: bool = False                 # our demo team runs price tests
    reactive: bool = True                 # simple stock-based price moves


def default_policies(teams: list[str], ours: str) -> dict[str, Policy]:
    keys = [p["key"] for p in PRODUCTS]
    flat = lambda x: {k: x for k in keys}
    styles = [
        dict(price_factor=flat(0.97), vendor=flat("V08"), po_cycle=4, cover_days=6, transfer_interval=1, pull_days=2.5,
             central=True, min_qty=1),                                                           # cheap and green
        dict(price_factor=flat(1.12), vendor=flat("V04"), po_cycle=2, cover_days=4, transfer_interval=1, pull_days=2.5),  # premium
        dict(price_factor=flat(1.00), vendor=flat("V04"), po_cycle=5, cover_days=9, transfer_interval=3, pull_days=5,
             central=True, min_qty=50, reactive=False),                                          # passive, overstocks
        dict(price_factor={**flat(1.00), "T01": 0.95, "T03": 0.95}, vendor=flat("V04"), po_cycle=3, cover_days=5),  # undercuts milk/yoghurt
        dict(price_factor=flat(1.03), vendor={**flat("V04"), "T01": "V08", "T03": "V08"}, po_cycle=3, cover_days=5),  # mixed vendors
    ]
    out, i = {}, 0
    for t in teams:
        if t == ours:
            out[t] = Policy(t, flat(1.0), flat("V04"), po_cycle=3, cover_days=5, transfer_interval=2, pull_days=3.5,
                            central=False, explore=True)
        else:
            out[t] = Policy(t, **styles[i % len(styles)])
            i += 1
    return out


DEMO_DISRUPTIONS = [
    {"type": "cold_spell", "round": 2, "products": ["T01", "T03"]},
    {"type": "data_breach", "round": 3},
    {"type": "supplier", "round": 4, "vendor": "V04"},
    {"type": "flash_flood", "round": 5, "warehouse": "03N"},
]


@dataclass
class SimResult:
    frames: dict                       # all teams (what OData shows during a Data Breach)
    teams: list
    ours: str
    disruptions: list
    region_prefs: dict = field(default_factory=dict)

    def own(self, team: str | None = None) -> dict:
        """What a normal (no breach) OData feed would show one team."""
        code = (team or self.ours) * 2
        out = {}
        for name, df in self.frames.items():
            if df is None or df.empty or "COMPANY_CODE" not in df:
                out[name] = df
            else:
                out[name] = df[df["COMPANY_CODE"] == code].reset_index(drop=True)
        return out


def simulate(seed: int = 7, teams: list[str] | None = None, ours: str = "C", rounds: int = 5,
             days_per_round: int = 10, disruptions: list | None = None, settings: Settings | None = None) -> SimResult:
    rng = np.random.default_rng(seed)
    teams = teams or ["A", "B", "C", "D", "E", "F"]
    S = settings or Settings()
    S.rules.days_per_round = days_per_round
    dis = DEMO_DISRUPTIONS if disruptions is None else disruptions
    S.disruptions = list(dis)
    pol = default_policies(teams, ours)
    keys = [p["key"] for p in PRODUCTS]
    prod = {p["key"]: p for p in PRODUCTS}
    D = rounds * days_per_round
    lg = S.logistics

    # demand: units per team per day at the initial prices, split over regions by a fixed (hidden) preference
    total_units = sum(p["initial_stock"] for p in PRODUCTS)                  # 3,000 units = €140,244 at initial prices
    value0 = sum(p["initial_stock"] * p["initial_price"] for p in PRODUCTS)
    per_team_day = {k: prod[k]["initial_stock"] * 72000.0 / value0 for k in keys}   # market size €72,000/team/day
    prefs = {k: rng.dirichlet([2.0, 2.0, 2.0]) for k in keys}
    base = {(r, k): per_team_day[k] * len(teams) * prefs[k][i] for i, r in enumerate(REGIONS) for k in keys}

    loc_of = {r: REGIONS[r]["loc"] for r in REGIONS}
    locs = [CENTRAL] + [loc_of[r] for r in REGIONS]

    # team state
    st = {}
    for t in teams:
        st[t] = {
            "stock": {l: {k: 0 for k in keys} for l in locs},
            "avg_cost": {k: prod[k]["V04"] for k in keys},
            "price": {k: round(prod[k]["initial_price"] * pol[t].price_factor[k], 2) for k in keys},
            "pipeline": [],          # (arrival_day, key, qty, vendor, unit_price, po_number)
            "in_transit": [],        # (arrival_day, loc, key, qty)
            "cash": lg.start_cash, "recv": [], "pay": [], "profit": 0.0, "min_cash": lg.start_cash,
            "demand_est": {(r, k): per_team_day[k] * prefs[k][i] for i, r in enumerate(REGIONS) for k in keys},
            "kg_window": [], "units_window": [], "po_seq": 0, "so_seq": 0, "last_change": {k: -9 for k in keys},
            "sold_out": {k: 0 for k in keys},
        }
        for k in keys:
            st[t]["stock"][CENTRAL][k] = prod[k]["initial_stock"]

    rows = {n: [] for n in ("Company_Valuation", "Sales", "Inventory", "Purchase_Orders", "Stock_Transfers",
                            "Pricing_Conditions", "Carbon_Emissions", "Independent_Requirements")}
    market_acc = {}

    def when(d):
        return {"SIM_ROUND": (d - 1) // days_per_round + 1, "SIM_STEP": (d - 1) % days_per_round + 1,
                "SIM_PERIOD": (d - 1) // 5 + 1, "SIM_ELAPSED_STEPS": d}

    def carbon(t, d, activity, scope, kg, tax):
        if kg:
            rows["Carbon_Emissions"].append({**when(d), "COMPANY_CODE": t * 2, "ACTIVITY": activity, "SCOPE": scope,
                                             "CO2E_KG": round(kg, 2), "CARBON_TAX_EUR": round(kg * tax, 2)})
        return kg * tax

    for t in teams:   # day-1 price list
        for k in keys:
            rows["Pricing_Conditions"].append({**when(1), "COMPANY_CODE": t * 2, "MATERIAL_NUMBER": f"{t*2}-{k}",
                                               "MATERIAL_DESCRIPTION": prod[k]["name"], "DISTRIBUTION_CHANNEL": 16,
                                               "PRICE": st[t]["price"][k]})

    for d in range(1, D + 1):
        rnd = (d - 1) // days_per_round + 1
        P = effective(S, rnd)
        tax = P.tax
        # ---------------------------------------------------------------- start of day: arrivals, flood
        for t in teams:
            s = st[t]
            for item in [x for x in s["pipeline"] if x[0] == d]:
                _, k, q, v, price, po = item
                tot = sum(s["stock"][l][k] for l in locs)
                s["avg_cost"][k] = (s["avg_cost"][k] * tot + price * q) / max(1, tot + q)
                s["stock"][CENTRAL][k] += q
            s["pipeline"] = [x for x in s["pipeline"] if x[0] != d]
            for item in [x for x in s["in_transit"] if x[0] == d]:
                _, l, k, q = item
                s["stock"][l][k] += q
            s["in_transit"] = [x for x in s["in_transit"] if x[0] != d]
            for f in P.flooded:
                if d == (rnd - 1) * days_per_round + 1 and f in s["stock"]:
                    lost = sum(s["stock"][f][k] * s["avg_cost"][k] for k in keys)
                    s["profit"] -= lost
                    for k in keys:
                        s["stock"][f][k] = 0
            for l in locs:
                for k in keys:
                    rows["Inventory"].append({**when(d), "COMPANY_CODE": t * 2, "STORAGE_LOCATION": l,
                                              "MATERIAL_NUMBER": f"{t*2}-{k}", "MATERIAL_DESCRIPTION": prod[k]["name"],
                                              "INVENTORY_OPENING_BALANCE": int(s["stock"][l][k])})

        # ---------------------------------------------------------------- transfers (arrive tomorrow)
        for t in teams:
            s, p = st[t], pol[t]
            if (d - 1) % p.transfer_interval:
                continue
            for k in keys:
                want = {}
                for r in REGIONS:
                    pending = sum(x[3] for x in s["in_transit"] if x[1] == loc_of[r] and x[2] == k)
                    target = s["demand_est"][(r, k)] * p.pull_days
                    want[r] = max(0, int(round(target - s["stock"][loc_of[r]][k] - pending)))
                need = sum(want.values())
                have = s["stock"][CENTRAL][k]
                ratio = min(1.0, have / need) if need else 0.0
                for r, q in want.items():
                    q = int(q * ratio)
                    if q > 0:
                        s["stock"][CENTRAL][k] -= q
                        s["in_transit"].append((d + 1, loc_of[r], k, q))
                        rows["Stock_Transfers"].append({**when(d), "COMPANY_CODE": t * 2, "MATERIAL_NUMBER": f"{t*2}-{k}",
                                                        "MATERIAL_DESCRIPTION": prod[k]["name"],
                                                        "STORAGE_LOCATION": loc_of[r], "QUANTITY": q})
            trucks = {x[1] for x in s["in_transit"] if x[0] == d + 1}
            s["fees_transfer"] = len(trucks) * P.transfer_fee
            s["kg_transfer"] = len(trucks) * P.transfer_kg

        # ---------------------------------------------------------------- customers
        # carbon footprint per unit sold over the last 5 days (lower = slightly preferred, guide p.20)
        foot = {}
        for t in teams:   # product carbon (supplier) + operating carbon per unit sold, smoothed and capped
            kg5, u5 = sum(st[t]["kg_window"][-5:]), sum(st[t]["units_window"][-5:])
            prod_kg = float(np.mean([P.unit_kg[pol[t].vendor[k]][k] for k in keys]))
            foot[t] = min(15.0, max(0.5, prod_kg + kg5 / max(u5, 500)))
        mean_foot = float(np.mean(list(foot.values())))
        sold_today = {t: 0 for t in teams}
        by_region = {t: {} for t in teams}
        orders = {t: {"central": set(), "region": set()} for t in teams}
        for r in REGIONS:
            for k in keys:
                ref = prod[k]["initial_price"]
                util, avail = {}, {}
                for t in teams:
                    s, p = st[t], pol[t]
                    reg = s["stock"][loc_of[r]][k]
                    cen = s["stock"][CENTRAL][k] if (p.central or (p.central_day1 and d == 1)) else 0
                    avail[t] = reg + cen
                    util[t] = (-7.0 * (s["price"][k] / ref - 1.0) - 0.15 * (foot[t] - mean_foot)
                               + rng.normal(0, 0.05))
                level = np.mean([st[t]["price"][k] / ref for t in teams])
                demand = base[(r, k)] * level ** -1.0 * rng.lognormal(0, 0.12)
                choice = [t for t in teams if avail[t] > 0]       # no stock, no sale: customers go elsewhere
                for t in teams:
                    if avail[t] <= 0:
                        st[t]["sold_out"][k] += 1
                if not choice:
                    continue
                ex = {t: math.exp(util[t]) for t in choice}
                tot_ex = sum(ex.values())
                for t in choice:
                    s, p = st[t], pol[t]
                    want = demand * ex[t] / tot_ex
                    for store in range(1, STORES_PER_REGION + 1):
                        q = int(round(want / STORES_PER_REGION * rng.lognormal(0, 0.25)))
                        if q <= 0:
                            continue
                        so = f"{t*2}{d:03d}{r}{store}"
                        reg = s["stock"][loc_of[r]][k]
                        take = min(q, reg)
                        lines = []
                        if take > 0:
                            lines.append((loc_of[r], take))
                        rest = q - take
                        central_ok = p.central or (p.central_day1 and d == 1)
                        if rest > 0 and central_ok and rest >= (p.min_qty if not (p.central_day1 and d == 1) else 1):
                            c = min(rest, s["stock"][CENTRAL][k])
                            if c > 0:
                                lines.append((CENTRAL, c))
                        if rest > 0 and (len(lines) == 0 or lines[-1][0] != CENTRAL):
                            s["sold_out"][k] += 1
                        for loc, qq in lines:
                            s["stock"][loc][k] -= qq
                            price = s["price"][k]
                            cost = qq * s["avg_cost"][k]
                            rows["Sales"].append({**when(d), "SALES_ORDER_NUMBER": so + ("C" if loc == CENTRAL else ""),
                                                  "COMPANY_CODE": t * 2, "AREA": AREA_CODE[r], "STORAGE_LOCATION": loc,
                                                  "DISTRIBUTION_CHANNEL": 16, "MATERIAL_NUMBER": f"{t*2}-{k}",
                                                  "MATERIAL_DESCRIPTION": prod[k]["name"], "QUANTITY": int(qq),
                                                  "NET_PRICE": price, "NET_VALUE": round(qq * price, 2),
                                                  "COST": round(cost, 2)})
                            s["recv"].append((d + 4, qq * price))
                            s["profit"] += qq * price - cost
                            sold_today[t] += qq
                            by_region[t][(r, k)] = by_region[t].get((r, k), 0) + qq
                            orders[t]["central" if loc == CENTRAL else "region"].add(so)
                            key = (when(d)["SIM_PERIOD"], k, AREA_CODE[r])
                            mq, mv = market_acc.get(key, (0, 0.0))
                            market_acc[key] = (mq + qq, mv + qq * price)

        # ---------------------------------------------------------------- end of day: costs, carbon, decisions
        for t in teams:
            s, p = st[t], pol[t]
            kg = 0.0
            fees = s.pop("fees_transfer", 0.0)
            kg_t = s.pop("kg_transfer", 0.0)
            tax_eur = carbon(t, d, "Stock transfers (main -> regions)", "Scope 1", kg_t, tax)
            kg += kg_t
            n_c, n_r = len(orders[t]["central"]), len(orders[t]["region"])
            fees += n_c * P.central_fee
            tax_eur += carbon(t, d, "Sales from main warehouse", "Scope 1", n_c * P.central_kg, tax)
            tax_eur += carbon(t, d, "Sales from regional warehouses", "Scope 3", n_r * P.region_kg, tax)
            kg += n_c * P.central_kg + n_r * P.region_kg
            tot = sum(s["stock"][l][k] for l in locs for k in keys) + sum(x[3] for x in s["in_transit"])
            over = math.ceil(max(0, tot - lg.storage_free) / 1000)
            fees += over * P.overflow_fee
            tax_eur += carbon(t, d, "Overstocking (reefers)", "Scope 1", over * P.overflow_kg, tax)
            kg += over * P.overflow_kg
            tax_eur += carbon(t, d, "Overhead - purchased energy", "Scope 2", P.energy_kg_day, tax)
            tax_eur += carbon(t, d, "Overhead - other", "Scope 3", P.other_kg_day, tax)
            kg += P.energy_kg_day + P.other_kg_day

            # demand estimate (what a sensible team would learn): blend yesterday's regional sales into the estimate
            todays = by_region[t]
            for r in REGIONS:
                for k in keys:
                    obs = todays.get((r, k), 0)
                    if s["stock"][loc_of[r]][k] > 0 or obs > s["demand_est"][(r, k)]:
                        s["demand_est"][(r, k)] = 0.6 * s["demand_est"][(r, k)] + 0.4 * obs

            # prices: our demo team explores (two groups), then everyone reacts to stock
            changed = []
            if p.explore and d in (3, 6):
                group = ["T01", "T03", "T05"] if d == 3 else ["T02", "T04", "T06"]
                for k in group:
                    s["price"][k] = round(s["price"][k] * 1.05, 2)
                    changed.append(k)
            elif p.reactive and d >= 4:
                for k in keys:
                    if d - s["last_change"][k] < 2:
                        continue
                    demand_k = sum(s["demand_est"][(r, k)] for r in REGIONS) or 1
                    stock_k = sum(s["stock"][l][k] for l in locs) + sum(x[2] for x in s["pipeline"] if x[1] == k)
                    floor = (s["avg_cost"][k] + P.unit_kg[p.vendor[k]][k] * tax) * 1.02
                    if s["sold_out"][k] >= 3:
                        new = s["price"][k] * 1.03
                    elif stock_k / demand_k > 8:
                        new = max(floor, s["price"][k] * 0.97)
                    else:
                        continue
                    if abs(new - s["price"][k]) >= 0.01:
                        s["price"][k] = round(max(new, floor), 2)
                        changed.append(k)
            for k in changed:
                s["last_change"][k] = d
                rows["Pricing_Conditions"].append({**when(d + 1 if d < D else d), "COMPANY_CODE": t * 2,
                                                   "MATERIAL_NUMBER": f"{t*2}-{k}",
                                                   "MATERIAL_DESCRIPTION": prod[k]["name"], "DISTRIBUTION_CHANNEL": 16,
                                                   "PRICE": s["price"][k]})
            s["sold_out"] = {k: 0 for k in keys}

            # purchasing: order-up-to on the PO cycle (one PO per vendor)
            if (d - 1) % p.po_cycle == 0 and d < D:
                by_vendor = {}
                for k in keys:
                    demand_k = sum(s["demand_est"][(r, k)] for r in REGIONS)
                    target = int(round(demand_k * p.cover_days))
                    position = sum(s["stock"][l][k] for l in locs) + sum(x[3] for x in s["in_transit"] if x[2] == k) \
                        + sum(x[2] for x in s["pipeline"] if x[1] == k)
                    q = max(0, target - position)
                    rows["Independent_Requirements"].append({**when(d), "COMPANY_CODE": t * 2,
                                                             "MATERIAL_NUMBER": f"{t*2}-{k}", "QUANTITY": target})
                    if q > 0:
                        by_vendor.setdefault(p.vendor[k], []).append((k, q))
                for v, lines in by_vendor.items():
                    info = S.vendors[v]
                    s["po_seq"] += 1
                    po = f"45{ord(t) - 64:02d}{s['po_seq']:04d}"
                    arrive = d + int(rng.integers(info["lead_min"], info["lead_max"] + 1))
                    fees += P.po_fee[v]
                    tax_eur += carbon(t, d, f"Goods receipt from supplier ({v})", "Scope 1", P.po_kg[v], tax)
                    kg += P.po_kg[v]
                    for k, q in lines:
                        unit = prod[k][v]
                        s["pipeline"].append((arrive, k, q, v, unit, po))
                        s["pay"].append((d + info["pay_days"], q * unit))
                        kg_u = q * P.unit_kg[v][k]
                        tax_eur += carbon(t, d, f"Products purchased ({v})", "Scope 3", kg_u, tax)
                        rr = (arrive - 1) // days_per_round + 1
                        rows["Purchase_Orders"].append({**when(d), "COMPANY_CODE": t * 2, "PURCHASING_DOCUMENT": po,
                                                        "VENDOR": v, "MATERIAL_NUMBER": f"{t*2}-{k}",
                                                        "MATERIAL_DESCRIPTION": prod[k]["name"], "QUANTITY": int(q),
                                                        "UNIT_PRICE": unit,
                                                        "STATUS": "Delivered" if arrive <= D else "Expected",
                                                        "GOODS_RECEIPT_ROUND": rr,
                                                        "GOODS_RECEIPT_STEP": (arrive - 1) % days_per_round + 1})

            # money
            s["profit"] -= fees + tax_eur
            s["cash"] -= fees + tax_eur
            for due, amt in [x for x in s["recv"] if x[0] == d]:
                s["cash"] += amt
            s["recv"] = [x for x in s["recv"] if x[0] != d]
            for due, amt in [x for x in s["pay"] if x[0] == d]:
                s["cash"] -= amt
            s["pay"] = [x for x in s["pay"] if x[0] != d]
            if s["cash"] < 0:
                interest = -s["cash"] * 0.08 / 360
                s["profit"] -= interest
                s["cash"] -= interest
            s["min_cash"] = min(s["min_cash"], s["cash"])
            s["kg_window"].append(kg)
            s["units_window"].append(sold_today[t])
            rating, risk = ("AAA+", 3.0) if s["min_cash"] >= 0 else ("AA", 4.0)
            played = d / days_per_round
            val = (s["profit"] / played * 8) / ((7.0 + risk) / 100)
            rows["Company_Valuation"].append({**when(d), "COMPANY_CODE": t * 2,
                                              "BANK_CASH_ACCOUNT": round(max(0.0, s["cash"]), 2),
                                              "ACCOUNTS_RECEIVABLE": round(sum(a for _, a in s["recv"]), 2),
                                              "BANK_LOAN": round(min(0.0, s["cash"]), 2),
                                              "ACCOUNTS_PAYABLE": round(-sum(a for _, a in s["pay"]), 2),
                                              "PROFIT": round(s["profit"], 2), "CREDIT_RATING": rating,
                                              "COMPANY_RISK_RATE_PCT": risk, "MARKET_RISK_RATE_PCT": 7.0,
                                              "COMPANY_VALUATION": round(val, 2)})

    frames = {n: pd.DataFrame(r) for n, r in rows.items()}
    frames["Market"] = pd.DataFrame([{"SIM_ROUND": (w - 1) // 2 + 1, "SIM_PERIOD": w, "MATERIAL_DESCRIPTION": prod[k]["name"],
                                      "AREA": a, "DISTRIBUTION_CHANNEL": 16, "QUANTITY": q, "NET_VALUE": round(v, 2),
                                      "AVERAGE_PRICE": round(v / q, 2) if q else 0.0}
                                     for (w, k, a), (q, v) in sorted(market_acc.items())])
    frames["Current_Suppliers_Prices"] = pd.DataFrame([{"COMPANY_CODE": t * 2, "VENDOR": v, "MATERIAL_NUMBER": f"{t*2}-{k}",
                                                        "MATERIAL_DESCRIPTION": prod[k]["name"], "PRICE": prod[k][v],
                                                        "CO2E_PER_UNIT": S.vendors[v]["unit_kg"]}
                                                       for t in teams for v in ("V04", "V08") for k in keys])
    for name, df in frames.items():
        if not df.empty:
            df["DATA_SOURCE"] = "SIMULATED"
    return SimResult(frames, teams, ours, list(dis), {k: dict(zip(REGIONS, map(float, v))) for k, v in prefs.items()})


_CARBON_TYPES = {   # simulator activity -> (TYPE, SUBTYPE, ORIGIN) as in the Simulation guide, pp. 7-10
    "Stock transfers (main -> regions)": ("Goods Movement", "Internal Transfers", "03"),
    "Sales from main warehouse": ("Goods Movement", "Deliveries", "03"),
    "Sales from regional warehouses": ("Goods Movement", "Deliveries", "03N"),
    "Overhead - purchased energy": ("Overhead", "Purchased Energy", ""),
    "Overhead - other": ("Overhead", "Other", ""),
    "Overstocking (reefers)": ("Overstock", "CO2e from additional storage", ""),
}


def to_hec_schema(frames: dict) -> dict:
    """Rename the simulator's tables and columns to the names in the ERPsim OData Simulation Service reference guide
    (revision 12, Sept 2025), so the demo files exercise the same column map as the real feed."""
    out = {}
    for name, df in frames.items():
        if df is None or df.empty:
            out[name] = df
            continue
        df = df.copy()
        if name in ("Sales", "Inventory", "Stock_Transfers", "Independent_Requirements"):
            df = df.drop(columns=["COMPANY_CODE"], errors="ignore")   # these views have PLANT / SALES_ORG instead
        if name == "Sales":
            df = df.drop(columns=["NET_PRICE"], errors="ignore")
            df.insert(df.columns.get_loc("QUANTITY") + 1, "QUANTITY_DELIVERED", df["QUANTITY"])
        if name == "Purchase_Orders":
            df = df.rename(columns={"PURCHASING_DOCUMENT": "PURCHASING_ORDER"})
        if name == "Carbon_Emissions":
            def split(a):
                if a in _CARBON_TYPES:
                    return _CARBON_TYPES[a]
                v = a[a.find("(") + 1:a.find(")")] if "(" in a else ""
                if a.startswith("Goods receipt"):
                    return ("Goods Movement", "Goods Receipt", v)
                if a.startswith("Products purchased"):
                    return ("Products Purchased", "Upstream CO2e per supplier", v)
                return ("Other", a, "")
            parts = [split(a) for a in df["ACTIVITY"]]
            df["TYPE"], df["SUBTYPE"], df["ORIGIN"] = zip(*parts)
            df["SCOPE"] = df["SCOPE"].astype(str).str.extract(r"(\d)")[0].astype(int)
            df = df.rename(columns={"CO2E_KG": "TOTAL_CO2_EMISSIONS", "SIM_ELAPSED_STEPS": "SIM_ELAPSED_STEP"})
            df = df.drop(columns=["ACTIVITY", "CARBON_TAX_EUR"], errors="ignore")
        if name == "Pricing_Conditions":   # the Simulation service only has the CURRENT list, without days
            keys = [c for c in ("MATERIAL_NUMBER", "DISTRIBUTION_CHANNEL") if c in df]
            df = df.sort_values("SIM_ELAPSED_STEPS").groupby(keys, as_index=False).tail(1)   # latest price each
            df = df.drop(columns=["SIM_ROUND", "SIM_STEP", "SIM_PERIOD", "SIM_ELAPSED_STEPS",
                                                    "COMPANY_CODE"], errors="ignore")
            name = "Current_Pricing_Conditions"
        if name == "Current_Suppliers_Prices":
            df = df.rename(columns={"VENDOR": "VENDOR_CODE", "PRICE": "NET_PRICE"})
            df = df.drop(columns=["CO2E_PER_UNIT", "COMPANY_CODE"], errors="ignore")
        out[name] = df.reset_index(drop=True)
    return out


def write_workbook(frames: dict, path: str | Path) -> Path:
    """One sheet per OData table: the format the app's replay and history read."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with pd.ExcelWriter(path, engine="openpyxl") as xl:
        for name, df in frames.items():
            if df is not None and not df.empty:
                df.to_excel(xl, sheet_name=name[:31], index=False)
    return path


if __name__ == "__main__":   # python -m copilot.simulator  -> writes sample_data/
    res = simulate()
    root = Path(__file__).resolve().parent.parent / "sample_data"
    write_workbook(to_hec_schema(res.own()), root / "demo_game_team_C.xlsx")
    write_workbook(to_hec_schema(res.frames), root / "demo_game_ALL_TEAMS_breach.xlsx")
    print("wrote", root)
