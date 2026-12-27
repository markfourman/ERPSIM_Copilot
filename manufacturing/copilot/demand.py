"""Demand planning (MD61): whole 48,000-box batches, checkpoint days, cut-offs."""
from __future__ import annotations

import math

from . import engine
from .model import GameState


def checkpoints(st: GameState) -> dict:
    """Checkpoints are judged on the day being played in SAP (sap_day = feed day + 1: the feed shows finished days)."""
    r = st.r
    dpr = st.dpr
    cps = [d for rd in range(r.rounds) for d in (rd * dpr + 1, rd * dpr + 6, rd * dpr + 11, rd * dpr + 16) if d <= r.last_forecast_day]
    now = st.sap_day
    nxt = next((d for d in cps if d >= now), None)
    return {"all": cps, "next": nxt, "days_to_next": None if nxt is None else nxt - now, "today_is": now in cps, "sap_day": now,
            "cutoffs": {"last forecast (MD61)": r.last_forecast_day, "last ME59N": r.last_po_day,
                        "last CO41": r.last_convert_day, "sell-down starts": r.sell_down_from, "game ends": r.total_days}}


def plan(st: GameState) -> dict:
    """MD61 numbers per product (sold this round + stock + open orders + N x 48,000) and the runway to day 80."""
    r = st.r
    pp = engine.production_plan(st)
    rows = []
    for x in pp["per_product"]:
        rate = max(x["sales_rate_used"], 1)
        left = max(0, r.total_days - st.day)
        need_to_end = rate * left
        have = x["stock"] + x["queued"]
        rows.append({**x, "boxes_needed_to_day80": round(need_to_end), "short_by": max(0, round(need_to_end - have)),
                     "batches_to_day80": max(0, math.ceil((need_to_end - have) / r.batch))})
    return {"checkpoints": checkpoints(st), "action": pp["action"], "brake": pp["production_brake"], "rows": rows,
            "materials_short": pp["materials_short"], "materials_arriving": pp["materials_arriving"]}


engine.TOOLS["demand_plan"] = (plan, "MD61 numbers per product (whole 48,000 batches), checkpoint days, cut-offs, boxes needed to day 80.")


# MD61 lists all 12 products in code order (F01 ... F06, F11 ... F16) with one column per month.
MD61_ORDER = ["F01", "F02", "F03", "F04", "F05", "F06", "F11", "F12", "F13", "F14", "F15", "F16"]


def md61_column(values: dict) -> tuple[str, str]:
    """{code: qty} -> 12 lines in MD61's row order (0 where no forecast), plus a caption of what each line is.
    Click the F01 cell in the month column and paste: SAP fills down the column."""
    by = {str(k).split("-")[-1]: v for k, v in values.items()}
    lines = [str(int(by[c])) if by.get(c) else "0" for c in MD61_ORDER]   # never blank: SAP drops blank lines
    return "\n".join(lines), " · ".join(f"{c} {int(by[c]):,}" if by.get(c) else f"{c} –" for c in MD61_ORDER)


def last_md61(st) -> dict:
    """Code -> the last MD61 quantity typed for it (Independent_Requirements logs each entry)."""
    ir = st.f.get("Independent_Requirements")
    if ir is None or ir.empty or "QUANTITY" not in ir:
        return {}
    x = ir[ir.SIM_ELAPSED_STEPS <= st.day].sort_values(["SIM_ELAPSED_STEPS", "ROW_ID"] if "ROW_ID" in ir else ["SIM_ELAPSED_STEPS"])
    return {str(m).split("-")[-1]: float(g.QUANTITY.iloc[-1]) for m, g in x.groupby("MATERIAL_NUMBER")}


def top_up(typed: dict, planned: dict, batch: int = 48000) -> dict:
    """MRP made planned orders smaller than a batch (sales use up the forecast; the data is a day old).
    New MD61 = what you typed + what's missing to reach the next whole batch. {code: new MD61} (unchanged where fine)."""
    out = {}
    for c in MD61_ORDER:
        t, q = float(typed.get(c) or 0), float(planned.get(c) or 0)
        if q > 0 and q % batch:
            out[c] = int(t + (batch - q % batch))
        else:
            out[c] = int(t)
    return out
