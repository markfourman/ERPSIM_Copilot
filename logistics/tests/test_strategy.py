"""The Nov 25 (2nd rehearsal) fixes: demand never zero, equal euro margins, no price chasing, stable Pull targets,
capacity-aware buying, the planner, the game review and the detected carbon tax.  Run:  pytest -q"""
import math
from pathlib import Path

import pandas as pd
import pytest

from copilot import engine, planner, review
from copilot.config import ORDER_SIZE, PRODUCT_KEYS, REGION_KEYS, Settings, load_settings
from copilot.model import GameState
from copilot.odata import ExcelSource
from copilot.simulator import simulate

ROOT_SAMPLES = Path(__file__).resolve().parents[1] / "sample_data"


@pytest.fixture(scope="module")
def game():
    return simulate(seed=7)


def test_demand_is_never_zero_and_starts_from_the_rehearsal_prior(game):
    st1 = GameState(game.own(), Settings(), replay_day=1)
    dm = st1.demand_model
    assert all(dm.rate(k, r) > 0 for k in PRODUCT_KEYS for r in REGION_KEYS)
    assert dm.info[("T01", "N")]["source"] in ("rehearsal prior", "mostly prior (few days of stock)")
    st = GameState(game.own(), Settings(), replay_day=25)
    assert all(st.demand_model.rate(k, r) > 0 for k in PRODUCT_KEYS for r in REGION_KEYS)


def test_demand_reacts_to_euros_the_same_for_every_product(game):
    st = GameState(game.own(), Settings(), replay_day=20)
    dm = st.demand_model
    for k in PRODUCT_KEYS:
        p = dm.list[k] + 2.0                       # inside the ±€10 band around list
        ratio = dm.rate(k, price=p + 1) / dm.rate(k, price=p)
        assert abs(ratio - math.exp(-st.r.eur_sensitivity)) < 1e-6
        far = dm.rate(k, price=dm.list[k] + 30) / dm.rate(k, price=dm.list[k] + 10)
        assert abs(far - 1.0) < 1e-9               # no extrapolation beyond ±€10


def test_targets_are_full_cost_plus_the_same_euros(game):
    st = GameState(game.own(), Settings(), replay_day=15)
    pa = engine.price_advice(st)
    adj = pa["targets"]["capacity_raise_eur"]
    for x in pa["products"]:
        assert abs(x["target_price"] - (x["true_cost"] + st.r.target_margin_eur + adj)) < 0.02


def test_day_one_sets_every_price_to_target(game):
    st = GameState(game.own(), Settings(), replay_day=1)
    for x in engine.price_advice(st)["products"]:
        assert x["signal"] == "SET" and abs(x["new_price"] - x["target_price"]) < 0.01


def test_stock_outs_never_push_a_price_above_target(game):
    """Nov 25: 'sold out in 2 regions' (really: never shipped there) made the app say RAISE every day."""
    for day in range(3, 48, 4):
        st = GameState(game.own(), Settings(), replay_day=day)
        for x in engine.price_advice(st)["products"]:
            if x["signal"] == "STRETCH":
                assert x["new_price"] <= x["target_price"] + 2.0 + 0.01
            else:
                assert x["new_price"] <= max(x["price"], x["target_price"]) + 0.01, (day, x["name"], x["signal"])


def test_moves_are_at_most_two_euros_unless_far_off_target(game):
    for day in (6, 14, 27, 39):
        st = GameState(game.own(), Settings(), replay_day=day)
        for x in engine.price_advice(st)["products"]:
            if x["signal"] in ("RAISE", "LOWER") and abs(x["target_price"] - x["price"]) <= 4.0:
                assert abs(x["move_eur"]) <= st.r.max_step_eur + 0.01


def test_every_product_has_md61_and_pull_targets(game):
    for day in (1, 6, 18, 33):
        st = GameState(game.own(), Settings(), replay_day=day)
        pp = engine.purchase_plan(st)
        if day < 45:
            assert all(x["md61_target"] > 0 for x in pp["rows"]), day
        for g in engine.transfer_plan(st)["grid"]:
            for r in REGION_KEYS:
                assert g[r] >= ORDER_SIZE[g["product"]], (day, g["name"], r)


def test_storage_trim_keeps_the_mix(game):
    st = GameState(game.own(), Settings(), replay_day=24)
    pp = engine.purchase_plan(st)
    assert pp["projected_peak_stock"] <= st.s.logistics.storage_free + 6
    if pp["trimmed_to_fit_storage"]:
        assert len(pp["trimmed_to_fit_storage"]) >= 2        # shared out, not one product cut to zero


def test_pull_targets_stay_stable_until_demand_moves(game):
    s = Settings()
    st = GameState(game.own(), s, replay_day=20)
    plan = engine.transfer_plan(st, current={})
    near = {f"{g['product']}|{r}": int(round(g[f"{r}_new"] * 1.1)) for g in plan["grid"] for r in REGION_KEYS}
    p2 = engine.transfer_plan(st, current=near)
    assert p2["changes_to_type"] == 0 and all(g[r] == near[f"{g['product']}|{r}"] for g in p2["grid"] for r in REGION_KEYS)
    far = {k: max(1, v // 3) for k, v in near.items()}
    assert engine.transfer_plan(st, current=far)["changes_to_type"] > 0


def test_central_sales_advice(game):
    st = GameState(game.own(), Settings(), replay_day=10)
    cs = engine.central_sales_advice(st)
    assert cs["advice"].startswith("ON") and cs["min_qty"] >= 100
    s = Settings()
    s.disruptions = [{"type": "hub_gridlock"}]
    assert engine.central_sales_advice(GameState(game.own(), s, replay_day=10))["advice"] == "OFF"


def test_planner_runs_and_reports(game):
    st = GameState(game.own(), Settings(), replay_day=12)
    dp = planner.demand_plan(st)
    assert len(dp["products"]) == 6 and dp["capacity"]["peak_after_next_po"] > 0
    rows = dp["policies"]["rows"]
    assert rows and any(r["current"] for r in rows) and all(r["profit"] == r["profit"] for r in rows)
    assert {m["margin_eur"] for m in dp["margins"]} >= {5.5, 6.5, 8.0}


def test_game_review_on_the_all_teams_demo():
    f = ExcelSource(ROOT_SAMPLES / "demo_game_ALL_TEAMS_breach.xlsx").load()
    rv = review.review(f, load_settings(), "C")
    assert len(rv["teams"]) >= 3 and rv["lessons"]
    assert all({"team", "profit", "units"} <= set(t) for t in rv["teams"])


def test_carbon_tax_is_detected_from_the_feed():
    """Carbon postings (€) ÷ kg per round = the tax actually charged (rehearsals: 0.10, 0.10, 0.15 ...)."""
    f = ExcelSource(ROOT_SAMPLES / "demo_game_team_C.xlsx").load()
    ce = f["Carbon_Emissions"]
    kgcol = next(c for c in ("TOTAL_CO2E_EMISSIONS", "TOTAL_CO2_EMISSIONS") if c in ce)
    rnd = ce["SIM_ROUND"] if "SIM_ROUND" in ce else (ce["SIM_ELAPSED_STEPS"] - 1) // 10 + 1
    kg = ce.assign(r=rnd).groupby("r")[kgcol].sum()
    rows = [{"COMPANY_CODE": "C5", "SIM_ROUND": int(r), "SIM_STEP": 10, "SIM_ELAPSED_STEPS": int(r) * 10,
             "GL_ACCOUNT_NAME": "Operation Carbon Emissions", "FS_LEVEL_1": "Income Statement",
             "AMOUNT": float(v) * (0.10 if r <= 2 else 0.15)} for r, v in kg.items()]
    f["Financial_Postings"] = pd.DataFrame(rows)
    st = GameState(f, load_settings())
    tx = st.implied_tax()
    assert tx and abs(tx[1] - 0.10) < 0.005 and all(abs(v - (0.10 if r <= 2 else 0.15)) < 0.005 for r, v in tx.items())


def test_action_plan_gives_numbers(game):
    st = GameState(game.own(), Settings(), replay_day=11)
    ap = engine.action_plan(st)
    assert ap["ZMB1B_pull"]["mode"] == "Pull" and "VK32_prices" in ap
    assert isinstance(ap["MD61_then_MD01_then_ME59N"], (list, str))
