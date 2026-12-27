"""Dec 2 friendly (we were Team C, all six teams in the export). Run:  pytest -q

Two bugs seen in the game, and what the export shows:
- Live mode during the Data Breach showed 5,922 units of stock on day 30 (really 2,961): the valuation table has one
  row per team per day, so "the last n rows" were n copies of the same day and day 30 was downloaded twice.
- The chat said "0 days over 4,000" from today's stock alone. Team C really started days 11 and 12 over 4,000
  (4,653 and 4,270) and paid €300 + 1,000 kg.
Disruptions: Flash Flood West and Hub Gridlock from day 21, Supplier hit at V04 from round 5 (+2.5 kg/unit, +200 kg
per delivery), Data Breach.
"""
import re
from pathlib import Path

import pandas as pd
import pytest

from copilot import engine
from copilot.agent import SYSTEM
from copilot.config import Settings
from copilot.live import LiveFeed
from copilot.memory import team_for_file
from copilot.model import GameState
from copilot.odata import ExcelSource, ODataSource, cut_to_day

HIST = Path(__file__).resolve().parents[1] / "history"
DEC2 = HIST / "dec2_friendly_ai_team_c.xlsx"
pytestmark = pytest.mark.skipif(not DEC2.exists(), reason="Dec 2 export not in history/")

_cache = {}


def frames():
    if "f" not in _cache:
        _cache["f"] = ExcelSource(DEC2).load()
    return _cache["f"]


def state(team, day=None, disruptions=None, fr=None):
    s = Settings()
    s.rules.team = team
    s.disruptions = list(disruptions or [])
    if day is None:
        return GameState(fr or frames(), s)
    return GameState(fr or cut_to_day(frames(), day, 10), s, replay_day=day)


class BreachServer(ODataSource):
    """Answers like the real OData server during a Data Breach: every team's rows, $top counts ROWS (not days),
    and the Inventory row for tomorrow is already there."""

    def __init__(self, all_frames, today):
        super().__init__("https://fake/odata", "u", "p")
        self.all, self.today = all_frames, today

    def entity_sets(self):
        return []

    def rows(self, entity, params=None, timeout=None):
        df = self.all.get(entity)
        if df is None or df.empty:
            return []
        if "SIM_ELAPSED_STEPS" in df:
            last = self.today + (1 if entity == "Inventory" else 0)
            df = df[df["SIM_ELAPSED_STEPS"] <= last]
        params = params or {}
        f = params.get("$filter")
        if f:
            r_, s_ = re.findall(r"eq '?(\d+)'?", f)
            df = df[(df["SIM_ROUND"] == int(r_)) & (df["SIM_STEP"] == int(s_))]
        if "$orderby" in params:
            df = df.sort_values(["SIM_ROUND", "SIM_STEP"], ascending=False, kind="stable")
        if "$top" in params:
            df = df.head(int(params["$top"]))
        return df.to_dict("records")


def test_live_breach_downloads_each_day_once():
    srv = BreachServer(frames(), 29)
    feed = LiveFeed(srv)
    feed.check()
    srv.today = 30
    assert feed.check()
    days, _ = srv.recent(2)
    assert [d.day for d in days] == [29, 30]
    inv = feed.frames["Inventory"]
    assert not inv.duplicated(subset=["ID"]).any()
    cv = feed.frames["Company_Valuation"]
    assert (cv["SIM_ELAPSED_STEPS"] == 30).sum() == 6            # all six teams' rows for day 30
    st = state("C", 30, fr=cut_to_day(feed.frames, 30, 10))
    assert round(st.total_stock()) == 2961


def test_rows_sent_twice_are_counted_once():
    fr = dict(cut_to_day(frames(), 30, 10))
    for t in ("Sales", "Inventory", "Stock_Transfers", "Carbon_Emissions"):
        d = fr[t]
        fr[t] = pd.concat([d, d[d["SIM_ELAPSED_STEPS"] == 30]], ignore_index=True)
    st = state("C", 30, fr=fr)
    assert round(st.total_stock()) == 2961                       # the app showed 5,922
    assert st.repeats.get("Inventory") == 144
    assert any("sent twice" in n for n in st.detected["notes"])
    assert state("C", 30).repeats == {}
    # no row ids at all: stock is still counted once (one opening balance per day x warehouse x product). Sales has
    # no safe key (real exports repeat order + line item), so the live download itself must not repeat a day.
    fr2 = dict(cut_to_day(frames(), 30, 10))
    d = fr2["Inventory"].drop(columns=["ID", "ROW_ID"])
    fr2["Inventory"] = pd.concat([d, d[d["SIM_ELAPSED_STEPS"] == 31 - 1]], ignore_index=True)
    assert state("C", 30, fr=fr2).opening() == 3328


def test_stock_history_counts_days_over_4000():
    h = engine.stock_history(state("C"))
    assert h["days_over_free"] == [11, 12]
    assert (h["peak_units"], h["peak_day"]) == (4653, 11)
    assert h["overstock_paid_eur"] == 300 and h["overstock_kg"] == 1000
    assert "day 11 (4,653)" in h["text"]
    a = engine.stock_history(state("A"))
    assert len(a["days_over_free"]) == 7 and a["peak_units"] == 4797
    ov = engine.overview(state("C"))
    assert ov["kpis"]["days_over_4000"] == 2 and ov["stock_history"]["peak_day"] == 11
    snap = engine.snapshot(state("C", 20))
    assert snap["stock_peak_so_far"] == 4653 and snap["days_started_over_4000_so_far"] == 2
    assert "stock_history" in engine.TOOLS
    assert "Never infer the past" in SYSTEM


def test_disruptions_found_in_the_feed():
    st = state("C")
    f = {(e["type"], e.get("vendor")): e for e in st.detected["found"]}
    fl = f[("flash_flood", None)]
    assert fl["warehouse"] == "03W" and fl["day"] == 21 and abs(fl["eur"] - 29573) < 2
    assert f[("hub_gridlock", None)]["day"] == 21
    sup = f[("supplier", "V04")]
    assert sup["day"] == 46 and sup["kg_unit"] == 2.5 and sup["kg_po"] == 200
    assert ("carbon_decree", None) not in f and ("cold_spell", None) not in f


def test_flood_loss_counts_as_a_disruption_cost():
    dc = engine.disruption_costs(state("C"))
    rows = {r["disruption"]: r for r in dc["rows"]}
    assert rows["Flash Flood (stock lost)"]["eur"] == 29573 and dc["stock_lost_eur"] == 29573
    assert dc["total_eur"] == dc["carbon_eur"] + 29573


def test_day30_po_advice_with_true_stock():
    ap = engine.action_plan(state("C", 30, [{"type": "hub_gridlock", "round": 3}]))
    po = ap["MD61_then_MD01_then_ME59N"]
    assert isinstance(po, list) and sum(x["MRP_will_order"] for x in po) > 1500   # the bug said "skip"


def test_vendor_split_is_explained():
    hit = [{"type": "supplier", "vendor": "V04", "round": 5}, {"type": "hub_gridlock", "round": 3}]
    vd = engine.vendor_decision(state("C", 43, hit))
    assert vd["all_v04"] and "second PO" not in vd["why"]        # at +2.5 kg V04 wins on every row too
    big = [{**hit[0], "kg_unit": 5.0, "kg_po": 400.0}, hit[1]]     # the Dec 1 size: Milk/Yoghurt rows say V08
    vd = engine.vendor_decision(state("C", 43, big))
    assert vd["all_v04"] and "second PO" in vd["why"] and "Milk" in vd["why"]
    assert "cheaper per unit" in vd["rows"][0]
    st = state("C", 43, hit)
    assert st.p.unit_kg["V04"]["T01"] == pytest.approx(1.2 + 2.5)   # V04 default = the size measured on Dec 2


def test_flood_break_warnings():
    keys = lambda d: {a.get("key") or a.get("id") for a in engine.daily_alerts(state("C", d))}
    assert "break_main" in keys(10)          # 4,057 units in 03 on the last day of round 1
    assert "po_break" in keys(19)            # a PO landing day 20-21
    assert "break_main" not in keys(5)


def test_history_summaries_use_our_team():
    assert team_for_file(DEC2, "E") == "C"
    assert team_for_file(Path("dec1_evening_disruptions.xlsx"), "C") == "A"
    assert team_for_file(Path("my_game_team_b.xlsx"), "C") == "B"
    assert team_for_file(Path("whatever.xlsx"), "D") == "D"
