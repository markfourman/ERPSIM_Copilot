"""Dec 3 practice (we were Team A). Every team's day-1 opening delivery showed 3.7 kg/unit with no disruption: the
app flagged a Cold Spell and a V04 hit on day 1. Real disruptions: V04 hit from day 23, Cold Spell on Milk and Cream,
Hub Gridlock in round 5, Data Breach."""
from pathlib import Path

import pytest

from copilot.config import Settings
from copilot.model import GameState
from copilot.odata import ExcelSource, cut_to_day

F = Path(__file__).resolve().parents[1] / "history" / "dec3_practice_team_a.xlsx"
pytestmark = pytest.mark.skipif(not F.exists(), reason="Dec 3 export not in history/")


def test_no_false_disruption_from_day1_delivery():
    fr = ExcelSource(F).load()
    s = Settings(); s.rules.team = "A"
    early = GameState(cut_to_day(fr, 10, 10), s, replay_day=10)
    assert {e["type"] for e in early.detected["found"]} <= {"data_breach"}
    found = {e["type"]: e for e in GameState(fr, s).detected["found"]}
    assert found["supplier"]["day"] == 23 and found["supplier"]["vendor"] == "V04"
    assert found["cold_spell"]["products"] == ["T01", "T02"]
    assert found["hub_gridlock"]["day"] == 41
