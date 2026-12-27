"""The daily to-do list (most urgent first), the one-line brief, and the facts the AI brief is written from."""
from __future__ import annotations

from . import demand, engine
from .model import GameState


def _p(x: dict, ch: str = "12") -> str:
    v = (x.get("new_prices") or {}).get(ch)
    return f"€{v:.2f}" if isinstance(v, (int, float)) else "—"


def daily_alerts(st: GameState) -> list[dict]:
    """[{key, level: act|do|watch, text, short}] — act = do it now, do = today, watch = keep an eye on it."""
    out = []

    def add(key, level, text, short):
        out.append({"key": key, "level": level, "text": text, "short": short})

    r = st.r
    if not st.day:
        add("start", "act", "Day 1: open the Day 1 plan tab: setup reduction (ZFB50), recipes (ZCS02), opening prices "
            "(VK32), MD61 whole batches, MD01 → ME59N, then CO41 in the order shown.", "day-1 setup")
        return out
    snap = engine.snapshot(st)
    pa = engine.price_advice(st)["products"]
    dp = demand.plan(st)
    pl = engine.production_plan(st)
    cp = dp["checkpoints"]
    if st.day >= r.total_days:
        add("over", "watch", "The game is over. Save it to history (Log & report tab) for the next game.", "game over")
        return out
    if pl.get("production_brake"):
        add("brake", "act", pl["action"], "pause the line")
    for x in pa:
        if "UNDERCUT" in x["why"] and x["move"]:
            add(f"undercut:{x['code']}", "act", f"{x['code']} {x['product']}: {x['why']} New DC12 price "
                f"{_p(x)}.", f"cut {x['code']} to {_p(x)}")
        elif x["signal"] == "LOWER" and "Nothing sold" in x["why"] and x["move"]:
            add(f"stuck:{x['code']}", "act", f"{x['code']} NOT SELLING: {x['why']} Cut €{-x['move']:.2f}.",
                f"{x['code']} not selling")
    # unpriced products: made or queued, still at the default list price (Nov 4: 500g Strawberry sold at €4.23)
    for name in st.active_products():
        lp = st.s.product(name).get("list_price")
        prices = st.price_list(name)
        if lp and prices and (st.queued(name) > 0 or st.stock(name) > 0) and max(prices.values()) <= lp + 0.01 and not st.replay:
            add(f"unpriced:{name}", "act", f"{st.code(name)} {name} is still at the default list price (€{lp:.2f}) with "
                "boxes coming: set VK32 prices now (Day 1 plan has opening prices).", f"price {st.code(name)}")
    if cp["today_is"]:
        new_b = [x for x in dp["rows"] if x["new_batches"] and not x["blocked"]]
        if new_b:
            add("md61", "act", f"Checkpoint today (SAP day {cp['sap_day']}): 1) MD61 → "
                + ", ".join(f"{x['code']} {x['md61_number']:,}" for x in new_b)
                + " (whole batches); 2) run MRP (MD01) right after; 3) ME59N (it buys ALL open requisitions, so MD61 must hold only batches you want). All three today.",
                "MD61 → MRP → ME59N")
        else:
            add("md61", "do", "Checkpoint day, but no product needs a new batch: leave MD61 as it is.", "no MD61 today")
    elif cp["next"] and cp["days_to_next"] == 1:
        add("md61_next", "watch", f"Tomorrow (SAP day {cp['next']}) is an MD61 checkpoint: MD61, then MRP (MD01), then ME59N.",
            "MD61 + MRP tomorrow")
    for name, d in ((r.last_forecast_day, "last MD61"), (r.last_po_day, "last ME59N"), (r.last_convert_day, "last CO41")):
        if st.sap_day == name - 1:
            add(f"cutoff:{d}", "do", f"Tomorrow (day {name}) is the {d} day.", f"{d} tomorrow")
        elif st.sap_day == name:
            add(f"cutoff:{d}", "act", f"Today (day {name}) is the {d} day.", f"{d} today")
    nxt = pl.get("next_product")
    if nxt and not pl.get("production_brake") and st.day <= r.last_convert_day:
        if dp["materials_short"]:
            add("materials", "do", f"Materials short for the next batch of {nxt['code']}: " + ", ".join(dp["materials_short"])
                + f". Run MRP (MD01), then ME59N (it buys every open requisition). If {nxt['code']} has no batch in MD61, "
                "MRP won't order it: add the batch to MD61 first.", "MRP + order materials")
        elif pl["line_days_of_work"] < 1:
            add("co41", "act", f"Line has under a day of work: CO41 the planned order for {nxt['code']} {nxt['product']} "
                f"(under {r.batch:,}? top it up in the Demand plan tab, run MD01, then convert).",
                f"convert {nxt['code']}")
    if snap["alerts"].get("factory_idle_yesterday"):
        add("idle", "act", "The factory made nothing yesterday: convert a batch (CO41) now.", "factory idle")
    use = snap.get("factory_use_3d")
    if use is not None and use < 0.85 and snap["phase"] == "running" and not pl.get("production_brake"):
        add("use", "watch", f"Factory use {use:.0%} over 3 days (winners run 94–98%).", "factory use low")
    if snap["alerts"].get("small_batches_queued"):
        add("small", "watch", f"{snap['alerts']['small_batches_queued']} orders under {r.batch:,} queued: each costs a full "
            "setup. Check MD61 numbers are whole batches.", "small batches")
    if snap["alerts"].get("more_products_than_max"):
        add("many", "watch", f"Making {snap['alerts']['more_products_than_max']} products (max {r.max_products}).", "too many products")
    for x in pa:
        if x["flags"]:
            add(f"flag:{x['code']}", "watch", f"{x['code']}: " + " ".join(x["flags"]), f"{x['code']} price check")
    sc = snap["storage_cost_per_day"]
    if sc:
        add("storage", "watch", f"Storage over the free space costs €{sc:,.0f}/day (finished {st.finished_goods():,.0f}, "
            f"ingredients {st.raw_stock():,.0f} kg, packaging {st.pack_stock():,.0f}).", f"storage €{sc:,.0f}/day")
    if snap["finished_goods_gauge"] in ("TOO HIGH", "TOO MUCH FOR DAYS LEFT") and not pl.get("production_brake"):
        add("gauge", "do", f"Finished goods {snap['finished_goods']:,}: {snap['finished_goods_gauge'].lower()}. Cut the "
            "slowest products' prices, skip their next batch.", "stock too high")
    moves = [x for x in pa if x["move"] and x["signal"] in ("RAISE", "LOWER") and "UNDERCUT" not in x["why"]
             and "Nothing sold" not in x["why"]]
    if moves:
        add("prices", "do", "VK32: " + "; ".join(f"{x['code']} {x['move']:+.2f} → {_p(x)}" for x in moves),
            f"{len(moves)} price change{'s' if len(moves) > 1 else ''}")
    proj = st.debt_loading_projection()
    if st.day > 20 and proj < -1_000_000:
        add("rating", "watch", f"Debt loading heads for −€{-proj / 1e6:,.1f}M on day {r.total_days}: below −€1M loses AAA+.",
            "rating at risk")
    order = {"act": 0, "do": 1, "watch": 2}
    return sorted(out, key=lambda a: order[a["level"]])


def brief_line(alerts: list[dict], day: int, most: int = 3) -> str:
    items = [a["short"] for a in alerts if a["level"] != "watch"][:most] or [a["short"] for a in alerts][:1]
    return f"Day {day}: " + ("; ".join(items) if items else "nothing urgent, hold steady") + "."


def brief_facts(st: GameState, snap: dict, alerts: list[dict]) -> dict:
    return engine._py({"day": st.sap_day, "data_up_to_day": st.day, "round": st.round, "day_in_round": st.day_in_round, "valuation_eur": snap["valuation"],
                       "profit_eur": snap["profit"], "finished_goods": snap["finished_goods"],
                       "gauge": snap["finished_goods_gauge"], "factory_use_3d": snap["factory_use_3d"],
                       "to_do": [f"[{a['level']}] {a['text']}" for a in alerts]})


def today(st: GameState) -> dict:
    al = daily_alerts(st)
    return engine._py({"day": st.day, "brief": brief_line(al, st.day), "alerts": al})


def history_table(st: GameState) -> dict:
    """Day by day: sold, made, finished goods, profit, valuation (so questions about any past day get real numbers)."""
    from .review import daily
    d = daily(st)
    return engine._py({"days": d.to_dict("records"), "max_finished_goods": int(d.finished_goods.max()) if not d.empty else 0,
                       "note": "finished_goods = opening stock of each day (Inventory table)."})


engine.TOOLS["today"] = (today, "Today's to-do list, most urgent first, and the one-line brief.")
engine.TOOLS["history_table"] = (history_table, "Every game day so far: boxes sold and made, finished-goods stock, profit, "
                                 "valuation. Use it for any question about a past day or a trend.")


def game_conditions(st: GameState) -> dict:
    det = getattr(st.s, "detected", None) or {}
    return engine._py({"items": det.get("items", []), "capacity_used": st.r.capacity, "days_per_round": st.r.days_per_round,
                       "total_days": st.r.total_days, "teams_assumed": st.s.teams_active,
                       "cutoffs": {"last MD61": st.r.last_forecast_day, "last ME59N": st.r.last_po_day,
                                   "last CO41": st.r.last_convert_day}})


def strategy_check(st: GameState) -> dict:
    from . import strategy
    return engine._py({"strategy": st.s.strategy or "config", "core_mix": strategy.core_mix(st.s),
                       "market_ranking": strategy.market_pick(st)})


engine.TOOLS["game_conditions"] = (game_conditions, "This game's conditions detected from the feed (capacity, setup, storage, "
                                   "lead times, teams, recipes) and where each came from.")
engine.TOOLS["strategy_check"] = (strategy_check, "The chosen strategy's core products and mix, and the market ranking "
                                  "(margin at rivals' price x boxes per team) to check it against.")
