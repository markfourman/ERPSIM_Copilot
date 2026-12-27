"""Cost and carbon arithmetic. No game data needed: works from the Job Aid numbers plus active disruptions.

All money in €. Carbon tax applies to every kg CO2e (Job Aid: "Variable carbon tax").
"""
from __future__ import annotations

import math
from dataclasses import dataclass

from .config import PRODUCT_KEYS, Settings
from .disruptions import REPORT_UNLOCK_EUR, Params


@dataclass
class Volumes:
    """Typical flow sizes, used to spread per-PO, per-truck and per-order costs over units."""
    units_per_po: float = 4000.0           # all products on one PO (one vendor)
    units_per_truck: float = 400.0         # one transfer to one region
    units_per_order: float = 25.0          # one sales order (regional)


def unit_cost(settings: Settings, p: Params, key: str, vendor: str) -> dict:
    price = float(settings.product(key)[vendor])
    kg = float(p.unit_kg[vendor][key])
    return {"vendor": vendor, "price": price, "kg": kg, "carbon_eur": kg * p.tax, "all_in": price + kg * p.tax}


def po_cost(p: Params, vendor: str) -> float:
    """One PO: the delivery fee plus the carbon tax on the delivery trip."""
    return p.po_fee[vendor] + p.po_kg[vendor] * p.tax


def vendor_table(settings: Settings, p: Params) -> list[dict]:
    """Per product: all-in cost per unit at each vendor (price + carbon tax) and the break-even tax."""
    rows = []
    for key in PRODUCT_KEYS:
        a, b = unit_cost(settings, p, key, "V04"), unit_cost(settings, p, key, "V08")
        gap_price = b["price"] - a["price"]          # V08 dearer by this much
        gap_kg = a["kg"] - b["kg"]                   # V04 dirtier by this much
        be = gap_price / gap_kg if gap_kg > 0 else None
        cheaper = "V04" if a["all_in"] <= b["all_in"] else "V08"
        rows.append({"product": key, "name": settings.product(key)["name"],
                     "V04_price": a["price"], "V04_kg": a["kg"], "V04_all_in": round(a["all_in"], 3),
                     "V08_price": b["price"], "V08_kg": b["kg"], "V08_all_in": round(b["all_in"], 3),
                     "cheaper_per_unit": cheaper, "saving_per_unit": round(abs(a["all_in"] - b["all_in"]), 3),
                     "break_even_tax": round(be, 3) if be is not None else None})
    return rows


def cycle_cost(settings: Settings, p: Params, units: dict, choice: dict) -> float:
    """Cost of one PO cycle: goods + their carbon tax + one PO per vendor used."""
    total, used = 0.0, set()
    for key, q in units.items():
        if q <= 0:
            continue
        v = choice[key]
        total += q * unit_cost(settings, p, key, v)["all_in"]
        used.add(v)
    return total + sum(po_cost(p, v) for v in used)


def supplier_plan(settings: Settings, p: Params, units: dict) -> dict:
    """Compare all-V04, all-V08 and the best split for one PO cycle of `units` (product -> units)."""
    units = {k: max(0.0, float(units.get(k, 0))) for k in PRODUCT_KEYS}
    all4 = {k: "V04" for k in PRODUCT_KEYS}
    all8 = {k: "V08" for k in PRODUCT_KEYS}
    split = {r["product"]: r["cheaper_per_unit"] for r in vendor_table(settings, p)}
    options = {"all V04": all4, "all V08": all8, "split (cheapest per product)": split}
    costs = {name: cycle_cost(settings, p, units, ch) for name, ch in options.items()}
    best = min(costs, key=costs.get)
    if best.startswith("split") and len({v for k, v in split.items() if units[k] > 0}) == 1:
        best = "all " + next(v for k, v in split.items() if units[k] > 0)
    return {"units": units, "costs": {k: round(v, 2) for k, v in costs.items()}, "best": best,
            "choice": options[best] if best in options else split,
            "saving_vs_all_V04": round(costs["all V04"] - min(costs.values()), 2),
            "note": "Each vendor used means one more PO fee and delivery trip; ME59N makes one PO per vendor."}


def true_cost(settings: Settings, p: Params, key: str, vendor: str, vol: Volumes) -> dict:
    """What one unit really costs us when sold from a regional warehouse."""
    u = unit_cost(settings, p, key, vendor)
    po_share = po_cost(p, vendor) / max(1.0, vol.units_per_po)
    truck_share = (p.transfer_fee + p.transfer_kg * p.tax) / max(1.0, vol.units_per_truck)
    order_share = p.region_kg * p.tax / max(1.0, vol.units_per_order)
    total = u["all_in"] + po_share + truck_share + order_share
    floor = total * (1 + settings.rules.floor_margin)
    return {"product": key, "vendor": vendor, "purchase": u["price"], "product_carbon": round(u["carbon_eur"], 3),
            "po_share": round(po_share, 3), "truck_share": round(truck_share, 3), "order_share": round(order_share, 3),
            "true_cost": round(total, 2), "floor": round(floor, 2)}


def central_order_cost(p: Params) -> float:
    return p.central_fee + p.central_kg * p.tax


def central_break_even_units(p: Params, margin_per_unit: float) -> float | None:
    """A central-warehouse order only pays when its margin covers the €350 + carbon of the delivery."""
    if margin_per_unit <= 0:
        return None
    return central_order_cost(p) / margin_per_unit


def storage_cost(p: Params, total_units: float, free: int) -> tuple[float, float]:
    """(€/day, kg/day) for stock above the free space; billed per started 1,000 units."""
    containers = math.ceil(max(0.0, total_units - free) / 1000)
    return containers * p.overflow_fee, containers * p.overflow_kg


def valuation_multiplier(settings: Settings, risk_pct: float = 3.0, market_pct: float = 7.0) -> float:
    """€ of final valuation per € of profit: (profit / rounds x 8) / (market + company risk)."""
    return 8.0 / max(1, settings.rules.rounds) / ((market_pct + risk_pct) / 100.0)


def report_unlock_value(risk_pct: float = 3.0, market_pct: float = 7.0) -> float:
    """HEC's 2024 FAQ formula counts report (ZITM) costs once, not per round: cost / (market + company risk)."""
    return REPORT_UNLOCK_EUR / ((market_pct + risk_pct) / 100.0)
