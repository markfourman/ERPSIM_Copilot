"""Disruptions found in the feed by themselves (detect.py), on real exports.  Run:  pytest -q

Dec 1 evening (Team A, all six teams in the export): Hub Gridlock from day 1, Cold Spell on Milk & Yoghurt from
day 12, Carbon Decree from round 3, Supplier Disruption at V08 from day 31. Dec 1 World Practice (Team E): Flash
Flood North on day 21. Game 5 (Nov 30): no disruptions.
"""
from pathlib import Path

import pytest

from copilot import competitors, engine, ui
from copilot.config import Settings
from copilot.model import GameState
from copilot.odata import ExcelSource, cut_to_day

HIST = Path(__file__).resolve().parents[1] / "history"
EVE = HIST / "dec1_evening_disruptions.xlsx"
WORLD = HIST / "dec1_world_practice.xlsx"
G5 = HIST / "game5_nov30_pm.xlsx"
need_eve = pytest.mark.skipif(not EVE.exists(), reason="Dec 1 evening export not in history/")

_cache = {}


def frames(path):
    if path not in _cache:
        _cache[path] = ExcelSource(path).load()
    return _cache[path]


def state(path, team, day, disruptions=None):
    s = Settings()
    s.rules.team = team
    s.disruptions = list(disruptions or [])
    return GameState(cut_to_day(frames(path), day, 10), s, replay_day=day)


def found(st):
    return {(e["type"], e.get("vendor")): e for e in st.detected["found"]}


@need_eve
def test_evening_game_all_four_disruptions_on_their_first_day():
    f = found(state(EVE, "A", 50))
    assert f[("hub_gridlock", None)]["round"] == 1 and f[("hub_gridlock", None)]["day"] == 1
    cold = f[("cold_spell", None)]
    assert cold["products"] == ["T01", "T03"] and cold["round"] == 2 and cold["day"] == 12 and cold["kg_unit"] == 5.0
    dec = f[("carbon_decree", None)]
    assert dec["round"] == 3 and dec["sure"]
    sup = f[("supplier", "V08")]
    assert sup["round"] == 4 and sup["day"] == 31 and sup["kg_unit"] == 5.0 and sup["kg_po"] == 400
    assert not any(t == "flash_flood" for t, _ in f)


@need_eve
def test_nothing_is_found_before_it_happens():
    f = found(state(EVE, "A", 11))
    assert ("cold_spell", None) not in f and ("carbon_decree", None) not in f and ("supplier", "V08") not in f
    f22 = found(state(EVE, "A", 22))                  # decree day 21: energy shows it before the first bill
    assert f22[("carbon_decree", None)]["round"] == 3 and not f22[("carbon_decree", None)]["sure"]


@need_eve
def test_measured_carbon_replaces_the_textbook_values():
    st = state(EVE, "A", 31)
    assert st.p.unit_kg["V08"]["T01"] == pytest.approx(10.8) and st.p.unit_kg["V08"]["T02"] == pytest.approx(5.8)
    assert st.p.po_kg["V08"] == pytest.approx(900) and st.p.transfer_kg == pytest.approx(150)
    assert st.p.unit_kg["V04"]["T01"] == pytest.approx(6.2)      # Cold Spell on every supplier


@need_eve
def test_carbon_decree_is_never_counted_twice():
    st = state(EVE, "A", 36)                          # round 4 billed on day 35: €0.25 + €0.20 decree
    assert st.p.tax == pytest.approx(0.45)
    assert st.implied_tax()[3] == pytest.approx(0.40) and st.implied_tax()[4] == pytest.approx(0.45)
    st31 = state(EVE, "A", 31)                        # not billed yet: schedule + decree
    assert st31.p.tax == pytest.approx(0.45)


@need_eve
def test_new_disruption_goes_to_the_top_of_the_todo_list():
    al = engine.daily_alerts(state(EVE, "A", 31))
    new = [a for a in al if a["key"].startswith("new:supplier")]
    assert new and new[0]["level"] == "act" and "V08" in new[0]["text"]


@need_eve
def test_a_typed_disruption_wins_and_a_clash_is_shown():
    st = state(EVE, "A", 20, disruptions=[{"type": "cold_spell", "round": 2, "products": ["T01", "T02"]}])
    assert not any(e["type"] == "cold_spell" for e in st.auto)
    assert st.clashes and "Milk & Yoghurt" in st.clashes[0]


@need_eve
def test_valuation_explainer_calls_the_day_35_bill_a_real_loss():
    ve = engine.valuation_explain(state(EVE, "A", 35))
    assert ve["unusual"] and ve["biggest"]["activity"].startswith("Products purchased (V08)")
    assert 8000 <= ve["bill_eur"] <= 9500 and "real loss" in ve["text"]
    assert not engine.valuation_explain(state(EVE, "A", 30))["unusual"]


@need_eve
def test_disruption_costs_match_the_hand_count():
    dc = engine.disruption_costs(state(EVE, "A", 50))
    rows = {r["disruption"]: r["eur"] for r in dc["rows"]}
    assert rows == {"Carbon Decree": 6271, "Cold Spell": 2381, "Supplier Disruption": 2311, "Hub Gridlock": 770}
    assert dc["carbon_tax_paid"] == 18046 and dc["total_final_valuation_eur"] == pytest.approx(187728, abs=50)


@need_eve
def test_breach_summary_is_short_and_skips_teams_that_never_played():
    sm = competitors.summary(state(EVE, "A", 50))
    assert sm["our_rank"] == 1 and sm["inactive"] == ["C", "E"] and sm["active"] == 4
    a = next(c for c in sm["cards"] if c["ours"])
    assert a["carbon_tax"] == 18046 and a["kg_per_unit"] == pytest.approx(5.91)
    assert len(sm["todo"]) <= 4


@need_eve
def test_overview_numbers():
    ov = engine.overview(state(EVE, "A", 50))
    assert ov["kpis"]["carbon_tax_paid"] == 18046 and ov["kpis"]["kg_per_unit"] == pytest.approx(5.91)
    worst = min(ov["profit_by_day"], key=lambda r: r["profit"])
    assert worst["day"] == 35 and worst["profit"] == pytest.approx(-8639, abs=1)
    assert sum(r["units"] for r in ov["by_region"]) == 9452


@pytest.mark.skipif(not WORLD.exists(), reason="Dec 1 World Practice export not in history/")
def test_world_practice_flood_north_day_21():
    f = found(state(WORLD, "E", 22))
    fl = f[("flash_flood", None)]
    assert fl["day"] == 21 and fl["warehouse"] == "03N" and fl["eur"] == 39820
    assert not any(t in ("hub_gridlock", "cold_spell", "carbon_decree", "supplier") for t, _ in f)


@pytest.mark.skipif(not G5.exists(), reason="game 5 export not in history/")
def test_game5_has_no_disruptions():
    f = found(state(G5, "A", 50))
    assert set(t for t, _ in f) <= {"data_breach"}    # the export shows every team; nothing else


def test_short_numbers():
    assert ui.short_eur(880895.2) == "€881K" and ui.short_eur(-8639) == "−€8.6K" and ui.short_eur(1036791) == "€1.04M"
    assert ui.short_eur(850) == "€850" and ui.short_eur(None) == "—" and ui.short_eur(1500, signed=True) == "+€1.5K"
