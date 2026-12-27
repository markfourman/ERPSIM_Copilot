"""Team memory: your own notes (memory/private/*.md) + short summaries of past games (history/*.xlsx).

Nothing here ships with the public repo: every team brings its own strategy and past data.
"""
from __future__ import annotations

import copy
import json
import re
from pathlib import Path

import pandas as pd

from .config import PRODUCT_KEYS, Settings
from .odata import ExcelSource

MAX_CHARS = 40000


def load_notes(folder: Path) -> str:
    folder = Path(folder)
    if not folder.exists():
        return "(no team memory found: add .md files to memory/private/)"
    parts = [f"## {f.stem}\n{f.read_text(encoding='utf-8').strip()}"
             for f in sorted(folder.glob("*.md")) + sorted(folder.glob("*.txt"))]
    return ("\n\n".join(parts) or "(memory folder is empty)")[:MAX_CHARS]


# Our team letter in the bundled exports (all-teams exports would otherwise be read as today's team).
OUR_TEAM_IN_FILE = {"rehearsal1_nov25_am": "C", "rehearsal2_west_nov25_pm": "C", "game3_nov27_am": "C",
                    "game4_nov27_pm": "C", "game5_nov30_pm": "A", "dec1_world_practice": "E",
                    "dec1_evening_disruptions": "A", "dec2_friendly_ai_team_c": "C", "dec3_practice_team_a": "A"}


def team_for_file(path: Path, default: str) -> str:
    stem = Path(path).stem.lower()
    if stem in OUR_TEAM_IN_FILE:
        return OUR_TEAM_IN_FILE[stem]
    m = re.search(r"team_?([a-h])(?:$|[^a-z])", stem)
    return m.group(1).upper() if m else default


def summarize_game(path: Path, settings: Settings) -> str:
    from .model import GameState

    frames = ExcelSource(path).load()
    team = team_for_file(path, settings.rules.team)
    if team != settings.rules.team:
        settings = copy.deepcopy(settings)
        settings.rules.team = team
    st = GameState(frames, settings)
    v = st.valuation_series()
    if v.empty:
        return f"{path.name}: no Company_Valuation data."
    last = v.iloc[-1]
    dpr = settings.rules.days_per_round
    lines = [f"### {path.stem} (we were Team {st.team})" + (" (SIMULATED demo game)" if st.demo else ""),
             f"Final day {int(last['day'])}: valuation €{last.get('valuation', 0):,.0f}, profit €{last.get('profit', 0):,.0f}."]
    if "profit" in v:
        prof = v.set_index("day")["profit"]
        by_round = []
        last_round = min(settings.rules.rounds, -(-int(last["day"]) // dpr))
        for rnd in range(1, last_round + 1):
            end = prof[prof.index <= rnd * dpr]
            start = prof[prof.index <= (rnd - 1) * dpr]
            if not end.empty:
                by_round.append(f"R{rnd} €{end.iloc[-1] - (start.iloc[-1] if not start.empty else 0):,.0f}")
        lines.append("Profit by round: " + ", ".join(by_round))
    h = st.price_history
    if not h.empty:
        g = h.groupby("product")[["qty", "value", "cost"]].sum()
        lines.append("Sales: " + "; ".join(f"{st.name(k)} {r.qty:,.0f} units at €{r.value / r.qty:.2f} "
                                           f"(gross margin {(r.value - r.cost) / r.value:.0%})"
                                           for k, r in g.iterrows() if r.qty > 0))
    po = st.t.get("Purchase_Orders")
    if po is not None and not po.empty and {"vendor", "qty"} <= set(po.columns) and po["qty"].sum() > 0:
        share = po.loc[po["vendor"].astype(str).str.upper() == "V08", "qty"].sum() / po["qty"].sum()
        n_po = po["po"].nunique() if "po" in po else len(po)
        lines.append(f"Buying: {n_po} POs, {share:.0%} of units from V08.")
    c = st.carbon
    sold_total = float(h["qty"].sum()) if not h.empty else 0.0
    if not c.empty and sold_total:
        top = c.groupby("activity")["kg"].sum().sort_values(ascending=False).head(3)
        lines.append(f"Carbon: {c['kg'].sum() / sold_total:.1f} kg CO2e per unit sold; biggest sources: "
                     + ", ".join(f"{a_} {kg:,.0f} kg" for a_, kg in top.items()) + ".")
    outs = sum(len(v_) for v_ in st.sold_out_days.values())
    lines.append(f"Region-product stock-out days: {outs}. Stock left at the end: {st.total_stock():,.0f} units.")
    if st.breach:
        lines.append(f"Feed had {len(st.teams)} teams (Data Breach).")
    return "\n".join(lines)


def load_history(folder: Path, settings: Settings) -> str:
    folder = Path(folder)
    if not folder.exists():
        return "(no past games: save a game from the sidebar, or drop exported workbooks into history/)"
    cache_file = folder / "_summaries.json"
    cache = json.loads(cache_file.read_text()) if cache_file.exists() else {}
    out = []
    for f in sorted(folder.glob("*.xlsx")):
        key = f"v2:{f.name}:{f.stat().st_mtime}"
        if key not in cache:
            try:
                cache[key] = summarize_game(f, settings)
            except Exception as e:
                cache[key] = f"{f.name}: could not read ({e})"
        out.append(cache[key])
    try:
        cache_file.write_text(json.dumps(cache, indent=1))
    except OSError:
        pass
    return ("\n\n".join(out) or "(history folder is empty)")[:MAX_CHARS]
