"""One-page status report in plain words (saved to history/reports/)."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

from . import demand, engine
from .model import GameState


def _m(x):
    return "—" if x is None else f"€{x:,.0f}"


def status_report(st: GameState) -> str:
    snap, pa, dp = engine.snapshot(st), engine.price_advice(st)["products"], demand.plan(st)
    cl = engine.capacity_vs_loan(st)
    L = [f"# Manufacturing status: day {st.day} (round {st.round}, day {st.day_in_round})",
         f"*generated {datetime.now():%H:%M} · advisory only: people make every SAP entry*", "",
         "## Headline",
         f"- Valuation {_m(snap['valuation'])} · profit {_m(snap['profit'])} · cash {_m(snap['cash'])} · rating {snap['rating'] or '—'}",
         f"- Finished goods {snap['finished_goods']:,} boxes: {snap['finished_goods_gauge']} · storage {_m(snap['storage_cost_per_day'])}/day",
         f"- Sold/day {snap['sold_per_day_3d']:,} · made/day {snap['made_per_day_3d']:,}", "",
         "## Make next (CO41)", f"- {dp['action']}"]
    nxt = dp["checkpoints"]["next"]
    L += [f"- Next MD61 checkpoint: day {nxt}" if nxt else "- No more MD61 checkpoints.", "",
          "## Forecast numbers (MD61, whole 48,000 batches)", "| Product | Stock | Queued | New batches | Type in MD61 |", "|---|---|---|---|---|"]
    L += [f"| {x['code']} {x['product']} | {x['stock']:,.0f} | {x['queued']:,.0f} | {x['new_batches']} | {x['md61_number'] or '—'} |" for x in dp["rows"]]
    L += ["", "## Prices (VK32)", "| Product | Signal | Now → New (ch.12) | Why |", "|---|---|---|---|"]
    L += [f"| {x['code']} | {x['signal']} | {x['current_prices'].get(12, x['current_prices'].get('12', '—'))} → {x['new_prices'].get(12, x['new_prices'].get('12', '—')) if x['new_prices'] else '—'} | {x['why']} |" for x in pa]
    L += ["", "## Money", f"- {cl['verdict']}"]
    return "\n".join(L) + "\n"


def save_report(st: GameState, folder: Path) -> Path:
    folder = Path(folder) / "reports"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"day_{st.day:02d}_status.md"
    path.write_text(status_report(st), encoding="utf-8")
    return path
