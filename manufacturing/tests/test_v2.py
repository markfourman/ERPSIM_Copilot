"""Tests for the v2 modules: conditions (auto-detect), strategy picker, day-1 plan, alerts, review, market.
The history/ games are used when present (they ship with the team's copy, not the public repo)."""
from pathlib import Path

import pandas as pd
import pytest

from copilot import alerts, conditions, dayone, engine, market, review, strategy
from copilot.config import Settings, default_recipe
from copilot.model import GameState
from copilot.odata import ExcelSource, clean, cut_to_day
from tests.test_engine import frames

HIST = Path(__file__).resolve().parent.parent / "history"
CHAMP = HIST / "2026-11-06_championship_418_2nd_217.7M.xlsx"
FULL = HIST / "client416_raisin_only_test_103.3M_all_tables.xlsx"


def test_default_recipe_matches_game_bom():
    assert default_recipe("1kg Nut Muesli") == {"Oats": 0.6, "Wheat": 0.2, "Nuts": 0.2, "Large Box (1kg)": 1, "Large Bag (1kg)": 1}
    assert default_recipe("500g Original Muesli")["Oats"] == 0.4


def test_clean_drops_rows_that_arrived_twice():
    df = pd.DataFrame({"ID": [1, 1, 2], "QUANTITY": ["5", "5", "7"]})
    out = clean(df, "Sales")
    assert len(out) == 2 and out.QUANTITY.sum() == 12


def test_stock_falls_back_to_latest_inventory_day():
    fr = frames(days=10)
    fr["Inventory"] = fr["Inventory"][fr["Inventory"].SIM_ELAPSED_STEPS <= 9]   # the feed lags a day
    st = GameState(fr, Settings())
    assert st.day == 10 and st.stock("1kg Mixed Fruit Muesli") == 40000


def test_strategy_mix_and_batches():
    s = strategy.apply(Settings(), "core4")
    mix = strategy.core_mix(s)
    assert round(sum(mix.values()), 6) == 1
    assert strategy.split_batches(mix, 8) == {"1kg Mixed Fruit Muesli": 3, "1kg Nut Muesli": 2, "1kg Blueberry Muesli": 2,
                                              "500g Blueberry Muesli": 1}
    assert strategy.split_batches({"a": 0.9, "b": 0.1}, 3)["b"] == 1           # every core product gets a batch
    op = strategy.opening_prices(s, "500g Blueberry Muesli")
    assert set(op) == {12, 14} and op[14] > op[12]


def test_day_one_plan_numbers():
    s = strategy.apply(Settings(), "core4")
    d = dayone.day_one_plan(s)
    assert d["batches_total"] == 8 and d["ingredients_kg"] == 360000
    assert all(x["md61"] % 48000 == 0 for x in d["products"])
    assert d["sequence"][0]["product"] == "1kg Mixed Fruit Muesli" and len(d["sequence"]) == 8
    assert d["setup"]["worth_it"]


def test_alerts_and_brief():
    st = GameState(frames(days=20), Settings(), replay_day=20)
    al = alerts.daily_alerts(st)
    assert all(a["level"] in ("act", "do", "watch") for a in al)
    assert alerts.brief_line(al, 20).startswith("Day 20:")
    assert alerts.daily_alerts(GameState({}, Settings()))[0]["key"] == "start"


def test_every_tool_runs_v2():
    import copilot.agent  # noqa: F401 - registers every tool
    st = GameState(frames(days=20), Settings(), replay_day=20)
    for name, (fn, _) in engine.TOOLS.items():
        assert isinstance(fn(st), dict), name


@pytest.mark.skipif(not FULL.exists(), reason="history game not present")
def test_detect_reads_game_rules_and_bom():
    fr = ExcelSource(FULL).load()
    c = conditions.detect(fr, Settings())
    v = c["values"]
    assert v["capacity"] == 24000 and v["setup_hours"] == 5 and v["days_per_round"] == 20
    assert v["recipes"]["1kg Mixed Fruit Muesli"]["Raisins"] == 0.1
    s = conditions.apply(Settings(), c)
    assert s.recipe("1kg Nut Muesli")["Nuts"] == 0.2 and s.recipe_source("1kg Nut Muesli") == "game BOM (feed)"


@pytest.mark.skipif(not CHAMP.exists(), reason="history game not present")
def test_championship_review_matches_the_debrief():
    fr = ExcelSource(CHAMP).load()
    s = conditions.apply(Settings(), conditions.detect(fr, Settings()))
    assert s.rules.capacity == 25000                       # capacity bought: best day 25,000
    st = GameState(fr, s)
    rd = review.rounds(st)
    assert [round(r["profit"] / 1e4) for r in rd] == [103, 92, 273, 241]    # €1.03M, 0.92M, 2.73M, 2.41M
    assert rd[0]["idle_days"] == [1, 2] and rd[3]["idle_days"] == [79, 80]
    assert review.summary(st)["setup_hours"] == 170


@pytest.mark.skipif(not CHAMP.exists(), reason="history game not present")
def test_market_view_finds_round2_undercut():
    fr = cut_to_day(ExcelSource(CHAMP).load(), 35)
    st = GameState(fr, conditions.apply(Settings(), conditions.detect(fr, Settings(), 35)), replay_day=35)
    mv = market.market_view(st)
    dear = {x["product"]: x for x in mv["we_are_dearer_by_1_or_more"]}
    assert "500g Blueberry Muesli" in dear and dear["500g Blueberry Muesli"]["ours"] - dear["500g Blueberry Muesli"]["rivals"] > 2
    assert st.price_list("500g Blueberry Muesli")[14] == 7.5   # replay: what the channel paid, not the end-of-game list


DEC9 = HIST / "2026-12-09_class_game_417_2nd_119.5M.xlsx"


@pytest.mark.skipif(not DEC9.exists(), reason="history game not present")
def test_mrp_base_explains_the_dec9_orders():
    """Day 18: F11 typed 144,000 with base 96,000 -> MRP made one 48,000 order. Day 61: F01 typed 2,128 above base -> a
    16,000 minimum order (the stray small orders)."""
    fr = ExcelSource(DEC9).load()
    for day, name, base in ((17, "1kg Nut Muesli", 96000), (60, "500g Nut Muesli", 60370)):
        f = cut_to_day(fr, day)
        st = GameState(f, conditions.apply(Settings(), conditions.detect(f, Settings(), day)), replay_day=day)
        assert st.mrp_base(name) == base
