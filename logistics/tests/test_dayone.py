"""Day-1 plan, V04/V08 decision, not-selling prices and the market check (Nov 28)."""
from pathlib import Path

import pytest

from copilot import dayone, engine
from copilot.config import load_settings
from copilot.model import GameState
from copilot.odata import ExcelSource, cut_to_day

ROOT = Path(__file__).resolve().parents[1]
G4 = ROOT / "history" / "game4_nov27_pm.xlsx"


def settings(team="C"):
    s = load_settings()
    s.rules.team = team
    s.rules.tax_by_round = [0.10, 0.15, 0.20, 0.25, 0.30]
    return s


def test_day_one_plan_is_shaped_to_demand_and_fits_storage():
    d = dayone.day_one_plan(settings(), regions="practice")
    p = {x["name"]: x for x in d["products"]}
    assert d["peak_after_delivery"] <= 4000
    assert p["Milk"]["mrp_orders"] == max(x["mrp_orders"] for x in d["products"])      # Milk first
    assert p["Cream"]["mrp_orders"] <= 40                                               # 300 units already ~9 days
    assert p["Milk"]["N"] > p["Milk"]["S"] and p["Yoghurt"]["S"] > p["Yoghurt"]["N"] and p["Cheese"]["W"] > p["Cheese"]["N"]
    assert len({x["mrp_orders"] for x in d["products"]}) > 2                            # never a flat amount
    assert d["vendor"]["all_v04"] and d["vendor"]["v08_extra_eur"] > 1000
    assert [s_[0] for s_ in d["steps"]][1].startswith("Vendor")                         # vendor before MRP


def test_new_market_defaults_to_hedged_regions_and_reads_the_starting_stock():
    """Dec 1: the 'new' market had the practice pattern again; hedge misplaced 8% of day-1 stock, even thirds 20%."""
    s = settings()
    assert s.rules.new_market and dayone.default_regions(s) == "hedge"
    h = {x["name"]: x for x in dayone.day_one_plan(s)["products"]}
    assert h["Milk"]["N"] > h["Milk"]["W"] > 0 and h["Cheese"]["W"] > h["Cheese"]["N"]
    d = dayone.day_one_plan(s, mix="stock", regions="even", start_stock={"T01": 600, "T02": 600, "T03": 600, "T04": 400,
                                                                         "T05": 400, "T06": 400})
    p = {x["name"]: x for x in d["products"]}
    assert p["Cream"]["demand_per_day"] == p["Milk"]["demand_per_day"]          # demand follows the stock
    assert p["Milk"]["N"] == p["Milk"]["S"] and d["peak_after_delivery"] <= 4000
    s.rules.new_market = False
    assert dayone.default_regions(s) == "practice"


def test_day_one_questions_change_the_plan():
    base = {x["name"]: x for x in dayone.day_one_plan(settings(), regions="practice")["products"]}
    milk = {x["name"]: x for x in dayone.day_one_plan(settings(), mix="milk", regions="practice")["products"]}
    even = {x["name"]: x for x in dayone.day_one_plan(settings(), regions="even")["products"]}
    assert milk["Milk"]["demand_per_day"] > base["Milk"]["demand_per_day"]
    assert milk["Cheese"]["demand_per_day"] < base["Cheese"]["demand_per_day"]
    assert even["Milk"]["N"] == even["Milk"]["S"] == even["Milk"]["W"]


def test_vendor_decision_flips_only_at_very_high_tax():
    s = settings()
    s.rules.tax_by_round = [10.0]          # V08 saves 0.4 kg a unit but its trip is 300 kg heavier
    st = GameState({}, s)
    assert not engine.vendor_decision(st)["all_v04"]
    assert engine.vendor_decision(GameState({}, settings()))["lowest_break_even_tax"] > 2.0


@pytest.mark.skipif(not G4.exists(), reason="game 4 file not here")
def test_cheese_not_selling_gets_lowered_and_skipped_in_the_po():
    """Game 4: our Cheese reached the regions on day 3 and sold nothing until day 12; the old app said HOLD."""
    fr = ExcelSource(G4).load()
    st = GameState(cut_to_day(fr, 6, 10), settings(), replay_day=6)
    stuck = engine.stuck_products(st)
    assert "T04" in stuck and stuck["T04"]["days"] >= 3
    ch = next(x for x in engine.price_advice(st)["products"] if x["product"] == "T04")
    assert ch["signal"] == "LOWER" and ch["not_selling"] and ch["new_price"] < ch["price"]
    row = next(x for x in engine.purchase_plan(st)["rows"] if x["product"] == "T04")
    assert row["not_selling"] and row["order_qty"] == 0
    assert any(a["key"] == "stuck:T04" for a in engine.daily_alerts(st))


@pytest.mark.skipif(not G4.exists(), reason="game 4 file not here")
def test_market_check_same_market_vs_swapped_regions():
    fr = ExcelSource(G4).load()
    st = GameState(cut_to_day(fr, 23, 10), settings(), replay_day=23)
    mc = engine.market_check(st)
    assert mc["available"] and mc["verdict"].startswith("Same pattern")
    assert all(r["market avg €"] for r in mc["rows"])
    # the same game with North and West swapped = a market that differs from practice
    loc, area = {"03N": "03W", "03W": "03N"}, {"North": "West", "West": "North"}
    sw = {}
    for n, df in fr.items():
        if df is not None and not df.empty:
            df = df.copy()
            if "STORAGE_LOCATION" in df:
                df["STORAGE_LOCATION"] = df["STORAGE_LOCATION"].astype(str).map(lambda x: loc.get(x, x))
            if "AREA" in df:
                df["AREA"] = df["AREA"].map(lambda x: area.get(x, x))
        sw[n] = df
    st2 = GameState(cut_to_day(sw, 23, 10), settings(), replay_day=23)
    mc2 = engine.market_check(st2)
    assert mc2["verdict"].startswith("Different") and any(n["level"] == "do" for n in mc2["notes"])
    # and the demand model moves Milk's split toward the market (West now)
    plain = GameState(cut_to_day(fr, 23, 10), settings(), replay_day=23).demand_model
    moved = st2.demand_model
    assert moved.info[("T01", "W")]["split"] == "practice + market"
    assert moved.info[("T01", "W")]["prior_at_list"] > plain.info[("T01", "W")]["prior_at_list"]


def test_no_market_table_no_crash():
    st = GameState({}, settings())
    assert engine.market_check(st)["available"] is False
    assert engine.stuck_products(st) == {}


G5 = ROOT / "history" / "game5_nov30_pm.xlsx"


@pytest.mark.skipif(not G5.exists(), reason="game 5 file not here")
def test_game5_valuation_bill_and_po_cycle():
    """Game 5 (Nov 30): valuation dips every 5 days (carbon tax + main-warehouse fees booked at once); the winner
    placed 6 POs of ~1,840 units at ~260 units/day."""
    fr = ExcelSource(G5).load()
    s = settings("A")
    st = GameState(cut_to_day(fr, 15, 10), s, replay_day=15)
    ve = engine.valuation_explain(st)
    assert ve["billed_today"] and ve["bill_eur"] == 4195               # Financial_Postings day 15: 895 + 3,150 + 75 + 75
    assert ve["per_day_factor"] == 800
    assert any(a["key"] == "bill" for a in engine.daily_alerts(st))
    full = GameState(fr, s)
    assert [g["days"] for g in engine.truck_gaps(full)] == [8, 5, 8]
    cyc = [GameState(cut_to_day(fr, d, 10), s, replay_day=d).po_cycle for d in (30, 40, 46)]
    assert all(4 <= c <= 8 for c in cyc) and max(cyc) >= 5


def test_po_cycle_follows_demand():
    s = settings()
    assert GameState({}, s).po_cycle == 4                       # ~515 units/day at the targets
    s.rules.po_auto = False
    s.rules.po_cycle_days = 7
    assert GameState({}, s).po_cycle == 7


D1 = ROOT / "history" / "dec1_world_practice.xlsx"


@pytest.mark.skipif(not D1.exists(), reason="Dec 1 file not here")
def test_dec1_break_check_flags_the_north_stock_before_the_flood():
    """Dec 1 (Team E): the flood on day 21 scrapped €39,820 of North stock, much of it not selling there."""
    fr = ExcelSource(D1).load()
    st = GameState(cut_to_day(fr, 19, 10), settings("E"), replay_day=19)
    bc = engine.break_check(st)
    assert bc["days_to_break"] == 1 and bc["days_of_stock"] > 7
    assert any(p["region"] == "North" and p["name"] == "Yoghurt" for p in bc["parked"])
    assert any(a["key"] == "break" and a["level"] == "act" for a in engine.daily_alerts(st))
