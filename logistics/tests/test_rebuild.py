"""The Nov 27 rebuild: rules learned from games 3 and 4 (real exports in history/, Team C).  Run:  pytest -q"""
from pathlib import Path

import pytest

from copilot import engine, ledger, review
from copilot.config import Settings, load_settings
from copilot.model import GameState
from copilot.odata import ExcelSource, cut_to_day

HIST = Path(__file__).resolve().parents[1] / "history"
G3, G4 = HIST / "game3_nov27_am.xlsx", HIST / "game4_nov27_pm.xlsx"
need = pytest.mark.skipif(not (G3.exists() and G4.exists()), reason="game 3/4 exports not in history/")


@pytest.fixture(scope="module")
def g4():
    return ExcelSource(G4).load() if G4.exists() else None


@pytest.fixture(scope="module")
def g3():
    return ExcelSource(G3).load() if G3.exists() else None


def at(frames, day, **pending):
    s = load_settings()
    s.rules.team = "C"
    if pending:
        s.pending = pending
    return GameState(cut_to_day(frames, day, 10), s, replay_day=day)


def test_defaults_are_team_c_and_dec1_market_numbers():
    s = Settings()
    assert s.rules.team == "C" and s.team_code == "CC"
    # Dec 1 market (World Practice and the evening game): -0.21 per €1, best flat margin ≈ €4.75 -> €5
    assert s.rules.po_cycle_days == 4 and abs(s.rules.eur_sensitivity - 0.21) < 1e-9 and s.rules.target_margin_eur == 5.0
    assert s.rules.auto_detect is True


def test_price_severity_thresholds():
    assert engine.price_severity(80.0, 90.0, 84.0) == "critical"          # below cost
    assert engine.price_severity(95.0, 90.0, 84.0) == "high"              # > €2 off target
    assert engine.price_severity(91.0, 90.0, 84.0) == "medium"
    assert engine.price_severity(90.3, 90.0, 84.0) == "ok"


def test_ledger_round_trip(tmp_path):
    d = ledger.start_game(ledger.load(tmp_path, "C"), "live|x|C_1|2026-12-04")
    d = ledger.add_po(d, 5, {"T01": 900, "T03": 0}, "V04")
    d = ledger.add_action(d, 5, "VK32")
    d = ledger.add_action(d, 5, "VK32")
    ledger.save(tmp_path, "C", d)
    back = ledger.load(tmp_path, "C")
    assert back["pos"][0]["qty"] == {"T01": 900} and ledger.repeats_today(back, 5) == ["VK32"]
    assert ledger.start_game(back, "another game")["pos"] == []


@need
def test_a_delivery_landing_today_counts_as_stock(g4):
    """Game 4 day 38: the 2,320-unit Milk PO landed; the old plan saw it as neither stock nor on order."""
    st, nxt = at(g4, 38), at(g4, 39)
    assert abs(st.stock_now() - nxt.opening()) < 1 and abs(st.stock_now(key="T01") - nxt.opening(key="T01")) < 1
    assert not st._receipts_in_same_day_opening


@need
def test_a_po_marked_placed_counts_and_locks(g4):
    base = engine.purchase_plan(at(g4, 23))
    assert base["status"] == "order" and base["units_total"] > 600
    st = at(g4, 23, pos=[{"day": 23, "qty": {x["product"]: x["order_qty"] for x in base["rows"]}, "vendor": "V04"}])
    pp = engine.purchase_plan(st)
    assert pp["status"] == "locked" and not pp["order_today"]
    assert st.on_order("T03") >= base["rows"][2]["order_qty"]


@need
def test_bring_forward_is_one_full_order_not_a_small_one(g4):
    pp = engine.purchase_plan(at(g4, 16))
    assert pp["status"] == "bring_forward" and pp["order_today"]
    assert sum(1 for x in pp["rows"] if x["order_qty"] > 0) >= 3 and pp["units_total"] >= 300


@need
def test_no_po_after_the_last_useful_day(g4):
    pp = engine.purchase_plan(at(g4, 47))
    assert pp["status"] == "no_more" and not pp["order_today"]


@need
def test_vendor_check_and_mistakes_flag_v08(g4):
    vc = engine.vendor_check(at(g4, 15))
    assert vc and vc[0]["vendor"] == "V08" and vc[0]["extra_eur"] > 1000
    mk = engine.mistakes(at(g4, 50))
    keys = {m["key"]: m for m in mk["items"]}
    assert keys["v08"]["severity"] == "critical" and 4000 < keys["v08"]["eur"] < 6500
    assert keys["empty_dist"]["count"] >= 100 and keys["small_trucks"]["count"] >= 20
    assert all(m["severity"] in ("critical", "high", "medium", "low") for m in mk["items"])


@need
def test_regions_empty_while_main_has_stock_are_flagged(g4):
    tp = engine.transfer_plan(at(g4, 36))
    assert tp["empty_while_main_has_it"] and all(e["main_stock"] > 0 for e in tp["empty_while_main_has_it"])
    assert set(tp["next_truck_units"]) == {"North", "South", "West"}


@need
def test_day_two_level_stays_sane_and_no_storage_raise(g4):
    st = at(g4, 2)
    assert st.demand_model.level < 1.6 and engine.target_prices(st)["capacity_raise_eur"] == 0.0


@need
def test_day_fifty_truck_is_flagged(g3):
    """Game 3: trucks ran on even days at the end, so one ran on day 50 with 2,071 units that couldn't sell."""
    tp = engine.transfer_plan(at(g3, 49))
    assert tp["next_truck_day"] == 50 and "can't sell" in tp["end_game_note"]


@need
def test_compare_games_lines_up_team_c(g3, g4):
    rows = review.compare_games({"Game 3": g3, "Game 4": g4}, load_settings(), "C")
    assert [r["rank"] for r in rows] == [1, 3] and rows[1]["v08_unit_pct"] > 25
