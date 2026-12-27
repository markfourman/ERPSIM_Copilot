"""BOM / recipe changes (ZCS02): what a recipe costs at today's supplier prices, and what a change saves.

Everything here is arithmetic on the game's own supplier prices (Current_Suppliers_Prices) and your recipe
(kg per box, in config.yaml or edited on the screen). It does NOT know how a recipe changes demand: change ONE
product first, then compare its sales pace for a few days before copying it to the others.
"""
from __future__ import annotations

from .config import MATERIALS
from .model import GameState

PACKAGING = {"Large Box (1kg)", "Large Bag (1kg)", "Small Box (500g)", "Small Bag (500g)"}


def recipe_cost(recipe: dict, prices: dict) -> tuple[float, list]:
    """Cost per box and the lines behind it. Missing prices are listed, not guessed."""
    lines, total, missing = [], 0.0, []
    for mat, qty in recipe.items():
        p = prices.get(mat)
        if p is None:
            missing.append(mat)
            continue
        lines.append({"material": mat, "qty_per_box": round(qty, 4), "price": round(p, 3), "cost": round(qty * p, 3)})
        total += qty * p
    return round(total, 3), lines + [{"material": f"(no price: {m})", "qty_per_box": recipe[m], "price": None, "cost": None} for m in missing]


def ingredient_weight(recipe: dict) -> float:
    return round(sum(q for m, q in recipe.items() if m not in PACKAGING), 4)


def batch_needs(recipe: dict, batch: int = 48000) -> dict:
    """Materials for one full batch (what to have on hand before CO41)."""
    return {m: round(q * batch) for m, q in recipe.items()}


def analyse(st: GameState, name: str, new_recipe: dict | None = None, prices: dict | None = None) -> dict:
    """Current recipe vs a proposed one: cost per box, saving per box, per 48,000 batch, per day at today's pace."""
    prices = prices or st.supplier_prices()
    cur = dict(st.s.recipe(name))
    new = dict(new_recipe) if new_recipe else cur
    c_cost, c_lines = recipe_cost(cur, prices)
    n_cost, n_lines = recipe_cost(new, prices)
    sold_day = st.sold(name, 3) / max(1, min(3, st.day)) if st.day else 0
    per_box = round(c_cost - n_cost, 3)
    return {"product": name, "code": st.code(name), "have_prices": bool(prices),
            "current": {"cost_per_box": c_cost, "weight_kg": ingredient_weight(cur), "lines": c_lines},
            "proposed": {"cost_per_box": n_cost, "weight_kg": ingredient_weight(new), "lines": n_lines},
            "saving_per_box": per_box, "saving_per_batch": round(per_box * st.r.batch),
            "saving_per_day_at_current_pace": round(per_box * sold_day), "sold_per_day": round(sold_day),
            "price_got": st.price_got(name), "margin_now": round(st.price_got(name) - c_cost, 2) if st.price_got(name) else None,
            "margin_new": round(st.price_got(name) - n_cost, 2) if st.price_got(name) else None,
            "zcs02_rows": [(m, q) for m, q in new.items()]}


def swap_ideas(st: GameState, name: str, step: float = 0.02, prices: dict | None = None) -> list[dict]:
    """Simple what-ifs: move `step` kg per box from one ingredient to another, cheapest-gain first.
    Only ingredient swaps (packaging stays). Total weight is unchanged."""
    prices = prices or st.supplier_prices()
    cur = dict(st.s.recipe(name))
    ing = [m for m in cur if m not in PACKAGING and m in prices]
    out = []
    for a in ing:
        for b in ing:
            if a == b or cur[a] < step:
                continue
            gain = step * (prices[a] - prices[b])
            if gain > 0.0005:
                new = dict(cur)
                new[a] = round(cur[a] - step, 4)
                new[b] = round(cur.get(b, 0) + step, 4)
                out.append({"move": f"{step:g} kg {a} → {b}", "saving_per_box": round(gain, 4),
                            "saving_per_batch": round(gain * st.r.batch), "recipe": new})
    return sorted(out, key=lambda d: -d["saving_per_box"])[:6]


def overview(st: GameState, prices: dict | None = None) -> list[dict]:
    """One row per active product: recipe cost, price we get, margin."""
    rows = []
    prices = prices or st.supplier_prices()
    for name in st.active_products():
        if prices:
            cost, _ = recipe_cost(st.s.recipe(name), prices)
            src = "supplier prices"
        else:
            cost, src = st.s.cost(name), "config.yaml (no supplier prices yet)"
        price = st.price_got(name) or st.price_last(name)
        rows.append({"product": name, "code": st.code(name), "cost_per_box": round(cost, 3),
                     "price": price or None, "margin": round(price - cost, 2) if price else None, "cost_source": src})
    return rows


from . import engine  # noqa: E402



def recipe_costs(st: GameState) -> dict:
    return engine._py({"products": overview(st), "swap_ideas": {o["product"]: swap_ideas(st, o["product"])[:2] for o in overview(st)}})


engine.TOOLS["recipe_costs"] = (recipe_costs, "Recipe cost per box at the game's supplier prices and margin per active product (BOM, ZCS02).")


def all_recipes_table(settings) -> "pd.DataFrame":
    """One row per product (all 12), one column per material: the planned recipe (config.yaml > game BOM > default)."""
    import pandas as pd
    from .config import DEFAULT_PRODUCTS
    rows = []
    for p in DEFAULT_PRODUCTS:
        rec = settings.planned_recipe(p["name"])
        rows.append({"code": p["code"], "product": p["name"], **{m: float(rec.get(m, 0.0)) for m in MATERIALS}})
    return pd.DataFrame(rows)


def table_to_recipes(df) -> dict:
    """Edited table -> {product: {material: qty}} (zeros dropped)."""
    out = {}
    for r in df.to_dict("records"):
        out[r["product"]] = {m: round(float(r.get(m) or 0), 4) for m in MATERIALS if float(r.get(m) or 0) > 0}
    return out


def check_recipe(name: str, rec: dict) -> list[str]:
    """Plain warnings: wrong pack size, ingredient weight not matching the box."""
    big = name.startswith("1kg")
    want = 1.0 if big else 0.5
    w = ingredient_weight(rec)
    msg = []
    if abs(w - want) > 0.001:
        msg.append(f"ingredients add to {w:g} kg, the box holds {want:g} kg")
    packs = {"Large Box (1kg)", "Large Bag (1kg)"} if big else {"Small Box (500g)", "Small Bag (500g)"}
    if any(rec.get(p, 0) != 1 for p in packs) or any(rec.get(p, 0) for p in PACKAGING - packs):
        msg.append("packaging should be 1 box + 1 bag of the right size")
    return msg


def save_recipes(config_path, recipes: dict) -> None:
    """Write the recipes into config.yaml (products: recipe:), keeping everything else."""
    import yaml
    from pathlib import Path
    path = Path(config_path)
    cfg = yaml.safe_load(path.read_text(encoding="utf-8")) if path.exists() else {}
    cfg = cfg or {}
    prods = cfg.setdefault("products", [])
    by = {p.get("name"): p for p in prods}
    for name, rec in recipes.items():
        if name not in by:
            by[name] = {"name": name}
            prods.append(by[name])
        by[name]["recipe"] = rec
    path.write_text(yaml.safe_dump(cfg, sort_keys=False, allow_unicode=True), encoding="utf-8")


# ZCS02 lists the components in this order (packaging first, bag before box). Only the Quantity column is typed,
# so the copy box holds quantities only, one per line, in this order: click the first Quantity cell and paste.
ZCS02_ORDER = ["Large Bag (1kg)", "Large Box (1kg)", "Small Bag (500g)", "Small Box (500g)",
               "Oats", "Wheat", "Nuts", "Blueberries", "Strawberries", "Raisins"]


def zcs02(rec: dict) -> tuple[str, str]:
    """(quantities to paste, the component order as a caption) for one recipe, in ZCS02's row order."""
    rows = [m for m in ZCS02_ORDER if m in rec] + [m for m in rec if m not in ZCS02_ORDER]
    qty = "\n".join(f"{rec[m]:.3f}" if m not in PACKAGING else f"{rec[m]:g}" for m in rows)
    return qty, " · ".join(rows)
