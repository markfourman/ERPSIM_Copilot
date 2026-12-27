"""Smoke tests: the web app runs on the demo games without errors (no live connection, no AI)."""
from pathlib import Path

import pytest

testing = pytest.importorskip("streamlit.testing.v1")
ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(autouse=True)
def keep_ui_prefs():
    """The dark-mode test clicks the toggle; put the user's saved display choice back afterwards."""
    f = ROOT / "history" / "ui_prefs.json"
    before = f.read_bytes() if f.exists() else None
    yield
    if before is not None:
        f.write_bytes(before)
    elif f.exists():
        f.write_text('{"dark": false}', encoding="utf-8")


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    # Empty values win over .env (python-dotenv never overrides a variable that is already set).
    for k in ("ERPSIM_ODATA_URL", "ERPSIM_USER", "ERPSIM_PASSWORD", "GEMINI_API_KEY", "GOOGLE_API_KEY",
              "ANTHROPIC_API_KEY"):
        monkeypatch.setenv(k, "")


def run_app(**widgets):
    at = testing.AppTest.from_file(str(ROOT / "app.py"), default_timeout=180)
    at.run()
    for key, value in widgets.items():
        at.selectbox(key=key).set_value(value)
        at.run()
    return at


def no_tab_errors(at):
    return not any("hit a problem" in str(e.value) for e in at.error)


def test_demo_game_runs():
    at = run_app(pick_pick="sample_data/demo_game_team_C.xlsx")
    assert not at.exception and no_tab_errors(at)
    assert any("SIMULATED" in m.value for m in at.markdown) or any("SIMULATED" in str(c.value) for c in at.caption)


def test_real_game_runs_and_demo_disruptions_never_carry_over():
    """Nov 27: the demo's sample disruptions stayed ticked after switching games."""
    at = run_app(pick_pick="sample_data/demo_game_team_C.xlsx")
    assert at.session_state["dis"]                       # the demo shows its sample disruptions
    real = ROOT / "history" / "game4_nov27_pm.xlsx"
    if not real.exists():
        pytest.skip("history/game4_nov27_pm.xlsx not here")
    at.selectbox(key="pick_pick").set_value("history/game4_nov27_pm.xlsx")
    at.run()
    assert not at.exception and no_tab_errors(at)
    assert at.session_state["dis"] == {}
    assert any("Do now" in m.value for m in at.markdown)
    assert any("Bought 4,296 units from V08" in m.value for m in at.markdown)      # the Mistakes tab


def test_team_letter_defaults_to_c_even_if_settings_say_e(monkeypatch):
    """Nov 27: .env.example and config.example.yaml used to say team E (the Manufacturing letter)."""
    monkeypatch.setenv("ERPSIM_TEAM", "E")
    f = ROOT / "history" / "ui_prefs.json"
    if f.exists():
        f.write_text("{}", encoding="utf-8")
    at = run_app(pick_pick="sample_data/demo_game_team_C.xlsx")
    assert not at.exception and at.text_input[0].value == "C"


def test_dark_mode_toggle_runs():
    at = run_app(pick_pick="sample_data/demo_game_team_C.xlsx")
    at.toggle(key="dark_toggle").set_value(True)
    at.run()
    assert not at.exception and at.session_state["dark"] is True


def test_breach_demo_runs():
    at = run_app(pick_pick="sample_data/demo_game_ALL_TEAMS_breach.xlsx")
    assert not at.exception and no_tab_errors(at)


def test_day_one_plan_shows_before_any_sales():
    """Nov 27: the app said 'Connected. Waiting…' on day 1 and the first PO was guessed (+300 of everything)."""
    real = ROOT / "history" / "game4_nov27_pm.xlsx"
    if not real.exists():
        pytest.skip("history/game4_nov27_pm.xlsx not here")
    at = run_app(pick_pick="history/game4_nov27_pm.xlsx")
    next(s for s in at.slider if s.label == "Replay day").set_value(1)
    at.run()
    assert not at.exception
    assert any("Day 1 plan" in m.value for m in at.markdown)
    assert any("VENDOR V04" in m.value for m in at.markdown)
    assert any("Copy for VK32 and MD61" in m.value for m in at.markdown)
    assert not any("Do now" in m.value for m in at.markdown)


def test_live_waiting_screen_shows_day_one_plan_and_logs_the_po(monkeypatch):
    import json
    import copilot.live as live
    monkeypatch.setenv("ERPSIM_ODATA_URL", "https://example.invalid/odata/601")
    monkeypatch.setenv("ERPSIM_USER", "C_1")
    monkeypatch.setenv("ERPSIM_PASSWORD", "x")
    monkeypatch.setattr(live.LiveFeed, "check", lambda self, *a, **k: None)
    pend = ROOT / "history" / "pending_teamC.json"
    before = pend.read_bytes() if pend.exists() else None
    try:
        at = testing.AppTest.from_file(str(ROOT / "app.py"), default_timeout=180)
        at.run()
        assert not at.exception
        assert any("Day 1 plan" in m.value for m in at.markdown)
        at.button(key="d1_po").click()
        at.run()
        assert not at.exception
        pos = json.loads(pend.read_text(encoding="utf-8"))["pos"]
        assert pos and pos[-1]["day"] == 1 and pos[-1]["vendor"] == "V04"
    finally:
        if before is not None:
            pend.write_bytes(before)
        elif pend.exists():
            pend.unlink()


def test_dec1_evening_overview_disruptions_and_breach_summary_run():
    """Dec 1 evening: the four disruptions show as chips without typing, and the new tabs draw without errors."""
    real = ROOT / "history" / "dec1_evening_disruptions.xlsx"
    if not real.exists():
        pytest.skip("history/dec1_evening_disruptions.xlsx not here")
    at = run_app(pick_pick="history/dec1_evening_disruptions.xlsx")
    for ti in at.text_input:
        if ti.label == "Team letter":
            ti.set_value("A")
    at.run()
    for sl in at.slider:
        if sl.label == "Replay day":
            sl.set_value(36)                       # after the day-31 V08 hit
    at.run()
    assert not at.exception and no_tab_errors(at)
    md = " ".join(m.value for m in at.markdown)
    assert "Disruptions in force" in md and "Supplier Disruption at V08" in md and "Cold Spell on Milk &amp; Yoghurt" in md
    assert "class='bign'" in md and "class='takeaway'" in md
