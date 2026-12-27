"""The daily status report: one page, plain words, for the team (and saved to history/reports/)."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

from . import engine
from .model import GameState


def _eur(x):
    return "—" if x is None else f"€{x:,.0f}"


def status_report(st: GameState) -> str:
    snap = engine.snapshot(st)
    al = engine.daily_alerts(st)
    pa = engine.price_advice(st)["products"]
    pp = engine.purchase_plan(st)
    tp = engine.transfer_plan(st)
    cr = engine.carbon_report(st)
    ds = engine.disruption_status(st)
    L = [f"# Team {st.team} status: day {st.day} (round {st.round}, day {st.day_in_round})",
         f"*{snap['data']} · generated {datetime.now():%H:%M} · advisory only: people make every SAP entry*", ""]
    L += ["## Headline",
          f"- Valuation {_eur(snap['valuation'])} · profit {_eur(snap['profit'])} · cash {_eur(snap['cash'])} · "
          f"rating {snap['rating'] or '—'}",
          f"- Sold today {snap['units_sold_today']:,.0f} units ({_eur(snap['revenue_today'])}); 3-day average "
          f"{snap['units_per_day_3d']:,}/day",
          f"- Stock {snap['total_stock']:,} of 4,000 free units"
          + (f" (overflow {_eur(snap['overflow_cost_per_day'])}/day)" if snap['overflow_cost_per_day'] else ""),
          f"- Carbon tax €{snap['carbon_tax_per_kg']:.2f}/kg · €1 of profit ≈ €{snap['valuation_per_euro_profit']} of valuation",
          ""]
    L += ["## To do now"] + [f"- **{a['level'].upper()}** {a['text']}" for a in al] + ([""] if al else ["- Nothing urgent.", ""])
    L += ["## Prices (VK32, channel 16): target = full cost + the same euros on every product",
          "| Product | Price | Full cost | Target | Demand/day | Profit/day | Signal | New |", "|---|---|---|---|---|---|---|---|"]
    for x in pa:
        L.append(f"| {x['name']} | €{x['price']:.2f} | €{x['floor']:.2f} | €{x['target_price']:.2f} | {x['demand_per_day']:.0f} | "
                 f"{_eur(x['profit_per_day'])} | {x['signal']} | €{x['new_price']:.2f} |")
    L += ["", "## Buying (MD61 → MD01 → ME59N)", f"- {pp['why']} Vendor plan: {pp['vendor_plan']['best']}."]
    L += [f"- {x['name']}: target {x['md61_target']} (stock {x['stock_now']}, on order {x['on_order']}, orders {x['order_qty']})"
          for x in pp["rows"]]
    if pp["trimmed_to_fit_storage"]:
        L.append("- Trimmed to stay under 4,000 units: " + ", ".join(pp["trimmed_to_fit_storage"]))
    L += ["", f"## Transfers (ZMB1B, pull, every {tp['interval_days']} days)", "| Product | North | South | West |", "|---|---|---|---|"]
    L += [f"| {g['name']} | {g['N']} | {g['S']} | {g['W']} |" for g in tp["grid"]]
    L += [f"- Central-warehouse sales: {tp['central_sales']['advice']}", "",
          "## Carbon", f"- {cr['source']}: {cr['kg_last_5_days']:,} kg in 5 days (≈ {_eur(cr['tax_last_5_days'])} tax)"
          + (f", {cr['kg_per_unit_sold']} kg per unit sold" if cr['kg_per_unit_sold'] else ""), ""]
    L += ["## Disruptions"] + ([f"- {c['active']}" for c in ds["active"]] or ["- None entered."])
    L += [f"- Detected: {e['text']}" for e in ds["detected"]]
    return "\n".join(L) + "\n"


def save_report(st: GameState, folder: Path) -> Path:
    folder = Path(folder) / "reports"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"day_{st.day:02d}_status.md"
    path.write_text(status_report(st), encoding="utf-8")
    return path
