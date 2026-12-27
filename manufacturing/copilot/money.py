"""Money moves, one clear verdict each: repay the loan, buy capacity, buy setup reduction, spend on marketing (ZADS).

Rules of thumb from the game's score: valuation ≈ 30 × profit at AAA+, and only the day-80 credit rating counts.
Repaying the loan does not change debt loading (cash and loan fall together); it only saves interest.
"""
from __future__ import annotations

from . import engine
from .model import GameState


def money_moves(st: GameState) -> dict:
    r = st.r
    v = st.valuation_row()
    cash = float(v.get("BANK_CASH_ACCOUNT", 0) or 0)
    loan = -float(v.get("BANK_LOAN", 0) or 0)
    left = max(0, r.total_days - st.day)
    snap = engine.snapshot(st)
    cl = engine.capacity_vs_loan(st, 1_000_000)
    mk = engine.marketing_check(st)
    cost_day = r.capacity * 1.4                         # ≈ materials for a full day of production
    cushion = max(750_000.0, 10 * cost_day)
    spare = max(0.0, cash - cushion)
    proj = st.debt_loading_projection()
    moves = []

    def add(key, title, verdict, level, why):
        moves.append({"key": key, "title": title, "verdict": verdict, "level": level, "why": why})

    # setup reduction
    setup = float(v.get("SETUP_TIME_INVESTMENT", 0) or 0)
    if setup <= 0 and st.day <= 30:
        add("setup", "Setup reduction", "BUY €250k now (ZFB50)", "act",
            f"Saves ≈ 3 h per product change for the {left} days left; pays back many times in score.")
    elif setup <= 0:
        add("setup", "Setup reduction", "Skip (too late)", "ok", "Under 50 days left: not enough product changes to pay back.")
    else:
        add("setup", "Setup reduction", f"Done (€{setup:,.0f})", "ok", "Already bought.")
    # capacity
    full = cl.get("line_full_days_last_5", 0)
    if left < 20:
        add("capacity", "Capacity", "Don't buy", "ok", f"Only {left} days left: it can't pay back.")
    elif full >= 4 and proj - 1_000_000 > -1_000_000 and snap["finished_goods_gauge"] != "TOO HIGH":
        add("capacity", "Capacity", "BUY +€1M (ZFB50)", "act",
            f"Line was full {full} of the last 5 days. ≈ €{cl['capacity_extra_profit']:,.0f} extra profit ≈ "
            f"€{cl['capacity_score_effect'] / 1e6:,.1f}M of score, and the day-80 rating stays AAA+.")
    elif full >= 4:
        add("capacity", "Capacity", "Wait", "watch", cl["verdict"])
    else:
        add("capacity", "Capacity", "Don't buy", "ok",
            f"Line full only {full} of the last 5 days: fill the line you have first (factory use {snap['factory_use_3d'] or 0:.0%}).")
    # loan
    if loan <= 0:
        add("loan", "Loan", "Nothing owed", "ok", "")
    elif spare >= 250_000 and not any(m["key"] == "capacity" and m["level"] == "act" for m in moves):
        amt = int(spare // 250_000 * 250_000)
        add("loan", "Loan", f"REPAY €{min(amt, loan):,.0f} (ZFB50)", "do",
            f"Cash €{cash:,.0f}, keep ≈ €{cushion:,.0f} for materials. Saves interest only; the rating doesn't change.")
    else:
        add("loan", "Loan", "Keep the cash", "ok",
            f"Cash €{cash:,.0f} vs ≈ €{cushion:,.0f} needed for materials" + (" (capacity pays more)." if spare else "."))
    # marketing
    gauge = snap["finished_goods_gauge"]
    if st.day >= r.total_days - 3:
        add("marketing", "Marketing (ZADS)", "Stop all", "ok", "Ads in the last days don't pay back.")
    elif gauge in ("TOO HIGH", "TOO MUCH FOR DAYS LEFT"):
        add("marketing", "Marketing (ZADS)", "TEST €5–10k on the slowest product", "do",
            "Stock is piling up: try one product in one region for 5 days at a steady price. Keep it only if extra boxes × "
            "margin beat the spend (≈ 1,750 boxes per €10k).")
    elif (snap["factory_use_3d"] or 0) > 0.9 and gauge in ("IN BAND", "TOO LOW"):
        add("marketing", "Marketing (ZADS)", "Don't spend", "ok", "You sell everything you make: ads would only add cost.")
    else:
        add("marketing", "Marketing (ZADS)", "Optional test", "watch", mk["how_to_test"])
    # rating
    if st.day > 20 and proj < -1_000_000:
        add("rating", "Credit rating", "AT RISK", "act",
            f"Debt loading heads for −€{-proj / 1e6:,.1f}M on day {r.total_days} (AAA+ needs above −€1M): no capacity, "
            "keep profit up.")
    level = "act" if any(m["level"] == "act" for m in moves) else ("do" if any(m["level"] == "do" for m in moves) else "ok")
    return engine._py({"day": st.day, "cash": cash, "loan": loan, "cushion": cushion, "moves": moves, "level": level})


engine.TOOLS["money_moves"] = (money_moves, "When to repay the loan, buy capacity or setup reduction, spend on marketing, "
                               "and whether the credit rating is at risk. One verdict each with the numbers.")
