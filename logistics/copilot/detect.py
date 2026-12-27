"""Spot disruptions in the feed by themselves, so nobody has to type them in the middle of a round.

In the Dec 1 evening game all four disruptions that hit (Hub Gridlock, Cold Spell, Carbon Decree, Supplier) showed up
in the feed on the first day they applied, for every team. What each one leaves behind (normal values from the Job
Aid, ERPsim Lab 2023; changes measured in that game):

  Hub Gridlock    each truck 50 -> 150 kg, each main-warehouse order 300 -> 600 kg, each supplier delivery +100 kg
  Cold Spell      2 products +5 kg per unit bought (from any supplier); purchased energy 100 -> 75 kg/day
  Carbon Decree   tax charged = schedule + €0.20/kg; purchased energy -50 kg/day
  Supplier        every product from ONE supplier +5 kg per unit, and +400 kg per delivery
  Flash Flood     a "Scrap external material" posting, and one warehouse emptied (Dec 1 World Practice: North)
  Data Breach     other teams' rows in the feed
  System Glitch   not in OData (it locks SAP screens): a table that stops updating is flagged as "possible"
  AI Innovation   leaves nothing in the data: tick it in the sidebar

Everything comes from the Carbon_Emissions table's per-instance column (CO2E_EMISSIONS: kg per unit, per truck, per
order, per delivery, per day) and from Financial_Postings. During a Data Breach the other teams' deliveries count
too, so a supplier hit shows up even if we haven't bought from that supplier yet.
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

from .config import CENTRAL, PRODUCT_KEYS, PRODUCTS, REGIONS, Settings

NAMES = {p["key"]: p["name"] for p in PRODUCTS}
LOC_NAMES = {CENTRAL: "Main warehouse (03)", **{r["loc"]: f"{r['name']} ({r['loc']})" for r in REGIONS.values()}}

# smallest change we call a signal (half the smallest known disruption step)
GRID_TRUCK_MIN = 50.0      # trucks: +100 kg
GRID_CENTRAL_MIN = 150.0   # main-warehouse orders: +300 kg
GRID_PO_MIN = 50.0         # deliveries: +100 kg
SUPPLIER_PO_MIN = 150.0    # deliveries: +400 kg (deck: +200)
SUPPLIER_UNIT_MIN = 1.2    # per unit: +5 kg (deck: +2.5)
COLD_UNIT_MIN = 2.5        # per unit: +5 kg
DECREE_TAX_MIN = 0.12      # +€0.20/kg
ENERGY_STEP = 25.0         # Cold Spell -25 kg/day, Carbon Decree -50 kg/day


def _empty(df) -> bool:
    return df is None or df.empty


def _sub(c: pd.DataFrame, *starts: str) -> pd.DataFrame:
    s = c["subtype"].astype(str).str.lower() if "subtype" in c else pd.Series("", index=c.index)
    return c[s.str.startswith(starts)] if starts else c


def _per_instance(c: pd.DataFrame) -> pd.Series | None:
    """kg for ONE unit / truck / order / delivery / day."""
    if "factor" in c and c["factor"].notna().any():
        return c["factor"]
    return None


def _round_of(day: int, dpr: int) -> int:
    return max(1, (int(day) - 1) // dpr + 1)


def _num(x) -> float:
    try:
        x = float(x)
        return 0.0 if math.isnan(x) else x
    except (TypeError, ValueError):
        return 0.0


def _upto(df: pd.DataFrame, day: int) -> pd.DataFrame:
    if _empty(df) or not day or "day" not in df:
        return df if df is not None else pd.DataFrame()
    return df[df["day"] <= day]


# ---------------------------------------------------------------------------------------------- the scan
def scan(own: dict, every: dict, day: int, settings: Settings, teams: list | None = None, team: str = "") -> dict:
    """own / every = canonical tables (schema.canon) for our team / all teams in the feed; team = our letter.

    Returns {"found": [entries], "measured": {...}, "timeline": [rows], "notes": [str]}. An entry looks like the
    typed ones (disruptions.py) plus auto=True, day (first day seen), sure (True = two signals or one exact one),
    evidence (plain words) and the measured size (kg_unit, kg_po) when there is one.
    """
    dpr = int(settings.rules.days_per_round)
    lg = settings.logistics
    teams = list(teams or [])
    breach = len(teams) > 1
    found: dict = {}
    timeline: list = []
    notes: list = []
    measured: dict = {"unit_kg": {}, "po_kg": {}, "seen_day": {}}

    c_own = _upto(own.get("Carbon_Emissions"), day)
    c_all = _upto(every.get("Carbon_Emissions"), day) if breach else c_own
    if _empty(c_all):
        c_all = c_own

    def ours(tm) -> bool:
        return not breach or not team or tm == team

    def add(key: str, entry: dict):
        """Keep the earliest sighting; later ones only fill in what's missing."""
        cur = found.get(key)
        if cur is None:
            found[key] = entry
        elif entry["day"] < cur["day"]:
            found[key] = {**cur, **entry}
        else:
            for k, v in entry.items():
                if k not in cur or cur[k] in (None, "", []):
                    cur[k] = v

    # ------------------------------------------------ Hub Gridlock: trucks and main-warehouse orders (our own rows)
    grid_day, grid_bits = None, []
    f_own = _per_instance(c_own) if not _empty(c_own) else None
    if f_own is not None:
        tr = _sub(c_own, "internal transfer")
        if not tr.empty:
            f = f_own.loc[tr.index]
            last = tr.loc[tr["day"].idxmax()]
            measured["transfer_kg"] = _num(f_own.loc[last.name])
            measured["seen_day"]["transfer_kg"] = int(last["day"])
            hi = tr[f - lg.transfer_kg >= GRID_TRUCK_MIN]
            if not hi.empty:
                grid_day = int(hi["day"].min())
                grid_bits.append(f"each truck {f_own.loc[hi.index].median():.0f} kg (normal {lg.transfer_kg:.0f})")
        dl = _sub(c_own, "deliver")
        if not dl.empty and "origin" in dl:
            cen = dl[dl["origin"].astype(str).str.strip() == CENTRAL]
            if not cen.empty:
                f = f_own.loc[cen.index]
                last = cen.loc[cen["day"].idxmax()]
                measured["central_kg"] = _num(f_own.loc[last.name])
                measured["seen_day"]["central_kg"] = int(last["day"])
                hi = cen[f - lg.central_kg >= GRID_CENTRAL_MIN]
                if not hi.empty:
                    d0 = int(hi["day"].min())
                    grid_day = d0 if grid_day is None else min(grid_day, d0)
                    grid_bits.append(f"each main-warehouse order {f_own.loc[hi.index].median():.0f} kg "
                                     f"(normal {lg.central_kg:.0f})")
            reg = dl[dl["origin"].astype(str).str.strip() != CENTRAL]
            if not reg.empty:
                last = reg.loc[reg["day"].idxmax()]
                measured["region_kg"] = _num(f_own.loc[last.name])
                measured["seen_day"]["region_kg"] = int(last["day"])

    # ------------------------------------------------ deliveries from suppliers (all teams during a breach)
    f_all = _per_instance(c_all) if not _empty(c_all) else None
    gr_extra: dict = {}            # (team, day, vendor) -> kg above the normal delivery
    if f_all is not None:
        team_col = c_all["team"] if "team" in c_all else pd.Series("", index=c_all.index)
        for i, r in _sub(c_all, "goods receipt").iterrows():
            v = str(r.get("origin", "")).strip().upper()
            if v not in settings.vendors:
                continue
            gr_extra[(team_col.loc[i], int(r["day"]), v)] = _num(f_all.loc[i]) - float(settings.vendors[v]["po_kg"])
            if ours(team_col.loc[i]):
                measured["po_kg"][v] = _num(f_all.loc[i])
                measured["seen_day"][f"po_kg_{v}"] = int(r["day"])
        small = [d for (tm, d, v), x in gr_extra.items() if GRID_PO_MIN <= x < SUPPLIER_PO_MIN]
        if small:
            d0 = min(small)
            grid_day = d0 if grid_day is None else min(grid_day, d0)
            grid_bits.append("each supplier delivery +100 kg")
    grid_on = lambda d: grid_day is not None and d >= grid_day

    if grid_day is not None:
        bits = list(dict.fromkeys(grid_bits))
        add("hub_gridlock", {"type": "hub_gridlock", "round": _round_of(grid_day, dpr), "day": grid_day, "auto": True,
                             "sure": len(bits) >= 2 or any("truck" in b for b in bits),
                             "evidence": "; ".join(bits) + f". First seen day {grid_day}."})
        timeline.append({"day": grid_day, "what": "Hub Gridlock", "evidence": "; ".join(bits)})

    # ------------------------------------------------ units bought: supplier part (all products) vs Cold Spell part
    sup_hits: dict = {}            # vendor -> {"day", "kg_unit", "kg_po", "teams"}
    cold: dict = {}                # product -> first sighting
    if f_all is not None:
        team_col = c_all["team"] if "team" in c_all else pd.Series("", index=c_all.index)
        up = _sub(c_all, "upstream")
        if up.empty and "ctype" in c_all:
            up = c_all[c_all["ctype"].astype(str).str.lower().str.startswith("products purchased")]
        if not up.empty and "product" in up:
            up = up[up["product"].isin(PRODUCT_KEYS)]
            keys = [team_col.loc[up.index], up["day"], up["origin"].astype(str).str.strip().str.upper()]
            for (tm, d, v), g in sorted(up.groupby(keys), key=lambda z: z[0][1]):
                if v not in settings.vendors:
                    continue
                d = int(d)
                if d <= 1:     # day-1 opening-stock delivery: Dec 3 showed 3.7 kg/unit with no disruption (false
                    continue   # Cold Spell + V04 hit on day 1). A real hit shows again on the next PO.
                base = float(settings.vendors[v]["unit_kg"])
                ex = {r["product"]: _num(f_all.loc[i]) - base for i, r in g.iterrows()}
                po_x = gr_extra.get((tm, d, v))
                po_sup = (po_x - (100.0 if grid_on(d) else 0.0)) if po_x is not None else None
                if len(ex) >= 3:                     # only 2 products are ever hit by a Cold Spell
                    vendor_part = min(ex.values())
                elif po_sup is not None and po_sup >= SUPPLIER_PO_MIN:
                    known = [h["kg_unit"] for h in sup_hits.values() if h.get("kg_unit")]
                    vendor_part = min(min(ex.values()), float(np.median(known)) if known else 5.0)
                else:
                    vendor_part = 0.0
                if vendor_part >= SUPPLIER_UNIT_MIN or (po_sup is not None and po_sup >= SUPPLIER_PO_MIN):
                    h = sup_hits.setdefault(v, {"day": d, "kg_unit": None, "kg_po": None, "teams": set()})
                    h["day"] = min(h["day"], d)
                    if vendor_part >= SUPPLIER_UNIT_MIN:
                        h["kg_unit"] = h["kg_unit"] or round(vendor_part, 2)
                    if po_sup is not None and po_sup >= SUPPLIER_PO_MIN:
                        h["kg_po"] = h["kg_po"] or round(po_sup)
                    h["teams"].add(tm)
                for k, e in ex.items():
                    part = e - max(0.0, vendor_part)
                    if part >= COLD_UNIT_MIN and (k not in cold or d < cold[k]["day"]):
                        cold[k] = {"day": d, "kg": round(part, 2), "vendor": v, "per_unit": round(base + e, 2),
                                   "base": base}
                if ours(tm):
                    for i, r in g.iterrows():
                        measured["unit_kg"].setdefault(v, {})[r["product"]] = _num(f_all.loc[i])
                        measured["seen_day"][f"unit_kg_{v}_{r['product']}"] = d
        for (tm, d, v), x in gr_extra.items():     # a heavy delivery whose units we haven't seen
            if int(d) <= 1:                         # day-1 opening-stock delivery (see above)
                continue
            sup = x - (100.0 if grid_on(d) else 0.0)
            if sup >= SUPPLIER_PO_MIN:
                h = sup_hits.setdefault(v, {"day": d, "kg_unit": None, "kg_po": round(sup), "teams": set()})
                h["day"] = min(h["day"], d)
                h["kg_po"] = h["kg_po"] or round(sup)
                h["teams"].add(tm)

    for v, h in sorted(sup_hits.items(), key=lambda z: z[1]["day"]):
        bits = []
        if h.get("kg_unit"):
            bits.append(f"{v} now {settings.vendors[v]['unit_kg'] + h['kg_unit']:.1f} kg per unit on every product "
                        f"(normal {settings.vendors[v]['unit_kg']:.1f})")
        if h.get("kg_po"):
            bits.append(f"+{h['kg_po']:.0f} kg per delivery")
        who = sorted(t for t in h["teams"] if t)
        if breach and who:
            bits.append("seen on deliveries to team" + ("s " if len(who) > 1 else " ") + ", ".join(who))
        add(f"supplier:{v}", {"type": "supplier", "vendor": v, "round": _round_of(h["day"], dpr), "day": h["day"],
                              "auto": True, "sure": bool(h.get("kg_unit")) and bool(h.get("kg_po")),
                              "kg_unit": h.get("kg_unit"), "kg_po": h.get("kg_po"),
                              "evidence": "; ".join(bits) + f". First seen day {h['day']}."})
        timeline.append({"day": h["day"], "what": f"Supplier Disruption at {v}", "evidence": "; ".join(bits)})

    # ------------------------------------------------ purchased energy (Cold Spell -25, Carbon Decree -50 kg/day)
    energy_steps, energy_first = 0, {}
    if not _empty(c_own):
        en = _sub(c_own, "purchased energy")
        if not en.empty:
            vals = (f_own.loc[en.index] if f_own is not None else en["kg"]).astype(float)
            en = en.assign(v=vals.values).sort_values("day")
            last = en.iloc[-1]
            measured["energy_kg_day"] = float(last["v"])
            measured["seen_day"]["energy_kg_day"] = int(last["day"])
            for _, r in en.iterrows():
                steps = int(round((lg.energy_kg_day - float(r["v"])) / ENERGY_STEP))
                for s_ in range(1, max(0, steps) + 1):
                    energy_first.setdefault(s_, int(r["day"]))
            energy_steps = max(0, int(round((lg.energy_kg_day - float(last["v"])) / ENERGY_STEP)))

    # ------------------------------------------------ carbon tax actually charged (Carbon Decree)
    tax_seen = tax_by_round(own.get("Financial_Postings"), c_own, day, settings)
    measured["tax_by_round"] = tax_seen
    dec_tax_n, dec_tax_day, r_tax = 0, None, None
    for rnd, tx in sorted(tax_seen.items()):
        n = int(round((tx - settings.base_tax(rnd)) / 0.20)) if tx - settings.base_tax(rnd) >= DECREE_TAX_MIN else 0
        if n > dec_tax_n:
            dec_tax_n, dec_tax_day, r_tax = n, (rnd - 1) * dpr + 1, rnd
    known_cold = 1 if cold else 0
    energy_known = "energy_kg_day" in measured
    if energy_known:                      # energy is the cleaner signal: the tax schedule itself could be off
        decree_n = max(0, (energy_steps - known_cold) // 2)
        decree_day = min(d for d in (energy_first.get(2), dec_tax_day if dec_tax_n else None) if d) if decree_n else None
        if dec_tax_n and not decree_n:
            notes.append(f"Round {r_tax} was charged €{tax_seen[r_tax]:.2f}/kg, above the schedule "
                         f"(€{settings.base_tax(r_tax):.2f}), but energy shows no Carbon Decree: fix the tax schedule "
                         "in the sidebar.")
            r_tax = None
    else:
        decree_n, decree_day = dec_tax_n, dec_tax_day
    unknown_cold = not cold and energy_steps - 2 * decree_n >= 1
    if decree_n:
        d0 = int(decree_day or day or 1)
        bits = []
        if r_tax:
            bits.append(f"tax charged €{tax_seen[r_tax]:.2f}/kg in round {r_tax} (schedule "
                        f"€{settings.base_tax(r_tax):.2f})")
        if energy_steps >= 2:
            bits.append(f"purchased energy down to {lg.energy_kg_day - energy_steps * ENERGY_STEP:.0f} kg/day")
        add("carbon_decree", {"type": "carbon_decree", "round": _round_of(d0, dpr), "day": d0, "auto": True,
                              "sure": bool(r_tax) and energy_steps >= 2, "count": decree_n,
                              "evidence": "; ".join(bits) + f". From round {_round_of(d0, dpr)}."})
        timeline.append({"day": d0, "what": "Carbon Decree", "evidence": "; ".join(bits)})

    # ------------------------------------------------ Cold Spell
    if cold:
        d0 = min(x["day"] for x in cold.values())
        prods = sorted(cold, key=PRODUCT_KEYS.index)
        one = cold[prods[0]]
        bits = [" and ".join(NAMES[k] for k in prods) + f" now {one['per_unit']:.1f} kg per unit from {one['vendor']} "
                f"(normal {one['base']:.1f}): +{one['kg']:.0f} kg on {'those two' if len(prods) == 2 else 'those'} only"]
        if energy_first.get(1) and energy_steps % 2 == 1:
            bits.append("purchased energy -25 kg/day")
        d0 = min(d0, energy_first.get(1, d0)) if energy_steps % 2 == 1 else d0
        add("cold_spell", {"type": "cold_spell", "products": prods, "round": _round_of(d0, dpr), "day": d0, "auto": True,
                           "sure": True, "kg_unit": round(float(np.median([x["kg"] for x in cold.values()])), 2),
                           "evidence": "; ".join(bits) + f". First seen day {d0}."})
        timeline.append({"day": d0, "what": "Cold Spell", "evidence": bits[0]})
    elif unknown_cold:
        d0 = int(energy_first.get(1, day or 1))
        add("cold_spell", {"type": "cold_spell", "products": [], "round": _round_of(d0, dpr), "day": d0, "auto": True,
                           "sure": False, "evidence": f"Purchased energy fell by 25 kg/day on day {d0}: a Cold Spell. "
                                                      "Which 2 products shows on the next delivery (or pick them in "
                                                      "the sidebar)."})
        timeline.append({"day": d0, "what": "Cold Spell (products not known yet)", "evidence": "energy -25 kg/day"})

    # ------------------------------------------------ Flash Flood: stock scrapped
    fp = _upto(own.get("Financial_Postings"), day)
    if not _empty(fp) and "account" in fp and "amount" in fp:
        acc = fp["account"].astype(str).str.lower()
        gl = fp["gl"].astype(str) if "gl" in fp else pd.Series("", index=fp.index)
        scrap = fp[(acc.str.contains("scrap") | gl.str.startswith("400001")) & (fp["amount"].abs() > 0)]
        for d, g in scrap.groupby("day"):
            d = int(d)
            eur = float(g["amount"].abs().sum())
            loc = flooded_location(own, d)
            where = LOC_NAMES.get(loc, "one warehouse") if loc else "one warehouse"
            add(f"flash_flood:{d}", {"type": "flash_flood", "warehouse": loc, "round": _round_of(d, dpr), "day": d,
                                     "auto": True, "sure": True, "eur": round(eur),
                                     "evidence": f"€{eur:,.0f} of stock scrapped on day {d}: {where} emptied."})
            timeline.append({"day": d, "what": "Flash Flood", "evidence": f"€{eur:,.0f} scrapped, {where}"})

    # ------------------------------------------------ Data Breach and System Glitch
    if breach:
        add("data_breach", {"type": "data_breach", "round": _round_of(day or 1, dpr), "day": day or 1, "auto": True,
                            "sure": True, "teams": len(teams), "evidence":
                            f"The feed shows {len(teams)} teams ({', '.join(teams)}). (A saved all-teams export "
                            "looks the same: ignore this when replaying one.)"})
    inv, cv = own.get("Inventory"), own.get("Company_Valuation")
    if not _empty(inv) and not _empty(cv) and "day" in inv and "day" in cv and day:
        last_inv, last_val = int(inv["day"].max()), int(cv["day"].max())
        if last_val >= day >= 3 and last_inv < last_val - 1:
            add("system_glitch", {"type": "system_glitch", "reports": ["inventory"], "round": _round_of(day, dpr),
                                  "day": day, "auto": True, "sure": False,
                                  "evidence": f"The Inventory table stopped at day {last_inv} while the game is on day "
                                              f"{last_val}: a System Glitch (or a feed problem). Check ZMB52 in SAP "
                                              "before paying €5,000 for a report."})

    if not found:
        notes.append("Nothing unusual in the feed so far.")
    notes.append("AI Innovation leaves no trace in the data: pick it in the sidebar if it is announced.")
    out = sorted(found.values(), key=lambda e: (e["day"], e["type"]))
    timeline.sort(key=lambda r: r["day"])
    return {"found": out, "measured": measured, "timeline": timeline, "notes": notes}


def flooded_location(own: dict, d: int) -> str | None:
    """The warehouse that lost (almost) all its stock between day d and the next opening, more than sales explain."""
    inv = own.get("Inventory")
    if _empty(inv) or "loc" not in inv or "stock" not in inv:
        return None
    sales = own.get("Sales")
    best, best_loss = None, 0.0
    for loc in [CENTRAL] + [r["loc"] for r in REGIONS.values()]:
        x = inv[inv["loc"].astype(str).str.strip() == loc]
        before = float(x.loc[x["day"] == d, "stock"].sum())
        after_rows = x[x["day"] == d + 1]
        if after_rows.empty or before <= 0:
            continue
        after = float(after_rows["stock"].sum())
        sold = 0.0
        if not _empty(sales) and "loc" in sales:
            sold = float(sales.loc[(sales["day"] == d) & (sales["loc"].astype(str).str.strip() == loc), "qty"].sum())
        loss = before - after - sold
        if after <= 0.1 * before and loss > best_loss:
            best, best_loss = loc, loss
    return best


def tax_by_round(fp: pd.DataFrame | None, carbon: pd.DataFrame | None, day: int, settings: Settings) -> dict:
    """€/kg the game actually charged in each round. Best: the overhead line (always 100 kg a day, whatever the
    disruptions) -> € / (100 kg x days billed). Fallback: all carbon postings / kg emitted up to the last bill."""
    fp = _upto(fp, day)
    if _empty(fp) or "amount" not in fp or "round" not in fp:
        return {}
    acc = fp["account"].astype(str).str.lower() if "account" in fp else pd.Series("", index=fp.index)
    gl = fp["gl"].astype(str) if "gl" in fp else pd.Series("", index=fp.index)
    out = {}
    over = fp[gl.str.startswith("530000") | acc.str.contains("overhead carbon")]
    kg_day = float(settings.logistics.other_kg_day) or 100.0
    if not over.empty:
        for rnd, g in over.groupby("round"):
            eur = float(g["amount"].abs().sum())
            days_billed = 0
            for d in sorted(g["day"].unique()):
                days_billed += 5 if d >= 5 else int(d)
            if days_billed and eur > 0:
                out[int(rnd)] = round(eur / (kg_day * days_billed), 3)
        if out:
            return out
    car = fp[acc.str.contains("carbon")]
    c = _upto(carbon, day)
    if car.empty or _empty(c) or "round" not in c:
        return {}
    for rnd, g in car.groupby("round"):
        last_bill = int(g["day"].max())
        kg = float(c[(c["round"] == rnd) & (c["day"] <= last_bill)]["kg"].sum())
        eur = float(g["amount"].abs().sum())
        if kg > 500 and eur > 0:
            out[int(rnd)] = round(eur / kg, 3)
    return out


# ---------------------------------------------------------------------------------------------- using the scan
def same_disruption(a: dict, b: dict) -> bool:
    if a.get("type") != b.get("type"):
        return False
    t = a.get("type")
    if t == "supplier":
        return str(a.get("vendor", "")).upper() == str(b.get("vendor", "")).upper()
    if t == "flash_flood":
        return (a.get("warehouse") or "") == (b.get("warehouse") or "") or not a.get("warehouse") or not b.get("warehouse")
    return True


def merge(typed: list, found: list) -> tuple[list, list]:
    """Auto entries to add on top of what was typed (typed wins), and the clashes worth showing."""
    add, clashes = [], []
    for e in found:
        twin = next((t for t in typed if same_disruption(t, e)), None)
        if twin is None:
            add.append(e)
            continue
        if e["type"] == "cold_spell" and e.get("products") and twin.get("products") \
                and sorted(e["products"]) != sorted(twin["products"]):
            clashes.append(f"You picked Cold Spell on {' & '.join(NAMES.get(k, k) for k in twin['products'])}, but the "
                           f"feed shows {' & '.join(NAMES.get(k, k) for k in e['products'])}. Using what you picked; "
                           "change it in the sidebar if the feed is right.")
        if e["type"] == "carbon_decree" and int(e.get("count", 1)) > sum(1 for t in typed if t.get("type") == "carbon_decree"):
            add.append({**e, "count": int(e["count"]) - 1})
    return add, clashes


def apply_measured(p, measured: dict, round_no: int, dpr: int) -> list:
    """Replace the textbook carbon values with what the feed showed THIS round (a new roll can change them)."""
    used = []
    first = (int(round_no) - 1) * int(dpr) + 1
    seen = measured.get("seen_day", {})

    def fresh(key):
        return seen.get(key, 0) >= first

    for key, attr in (("transfer_kg", "transfer_kg"), ("central_kg", "central_kg"), ("region_kg", "region_kg"),
                      ("energy_kg_day", "energy_kg_day")):
        if key in measured and fresh(key) and measured[key] is not None:
            setattr(p, attr, float(measured[key]))
            used.append(key)
    for v, kg in (measured.get("po_kg") or {}).items():
        if fresh(f"po_kg_{v}") and v in p.po_kg:
            p.po_kg[v] = float(kg)
            used.append(f"po_kg_{v}")
    for v, prods in (measured.get("unit_kg") or {}).items():
        for k, kg in prods.items():
            if fresh(f"unit_kg_{v}_{k}") and v in p.unit_kg and k in p.unit_kg[v]:
                p.unit_kg[v][k] = float(kg)
                used.append(f"unit_kg_{v}_{k}")
    tax = (measured.get("tax_by_round") or {}).get(int(round_no))
    if tax:
        p.tax = float(tax)
        used.append("tax")
    return used


def new_today(found: list, day: int, window: int = 1) -> list:
    """Entries first seen today or yesterday (for the to-do list and the banner). A Data Breach has no first day
    in a snapshot, so it has its own alert instead."""
    return [e for e in found if e.get("type") != "data_breach" and e.get("day") is not None
            and day - window <= int(e["day"]) <= day]
