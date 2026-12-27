"""The 8 random disruptions (ERPsim Lab, 2026, "Logistics Sustainability Game with Disruptions", slides 5-22).

One is rolled at the end of each round and the effects STACK. An active disruption is a small dict, e.g.
    {"type": "cold_spell", "round": 2, "products": ["T01", "T03"]}
    {"type": "carbon_decree", "round": 3}
    {"type": "supplier", "round": 4, "vendor": "V04"}
    {"type": "hub_gridlock", "round": 2}
    {"type": "system_glitch", "round": 3, "reports": ["inventory", "sales"]}
    {"type": "data_breach", "round": 2}
    {"type": "flash_flood", "round": 5, "warehouse": "03N"}
    {"type": "ai_innovation", "round": 2}
"round" = the first round it affects (rolled at the end of round 1 -> round 2). No round = active now.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .config import CENTRAL, PRODUCT_KEYS, PRODUCTS, REGIONS, Settings

# Deck values ("Default values" -> "New values" columns).
COLD_SPELL_KG_UNIT = 5.0          # +5 kg/unit purchased for the 2 impacted products (slide 8; Dec 1 evening: 1.2 -> 6.2)
COLD_SPELL_OVERSTOCK_KG = -300.0  # 500 kg/container -> -300 (slide 8; Dec 1 evening: 200 kg)
COLD_SPELL_ENERGY_KG = -25.0      # 100 kg/day -> -25 (slide 8; Dec 1 evening: 75 kg/day)
DECREE_TAX = 0.20                 # +€0.20/kg CO2e (slide 10; Dec 1 evening: €0.20 -> €0.40 in round 3)
DECREE_ENERGY_KG = -50.0          # 100 kg/day -> -50 (slide 10; Dec 1 evening: 25 kg/day with a Cold Spell too)
SUPPLIER_KG_UNIT = 5.0            # MEASURED Dec 1 evening: V08 0.8 -> 5.8 kg/unit on every product (the deck says +2.5)
SUPPLIER_KG_PO = 400.0            # MEASURED Dec 1 evening: V08 delivery 500 -> 900 kg (the deck says +200)
# The size differs by vendor: Dec 2 friendly, V04 hit from round 5: 1.2 -> 3.7 kg/unit (+2.5) and +200 kg per
# delivery (= the deck). Used until the first delivery after the hit shows the real size (detect.py).
SUPPLIER_BY_VENDOR = {"V04": (2.5, 200.0), "V08": (SUPPLIER_KG_UNIT, SUPPLIER_KG_PO)}


def supplier_size(vendor: str) -> tuple[float, float]:
    return SUPPLIER_BY_VENDOR.get(str(vendor or "").upper(), (SUPPLIER_KG_UNIT, SUPPLIER_KG_PO))
GRIDLOCK_CENTRAL_KG = 300.0       # 300 kg/order -> +300 (slide 14; Dec 1 evening: 600 kg)
GRIDLOCK_TRANSFER_KG = 100.0      # 50 kg/transfer -> +100 (slide 14; Dec 1 evening: 150 kg)
GRIDLOCK_PO_KG = 100.0            # +100 kg/order (slide 14; Dec 1 evening: V04 200, V08 500 kg)
# The co-pilot also reads the real values from the feed (detect.py) and uses those whenever it has seen them.
REPORT_UNLOCK_EUR = 5000.0        # per report via ZITM (slide 16)

COLD_SPELL_PAIRS = {1: ["T01", "T02"], 2: ["T01", "T03"], 3: ["T01", "T05"], 4: ["T02", "T03"], 5: ["T02", "T05"],
                    6: ["T03", "T05"]}
GLITCH_EVENTS = {1: ["inventory"], 2: ["sales"], 3: ["procurement"], 4: ["inventory", "sales"],
                 5: ["inventory", "procurement"], 6: ["sales", "procurement"]}
GLITCH_REPORTS = {"inventory": "ZMB52 + SSB Stock Transfers", "sales": "ZVA05, ZVC2 + SSB Sales Orders",
                  "procurement": "ZME2N + SSB Purchase Orders"}
FLOOD_EVENTS = {1: CENTRAL, 2: "03N", 3: "03S", 4: "03W"}

CATALOG = {
    "cold_spell": {
        "name": "Cold Spell", "slide": 8,
        "changes": "+5 kg CO2e per unit bought for 2 of Milk/Cream/Yoghurt/Butter (any supplier). Overstock carbon "
                   "500 -> 200 kg per 1,000 units per day. Energy carbon 100 -> 75 kg/day.",
        "first_moves": ["The co-pilot spots which 2 products from the next delivery (or type them in the sidebar).",
                        "Raise those 2 prices by about 5 kg x the tax (the co-pilot shows the exact €). That's the "
                        "carbon of the NEXT units you buy; stock already on the shelf has paid its carbon.",
                        "Keep them stocked: Milk and Yoghurt still earned ~€3-5 a unit after carbon on Dec 1 and sell "
                        "the most units. Cut the order only if they sit unsold.",
                        "Overstock is now cheaper in carbon: a slightly bigger order to save a PO can pay off."],
        "watch": "Profit per day on the 2 products. Cheese and Ice Cream are never hit.",
    },
    "carbon_decree": {
        "name": "Carbon Decree", "slide": 10,
        "changes": "Carbon tax +€0.20/kg on top of the round's tax. Energy carbon 100 -> 50 kg/day.",
        "first_moves": ["The co-pilot reads the new tax from the round's first bill (or from energy before it): every "
                        "target rises ~€0.50 (about 2.4 kg of carbon per unit sold).",
                        "Keep trucks every 2 days: each costs only 50 kg x €0.20 = €10 more, and empty shelves cost "
                        "far more (game 5: most lost sales were empty regions).",
                        "Raise the main-warehouse Min Qty (~150): each 03 order now carries +€60 of tax.",
                        "If a Supplier Disruption hit V04 too, recheck V04 vs V08 (Buying tab)."],
        "watch": "Carbon tax per day; floors rise for every product.",
    },
    "supplier": {
        "name": "Supplier Disruption", "slide": 12,
        "changes": "The hit supplier, every product: V04 +2.5 kg CO2e per unit and +200 kg per delivery (measured "
                   "Dec 2); V08 +5 kg and +400 kg (measured Dec 1). The app reads the real size from the first "
                   "delivery after the hit.",
        "first_moves": ["If V08 was hit and you buy from V04: nothing to change.",
                        "A PO from the hit supplier that lands after the roll pays the NEW carbon (Dec 1 evening: a "
                        "day-30 V08 PO landed day 31 and cost Team A €4,160 extra). It's sunk: don't raise prices to "
                        "'win it back', price the stock to sell.",
                        "If V04 was hit: open the supplier table. Milk/Yoghurt only move to V08 when the tax is high "
                        "enough (shown live) AND the saving beats one extra PO.",
                        "Never split suppliers just for one small product: two POs = two fees. Go by the verdict "
                        "line, not the 'cheaper per unit' column (Dec 2: moving Milk/Yoghurt to V08 cost ~€1,350)."],
        "watch": "Break-even tax per product (supplier table).",
    },
    "hub_gridlock": {
        "name": "Hub Gridlock", "slide": 14,
        "changes": "Central-warehouse sales 300 -> 600 kg per order. Transfers 50 -> 150 kg. POs +100 kg.",
        "first_moves": ["Main-warehouse sales Min Qty ~250, or OFF (each 03 order now 600 kg).",
                        "Keep 2-day trucks while they carry 100+ units; otherwise every 3 days with higher targets.",
                        "POs: +100 kg each; the auto PO cycle already keeps them large."],
        "watch": "Regional stock-outs while trucks are less frequent.",
    },
    "system_glitch": {
        "name": "System Glitch", "slide": 16,
        "changes": "Some reports locked (ZMB52 / ZVA05 + ZVC2 / ZME2N and matching Fiori tiles). €5,000 each to unlock.",
        "first_moves": ["Don't buy a report yet: first check that OData (this app and the Excel workbook) still shows "
                        "that data. If it does, there's no need to pay.",
                        "Tell the team which report is gone and where to read the same numbers here."],
        "watch": "One €5,000 report = about €50,000 of valuation at a AAA+ rating.",
    },
    "data_breach": {
        "name": "Data Breach", "slide": 18,
        "changes": "OData now returns ALL teams' data (and they see ours).",
        "first_moves": ["Refresh OData now. Open the Competitors tab / the Data Breach workbook.",
                        "Read competitor prices: where is the ceiling? Who sells below cost?",
                        "Look for regions/products where rivals are out of stock: raise price there and keep stocked.",
                        "Check that our own dashboards still filter to our team (our material codes, e.g. CC-T01 for team C)."],
        "watch": "Rivals can copy us too: they see our prices and suppliers.",
    },
    "flash_flood": {
        "name": "Flash Flood", "slide": 20,
        "changes": "All inventory in one warehouse (03, 03N, 03S or 03W) is lost.",
        "first_moves": ["Type which warehouse flooded.",
                        "Regional flood: the pull plan refills it from 03 on the next truck: check 03 has enough.",
                        "Central (03) flood: place a PO right away (V04 is faster), regions keep selling meanwhile.",
                        "Raise prices slightly on products that will run out before the new stock lands."],
        "watch": "Lean stock limits the damage: the loss is valued at cost.",
    },
    "ai_innovation": {
        "name": "AI Innovation", "slide": 22,
        "changes": "ZRPA (AI forecasting) becomes available instead of typing MD61 by hand.",
        "first_moves": ["Form your own forecast first (Buying tab), then compare with ZRPA.",
                        "Use ZRPA only where it agrees within ~15% or has a clear reason; log what you did."],
        "watch": "ZRPA learns from many games, not ours. Our own data wins once we have 2-3 rounds.",
    },
}


@dataclass
class Params:
    """Cost and carbon parameters in force for one round, after every active disruption."""
    round: int
    tax: float
    unit_kg: dict = field(default_factory=dict)      # vendor -> product -> kg CO2e per unit bought
    po_kg: dict = field(default_factory=dict)        # vendor -> kg per PO
    po_fee: dict = field(default_factory=dict)       # vendor -> € per PO
    transfer_kg: float = 50.0
    transfer_fee: float = 100.0
    central_kg: float = 300.0
    central_fee: float = 350.0
    region_kg: float = 75.0
    overflow_kg: float = 500.0
    overflow_fee: float = 300.0
    energy_kg_day: float = 100.0
    other_kg_day: float = 100.0
    locked_reports: list = field(default_factory=list)
    breach: bool = False
    flooded: list = field(default_factory=list)
    ai_tool: bool = False
    counts: dict = field(default_factory=dict)


def in_force(entry: dict, round_no: int) -> bool:
    r = entry.get("round")
    return r in (None, "", 0) or int(r) <= int(round_no)


def active_list(settings: Settings, round_no: int, extra: list | None = None) -> list:
    return [d for d in list(settings.disruptions) + list(extra or []) if d and in_force(d, round_no)]


def effective(settings: Settings, round_no: int, extra: list | None = None) -> Params:
    """Stack every active disruption onto the Job Aid values."""
    act = active_list(settings, round_no, extra)
    n = lambda t: sum(1 for d in act if d.get("type") == t)
    lg = settings.logistics
    p = Params(round=round_no, tax=settings.base_tax(round_no) + DECREE_TAX * n("carbon_decree"))
    # an entry found in the feed carries the measured size (detect.py); a typed one uses the constants above
    cold = [(k, float(d.get("kg_unit") or COLD_SPELL_KG_UNIT)) for d in act if d.get("type") == "cold_spell"
            for k in (d.get("products") or [])]
    for v, info in settings.vendors.items():
        hit = [d for d in act if d.get("type") == "supplier" and str(d.get("vendor", "")).upper() == v]
        kg_u = sum(float(d.get("kg_unit") or supplier_size(v)[0]) for d in hit)
        kg_po = sum(float(d.get("kg_po") or supplier_size(v)[1]) for d in hit)
        p.unit_kg[v] = {k: info["unit_kg"] + kg_u + sum(x for kk, x in cold if kk == k) for k in PRODUCT_KEYS}
        p.po_kg[v] = info["po_kg"] + kg_po + GRIDLOCK_PO_KG * n("hub_gridlock")
        p.po_fee[v] = info["po_fee"]
    p.transfer_kg = lg.transfer_kg + GRIDLOCK_TRANSFER_KG * n("hub_gridlock")
    p.transfer_fee = lg.transfer_fee
    p.central_kg = lg.central_kg + GRIDLOCK_CENTRAL_KG * n("hub_gridlock")
    p.central_fee = lg.central_fee
    p.region_kg = lg.region_kg
    p.overflow_kg = max(0.0, lg.overflow_kg + COLD_SPELL_OVERSTOCK_KG * n("cold_spell"))
    p.overflow_fee = lg.overflow_fee
    p.energy_kg_day = max(0.0, lg.energy_kg_day + COLD_SPELL_ENERGY_KG * n("cold_spell") + DECREE_ENERGY_KG * n("carbon_decree"))
    p.other_kg_day = lg.other_kg_day
    p.locked_reports = sorted({r for d in act if d.get("type") == "system_glitch" for r in (d.get("reports") or [])})
    p.breach = n("data_breach") > 0
    p.flooded = [d.get("warehouse") for d in act if d.get("type") == "flash_flood" and d.get("warehouse")]
    p.ai_tool = n("ai_innovation") > 0
    p.counts = {t: n(t) for t in CATALOG}
    return p


def describe(entry: dict) -> str:
    t = entry.get("type", "")
    info = CATALOG.get(t, {"name": t})
    extra = ""
    if t == "cold_spell" and entry.get("products"):
        names = {p_["key"]: p_["name"] for p_ in PRODUCTS}
        extra = " on " + " & ".join(names.get(k, k) for k in entry["products"])
    elif t == "supplier" and entry.get("vendor"):
        extra = f" at {entry['vendor']}"
    elif t == "flash_flood" and entry.get("warehouse"):
        extra = f" at {entry['warehouse']}"
    elif t == "system_glitch" and entry.get("reports"):
        extra = ": " + ", ".join(GLITCH_REPORTS.get(r, r) for r in entry["reports"])
    rnd = f" (from round {entry['round']})" if entry.get("round") else ""
    auto = " · found in the feed" if entry.get("auto") else ""
    return f"{info['name']}{extra}{rnd}{auto}"


def warehouse_name(loc: str) -> str:
    if loc == CENTRAL:
        return "Main warehouse (03)"
    for r in REGIONS.values():
        if r["loc"] == loc:
            return f"{r['name']} ({loc})"
    return loc
