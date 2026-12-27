"""Rules on a SIMULATED game (copilot/simulator.py).  Run:  pytest -q"""
import pandas as pd
import pytest

from copilot import engine
from pathlib import Path

from copilot.config import Settings, load_settings
from copilot.model import GameState
from copilot.schema import canon, product_key, region_of, resolve, team_from_code
from copilot.simulator import DEMO_DISRUPTIONS, simulate

ROOT_SAMPLES = Path(__file__).resolve().parents[1] / "sample_data"


@pytest.fixture(scope="module")
def game():
    return simulate(seed=7)


def settings(dis=True):
    s = Settings()
    s.disruptions = list(DEMO_DISRUPTIONS) if dis else []
    return s


def test_parsers():
    assert team_from_code("EE-T01") == "E" and team_from_code("EE") == "E" and team_from_code("E100") == "E" and team_from_code("E4") == "E"
    assert product_key("AA-T04") == "T04" and product_key(None, "Ice Cream") == "T06"
    assert region_of("NO") == "N" and region_of("West") == "W" and region_of(None, "03S") == "S"


def test_column_aliases_and_overrides():
    df = pd.DataFrame(columns=["SIM_ELAPSED_STEPS", "Material", "QTY_SOLD"])
    s = Settings()
    s.columns = {"Sales": {"qty": "QTY_SOLD"}}
    cols = resolve(df, "Sales", s.columns)
    assert cols["day"] == "SIM_ELAPSED_STEPS" and cols["material"] == "Material" and cols["qty"] == "QTY_SOLD"


def test_older_carbon_table_name_is_found(game):
    frames = dict(game.own())
    frames["Carbon_Operations"] = frames.pop("Carbon_Emissions")
    tables, report = canon(frames, settings())
    assert report["Carbon_Emissions"]["source"] == "Carbon_Operations" and not tables["Carbon_Emissions"].empty


def test_own_team_filter_during_breach(game):
    own = GameState(game.own(), settings(), replay_day=30)
    allv = GameState(game.frames, settings(), replay_day=30)
    assert allv.breach and not own.breach
    assert allv.sold(days=30) == own.sold(days=30)
    assert allv.stock_now() == own.stock_now()


def test_prices_never_below_floor(game):
    for day in (2, 8, 15, 22, 33, 47):
        st = GameState(game.own(), settings(), replay_day=day)
        for x in engine.price_advice(st)["products"]:
            assert x["new_price"] >= x["floor"] - 0.01, (day, x["name"])


def test_demand_ignores_sold_out_days(game):
    st = GameState(game.own(), settings(), replay_day=25)
    for k in ("T01", "T04"):
        d = st.demand(k)
        assert d["units_per_day"] > 0 and d["days_used"] >= 3


def test_transfer_plan_and_gridlock(game):
    s = settings(dis=False)
    st = GameState(game.own(), s, replay_day=20)
    tp = engine.transfer_plan(st)
    assert tp["interval_days"] == s.rules.transfer_interval
    assert all(isinstance(g[r], int) and g[r] >= 0 for g in tp["grid"] for r in "NSW")
    s.disruptions = [{"type": "hub_gridlock"}]
    tp2 = engine.transfer_plan(GameState(game.own(), s, replay_day=20))
    assert tp2["interval_days"] == s.rules.transfer_interval + 1


def test_purchase_plan_respects_storage(game):
    st = GameState(game.own(), settings(), replay_day=24)
    pp = engine.purchase_plan(st)
    for x in pp["rows"]:
        assert x["order_qty"] >= 0 and x["md61_target"] >= x["order_qty"]
    if pp["trimmed_to_fit_storage"]:
        peak = sum(max(0, x["stock_now"] + x["on_order"] + x["order_qty"] - x["demand_per_day"] * x["lead_days"])
                   for x in pp["rows"])
        assert peak <= st.s.logistics.storage_free + 5


def test_flood_and_breach_detection(game):
    ev = engine.detect_events(GameState(game.own(), settings(), replay_day=41))
    assert any(e["type"] == "flash_flood" and e["warehouse"] == "03N" for e in ev)
    ev2 = engine.detect_events(GameState(game.frames, settings(), replay_day=12))
    assert any(e["type"] == "data_breach" for e in ev2)


def test_competitor_report(game):
    cr = engine.competitor_report(GameState(game.frames, settings(), replay_day=30))
    assert cr["available"] and cr["teams_count"] == 6 and cr["countermeasures"]
    assert {p["product"] for p in cr["products"]} == {"T01", "T02", "T03", "T04", "T05", "T06"}
    none = engine.competitor_report(GameState(game.own(), settings(), replay_day=30))
    assert not none["available"]


def test_day_one_advice(game):
    al = engine.daily_alerts(GameState(game.own(), settings(), replay_day=1))
    assert al[0]["key"] == "day1"


def test_every_tool_returns_json_safe_dicts(game):
    import json
    st = GameState(game.frames, settings(), replay_day=18)
    for name, (fn, _) in engine.TOOLS.items():
        json.dumps(fn(st))


def test_breach_survives_unknown_carbon_column():
    """Regression (Nov 25): a carbon table whose kg column isn't recognised crashed the Competitors tab."""
    from copilot.odata import ExcelSource
    f = ExcelSource(ROOT_SAMPLES / "demo_game_ALL_TEAMS_breach.xlsx").load()
    f["Carbon_Emissions"] = f["Carbon_Emissions"].rename(columns={"TOTAL_CO2_EMISSIONS": "SOMETHING_ELSE"})
    st = GameState(f, load_settings())
    r = engine.competitor_report(st)
    assert r["available"] and all(t.get("kg_per_unit") is None for t in r["teams"])
    assert "wasn't recognised" in engine.carbon_report(st)["source"]


def test_real_company_codes_and_carbon_names():
    """Real feed (practice Nov 25 2026): company codes like C4, carbon kg in TOTAL_CO2E_EMISSIONS."""
    assert team_from_code("C4") == "C" and team_from_code("CC-T01") == "C" and team_from_code("EE") == "E"
    from copilot.odata import ExcelSource
    f = ExcelSource(ROOT_SAMPLES / "demo_game_ALL_TEAMS_breach.xlsx").load()
    ce = f["Carbon_Emissions"].rename(columns={"TOTAL_CO2_EMISSIONS": "TOTAL_CO2E_EMISSIONS",
                                               "SIM_ELAPSED_STEP": "SIM_ELAPSED_STEPS"})
    ce["COMPANY_CODE"] = ce["COMPANY_CODE"].str[0] + "4"
    f["Carbon_Emissions"] = ce
    st = GameState(f, load_settings())
    assert sorted(st.teams) == ["A", "B", "C", "D", "E", "F"]
    assert all(t.get("kg_per_unit") for t in engine.competitor_report(st)["teams"] if t["units_per_day"])


def test_warns_when_game_cost_is_above_price():
    """Regression (practice Nov 25): Cheese sold under the game's own cost and the co-pilot said 'healthy margin'."""
    from copilot.odata import ExcelSource
    f = ExcelSource(ROOT_SAMPLES / "demo_game_team_C.xlsx").load()
    s = f["Sales"].copy()
    m = s["MATERIAL_NUMBER"] == "CC-T04"
    s.loc[m, "COST"] = s.loc[m, "NET_VALUE"] * 1.10          # the game says each Cheese costs 10% more than its price
    f["Sales"] = s
    st = GameState(f, load_settings())
    ch = [x for x in engine.price_advice(st)["products"] if x["product"] == "T04"][0]
    assert ch["signal"] in ("FLOOR", "THIN") and ch["new_price"] > ch["price"]
    assert "game's own cost" in ch["cost_source"]
    assert any(a["key"] in ("floor:T04", "thin:T04") for a in engine.daily_alerts(st))


def test_never_suggests_price_under_cost_plus_margin(game):
    st = GameState(game.own(), Settings())
    for x in engine.price_advice(st)["products"]:
        if x["signal"] in ("LOWER", "HOLD", "TEST", "RAISE"):
            assert x["new_price"] >= x["lowest_ok_price"] - 0.01 or x["new_price"] == x["price"]
