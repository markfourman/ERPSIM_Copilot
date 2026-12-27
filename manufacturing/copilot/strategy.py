"""Strategy picker: which products to make, in what mix, and how to open prices.

A strategy only sets the PLAN (which products are core, the share of batches, opening prices). Everything else
(prices day to day, batches, materials) still follows the live data. Recipes stay in config.yaml (your private
plan) or the game's BOM. Pick one in the sidebar; the choice is remembered in history/ui_prefs.json.
"""
from __future__ import annotations

import copy
import math

from .config import DEFAULT_PRODUCTS, channels_for

MIX, NUT, BLUE, BLUE5 = "1kg Mixed Fruit Muesli", "1kg Nut Muesli", "1kg Blueberry Muesli", "500g Blueberry Muesli"
RAISIN, STRAW, MIX5 = "1kg Raisin Muesli", "1kg Strawberry Muesli", "500g Mixed Fruit Muesli"

STRATEGIES = {
    "core4": {
        "label": "Core four (recommended): Mixed, Nut, Blueberry 1kg + Blueberry 500g, batches 3/2/2/1",
        "why": "Our best results (€248M on Nov 4 evening, €220M Nov 4, €216M Oct 29). Four products keep setups low; "
               "Mixed carries the volume.",
        "mix": {MIX: 3, NUT: 2, BLUE: 2, BLUE5: 1}, "reserve": [STRAW, RAISIN, MIX5]},
    "focus3": {
        "label": "Focus three (1kg only): Mixed, Nut, Blueberry, batches 2/1/1",
        "why": "Fewest product changes, so the highest factory use (winners ran 94–98%). Sells only to DC10 and DC12.",
        "mix": {MIX: 2, NUT: 1, BLUE: 1}, "reserve": [BLUE5, RAISIN]},
    "wide5": {
        "label": "Wide five (crowded market): core four + 1kg Raisin, batches 3/2/2/1/1",
        "why": "For a big field (10+ teams, €5M+ a week): a fifth, cheap-to-make product spreads the undercutting risk. "
               "Five is the most; more products means more setups and stock-outs (the championship ran 8).",
        "mix": {MIX: 3, NUT: 2, BLUE: 2, BLUE5: 1, RAISIN: 1}, "reserve": [STRAW, MIX5]},
    "market": {
        "label": "Follow the market (auto from week 1): the 4 products with the best margin at rivals' prices",
        "why": "Reads the Market table every week: margin at rivals' price × boxes the market buys per team. "
               "Before week 1 it uses the Core four.",
        "mix": {MIX: 3, NUT: 2, BLUE: 2, BLUE5: 1}, "reserve": []},
}
CONFIG = "config"


def options(settings) -> dict:
    """Picker options. 'Your config.yaml plan' appears when config.yaml names core products."""
    out = {}
    if any(p.get("plan") == "core" and p.get("_from_config") for p in settings.products):
        out[CONFIG] = "Your config.yaml plan (your team's own products, mix and recipes)"
    out.update({k: v["label"] for k, v in STRATEGIES.items()})
    return out


def default_key(settings) -> str:
    opts = options(settings)
    if settings.strategy in opts:
        return settings.strategy
    return CONFIG if CONFIG in opts else "core4"


def market_pick(st, n: int = 4) -> list[dict]:
    """Rank products by (rivals' price − our cost) × boxes the market buys per team, last full week."""
    rows = []
    wk = st.market_week()
    if not wk:
        return rows
    m = st.f.get("Market")
    if m is None or m.empty:
        return rows
    teams = max(1, int(st.s.teams_active or 1))
    week = m[m.SIM_PERIOD == wk]
    for name, g in week.groupby("MATERIAL_DESCRIPTION"):
        q = float(g.QUANTITY.sum())
        if q <= 0:
            continue
        price = float(g.NET_VALUE.sum() / q)
        rq, rp = st.rivals(name, wk)
        cost = st.cost(name)[0]
        per_team = q / teams / 5
        rows.append({"product": name, "market_boxes_per_day": round(q / 5), "avg_price": round(price, 2),
                     "rivals_price": rp or round(price, 2), "cost_per_box": cost,
                     "margin_at_rivals_price": round((rp or price) - cost, 2),
                     "score_eur_per_day": round(((rp or price) - cost) * per_team)})
    rows.sort(key=lambda r: -r["score_eur_per_day"])
    for i, r in enumerate(rows):
        r["pick"] = i < n and r["margin_at_rivals_price"] > 0
    return rows


def apply(settings, key: str, st=None):
    """A copy of the settings with the strategy's plan in (core products and their mix)."""
    s = copy.deepcopy(settings)
    if key == CONFIG or key not in STRATEGIES:
        return s
    plan = STRATEGIES[key]
    mix = dict(plan["mix"])
    if key == "market" and st is not None:
        picks = [r for r in market_pick(st) if r["pick"]]
        if picks:
            mix = {r["product"]: w for r, w in zip(picks, (3, 2, 2, 1))}
    names = {p["name"] for p in s.products}
    for name in mix:
        if name not in names:
            base = next((dict(p) for p in DEFAULT_PRODUCTS if p["name"] == name), {"name": name, "code": "?", "list_price": 4.5})
            s.products.append(base)
    for p in s.products:
        if p["name"] in mix:
            p["plan"], p["mix"] = "core", mix[p["name"]]
        elif p["name"] in plan.get("reserve", []):
            p["plan"], p["mix"] = "reserve", ""
        else:
            p["plan"], p["mix"] = ("never" if p.get("plan") in ("core", "reserve") else p.get("plan", "")), ""
    s.strategy = key
    return s


def core_mix(settings) -> dict:
    """Core products -> share of batches (normalised to 1)."""
    raw = {p["name"]: float(p.get("mix") or 1) for p in settings.products if p.get("plan") == "core"}
    tot = sum(raw.values()) or 1.0
    return {k: v / tot for k, v in raw.items()}


def split_batches(mix: dict, total: int) -> dict:
    """Whole batches per product, largest remainder, at least one each."""
    if not mix:
        return {}
    total = max(total, len(mix))
    exact = {k: v * total for k, v in mix.items()}
    out = {k: max(1, math.floor(v)) for k, v in exact.items()}
    while sum(out.values()) < total:
        k = max(exact, key=lambda k: exact[k] - out[k])
        out[k] += 1
    while sum(out.values()) > total:
        k = max((k for k in out if out[k] > 1), key=lambda k: out[k] - exact[k])
        out[k] -= 1
    return out


def q25(x: float) -> float:
    return round(round(x * 4) / 4, 2)


def opening_prices(settings, name: str) -> dict:
    """Opening VK32 prices per channel: config.yaml open_prices, else list price x open_markup (DC10 −0.50, DC14 +0.50)."""
    p = settings.product(name)
    given = {int(k): float(v) for k, v in (p.get("open_prices") or {}).items()}
    if given:
        return {ch: given[ch] for ch in channels_for(name) if ch in given} or given
    dc12 = max(settings.floor(name), q25(p["list_price"] * settings.rules.open_markup))
    out = {12: dc12}
    if 10 in channels_for(name):
        out[10] = max(settings.floor(name), round(dc12 - 0.5, 2))
    if 14 in channels_for(name):
        out[14] = round(dc12 + 0.5, 2)
    return dict(sorted(out.items()))


# VK32 shows one screen per channel, one Amount column, products in code order:
# DC10 (hypermarkets) = 1kg F11-F16, DC12 (grocery chains) = all 12, DC14 (independent grocers) = 500g F01-F06.
VK32_ROWS = {10: ["F11", "F12", "F13", "F14", "F15", "F16"],
             12: ["F01", "F02", "F03", "F04", "F05", "F06", "F11", "F12", "F13", "F14", "F15", "F16"],
             14: ["F01", "F02", "F03", "F04", "F05", "F06"]}


def vk32_full(settings, st, new: dict | None = None) -> dict:
    """{code: {channel: price}} for all 12 products: today's price (list price if none yet), with `new` on top."""
    out = {}
    for p in DEFAULT_PRODUCTS:
        cur = st.price_list(p["name"]) if st is not None else {}
        base = {ch: cur.get(ch, p["list_price"]) for ch in channels_for(p["name"])}
        base.update({int(k): v for k, v in ((new or {}).get(p["code"]) or {}).items() if int(k) in base})
        out[p["code"]] = base
    return out


def vk32_column(full: dict, ch: int, changed: set | None = None) -> tuple[str, str]:
    """The Amount column for one channel screen: every row filled, in VK32's order."""
    rows = VK32_ROWS[ch]
    vals = [f"{full[c][ch]:.2f}" for c in rows]
    cap = " · ".join(f"{c} {v}{' ←' if changed and c in changed else ''}" for c, v in zip(rows, vals))
    return "\n".join(vals), cap
