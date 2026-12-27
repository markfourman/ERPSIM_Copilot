"""Day 1, before the feed has a finished day: what to type, in order, with numbers to copy.

The feed shows a game day only once it is over, so day 1 runs on the strategy you pick and this game's own
conditions when the feed already has them (Current_Game_Rules, Current_Suppliers_Prices, BOM_Changes), else the 2026
reference values. Order matters: setup reduction and recipes BEFORE the first MRP run and the first conversion.
"""
from __future__ import annotations

import math

from . import strategy
from .config import MATERIALS
from .model import GameState

INGREDIENTS = MATERIALS[:6]
PACKAGING = MATERIALS[6:]
SETUP_OPTIONS = {
    250000: "€250k setup reduction on day 1 (recommended: 8 h → 5 h per product change)",
    0: "No setup investment",
    500000: "€500k (two steps; Team Z did this; the second step's gain is not measured yet)",
}


def setup_value(settings, changes: int, margin: float, choice: int) -> dict:
    """Is ZFB50 setup reduction worth it? Hours saved x boxes per hour x margin, in profit and score."""
    r = settings.rules
    saved_h = {0: 0.0, 250000: 3.0, 500000: 4.0}.get(choice, 3.0)
    boxes = changes * saved_h * r.capacity / 24
    profit = boxes * margin
    return {"hours_saved_per_change": saved_h, "changes_expected": changes, "extra_boxes": round(boxes),
            "extra_profit": round(profit), "score_gain": round(profit * 30), "score_cost": round(choice / 0.10),
            "worth_it": choice == 0 or profit * 30 > choice / 0.10}


def day_one_plan(settings, st: GameState | None = None, setup_choice: int = 250000, batches_total: int | None = None) -> dict:
    s = settings
    r = s.rules
    st = st or GameState({}, s)
    prices = st.supplier_prices()
    sources = {src for _, src in st.price_sources().values()}
    mix = strategy.core_mix(s)
    total = batches_total or max(len(mix), round(r.day1_batches * r.capacity / 24000))
    batches = strategy.split_batches(mix, total)
    rows, need = [], {m: 0.0 for m in MATERIALS}
    for name, n in sorted(batches.items(), key=lambda kv: -kv[1]):
        rec = s.planned_recipe(name)
        boxes = n * r.batch
        cost = round(sum(q * prices.get(m, 0) for m, q in rec.items()), 2)
        for m, q in rec.items():
            need[m] = need.get(m, 0) + q * boxes
        op = strategy.opening_prices(s, name)
        rows.append({"product": name, "code": st.code(name), "batches": n, "boxes": boxes,
                     "md61": int(boxes), "cost_per_box": cost, "prices": op,
                     "margin_dc12": round(op.get(12, 0) - cost, 2), "recipe": rec, "recipe_from": s.planned_source(name)})
    kg = sum(need[m] for m in INGREDIENTS)
    days_of_work = total * r.batch / r.capacity
    # ingredients land within the lead time; the factory then uses about capacity x avg kg per box per day
    kg_per_day = kg / days_of_work if days_of_work else 0
    over_kg = max(0.0, kg - r.storage_free_raw)
    days_over = over_kg / kg_per_day if kg_per_day else 0
    extra_cost = math.ceil(over_kg / r.storage_step) * r.storage_cost_raw * max(1, round(days_over)) if over_kg else 0
    seq, day_, prev = [], 3.0, None
    for x in rows:
        for b in range(x["batches"]):
            if prev and prev != x["product"]:
                day_ += r.setup_hours / 24
            seq.append({"order": len(seq) + 1, "product": x["product"], "code": x["code"], "qty": r.batch,
                        "starts_about_day": round(day_, 1)})
            day_ += r.batch / r.capacity
            prev = x["product"]
    changes_game = max(len(rows), round(len(rows) * r.total_days / max(1, days_of_work)))
    avg_margin = sum(x["margin_dc12"] * x["batches"] for x in rows) / max(1, total)
    sv = setup_value(s, changes_game, avg_margin, setup_choice)
    spend = sum(need[m] * prices.get(m, 0) for m in MATERIALS)
    reserves = [p["name"] for p in s.products if p.get("plan") == "reserve"]
    steps = [
        ("Setup reduction", "ZFB50", (f"Invest €{setup_choice:,.0f} in setup time reduction before the first CO41. "
                                      f"It saves ≈ {sv['hours_saved_per_change']:g} h per product change × ≈ {changes_game} "
                                      f"changes ≈ {sv['extra_boxes']:,} more boxes (≈ €{sv['extra_profit']:,} profit, "
                                      f"≈ €{sv['score_gain'] / 1e6:,.1f}M of score vs ≈ €{sv['score_cost'] / 1e6:,.1f}M cost).")
         if setup_choice else "No setup investment chosen: every product change costs the full setup time."),
        ("Recipes", "ZCS02", "Enter the recipes below for every product you will make, BEFORE running MRP "
                             "(MRP orders ingredients from the recipe). Check what ZCS02 allows."),
        ("Prices", "VK32", "Type the opening prices below for every product you will make"
                           + (f" and the reserves ({', '.join(reserves)})" if reserves else "")
                           + ", every channel. A product left at the default list price sells far too cheap."),
        ("Forecast", "MD61", f"Type the MD61 numbers below: {total} whole batches of {r.batch:,} "
                             f"(≈ {days_of_work:.0f} days of work at {r.capacity:,}/day). Never a part batch."),
        ("Run MRP and buy", "MD01 → ME59N", f"Run MRP, then ME59N, which converts every requisition at once (it can't pick). It should come to about "
                                            f"{kg:,.0f} kg of ingredients and €{spend:,.0f} in all (check box below)."),
        ("Convert in this order", "CO41", "When the materials arrive (lead time 1–5 days), convert the planned orders "
                                          "in the order below: same product back to back, one product change at a time."),
        ("Days 2–5", "", "Watch each product's sales pace (Overview). Price advice starts on day 3. First forecast "
                         "checkpoint: day 6 (use the Demand plan card: its MD61 numbers already allow for sales and stock)."),
    ]
    return {"strategy": s.strategy, "batches_total": total, "days_of_work": round(days_of_work, 1), "products": rows,
            "materials": {m: round(v) for m, v in need.items() if v > 0}, "ingredients_kg": round(kg),
            "spend": round(spend), "storage_over_kg": round(over_kg), "storage_extra_cost": round(extra_cost),
            "storage_days_over": round(days_over, 1), "sequence": seq, "setup": sv, "steps": steps,
            "prices_from": ", ".join(sorted(sources)), "reserves": reserves}
