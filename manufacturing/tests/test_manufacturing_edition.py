"""Run:  pytest -q   (new modules: bom, demand, ledger, live)"""
import pandas as pd

from copilot import bom, demand, ledger
from copilot.config import Settings
from copilot.live import LiveFeed, ReplayServer
from copilot.model import GameState
from tests.test_engine import frames


def _state(day=20):
    return GameState(frames(days=day), Settings(), replay_day=day)


def test_recipe_cost_and_saving():
    prices = {"Oats": 1.0, "Wheat": 0.5, "Large Box (1kg)": 0.1, "Large Bag (1kg)": 0.1}
    cost, _ = bom.recipe_cost({"Oats": 0.5, "Wheat": 0.5, "Large Box (1kg)": 1, "Large Bag (1kg)": 1}, prices)
    assert cost == 0.95
    st = _state()
    new = dict(st.s.recipe("1kg Mixed Fruit Muesli"))
    res = bom.analyse(st, "1kg Mixed Fruit Muesli", new, {m: 1.0 for m in new})
    assert res["saving_per_box"] == 0 and res["saving_per_batch"] == 0
    new["Oats"] = new["Oats"] - 0.05
    res = bom.analyse(st, "1kg Mixed Fruit Muesli", new, {m: 1.0 for m in new})
    assert res["saving_per_box"] == 0.05 and res["saving_per_batch"] == 2400


def test_swap_ideas_move_from_dear_to_cheap():
    st = _state()
    prices = {m: 1.0 for m in st.s.recipe("1kg Mixed Fruit Muesli")}
    prices["Nuts"], prices["Oats"] = 5.0, 0.5
    ideas = bom.swap_ideas(st, "1kg Mixed Fruit Muesli", prices=prices)
    assert ideas and "Nuts → Oats" in ideas[0]["move"] and ideas[0]["saving_per_batch"] > 0


def test_demand_checkpoints_and_batches():
    st = _state(20)
    c = demand.checkpoints(st)
    assert c["all"][:4] == [1, 6, 11, 16] and c["next"] == 21
    for row in demand.plan(st)["rows"]:
        if row["md61_number"]:
            assert (row["md61_number"] - st.mrp_base(row["product"])) % 48000 == 0


def test_ledger_log_and_repeats(tmp_path):
    ledger.add_entry(tmp_path, 5, "VK32", "a")
    ledger.add_entry(tmp_path, 5, "VK32", "b")
    ledger.add_entry(tmp_path, 6, "MD61", "c")
    log = ledger.load_log(tmp_path)
    assert len(log) == 3 and ledger.repeats_today(log, 5) == ["VK32"] and ledger.repeats_today(log, 6) == []
    ledger.save_ui(tmp_path, {"dark": True})
    assert ledger.load_ui(tmp_path)["dark"] is True


def test_live_feed_heartbeat_then_new_day_only():
    fr = frames(days=12)
    t = [0.0]
    srv = ReplayServer(fr, start_day=3, seconds_per_day=10, clock=lambda: t[0])
    feed = LiveFeed(srv, clock=lambda: t[0])
    assert feed.check() and feed.day == 3          # first download
    assert not feed.check() and feed.day == 3      # same day: heartbeat only
    t[0] += 25
    assert feed.check() and feed.day == 5
    t[0] += 1000
    assert feed.check() and feed.day == 12 and not feed.check()
