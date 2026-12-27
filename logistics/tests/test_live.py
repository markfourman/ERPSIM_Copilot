"""Live mode on a replayed SIMULATED game: heartbeat, new-day-only downloads.  Run:  pytest -q"""
import pandas as pd
import pytest

from copilot.live import DAILY, LiveFeed, ReplayServer, alert_sound
from copilot.odata import GameDay, clean, cut_to_day, day_filter, query_string
from copilot.simulator import simulate


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


@pytest.fixture(scope="module")
def frames():
    return simulate(seed=3).own()


def same_rows(a, b):
    if a is None or b is None or a.empty or b.empty:
        return (a is None or a.empty) and (b is None or b.empty)
    cols = sorted(a.columns)
    norm = lambda df: df[cols].sort_values(cols).reset_index(drop=True)
    return set(a.columns) == set(b.columns) and norm(a).equals(norm(b))


class SpyServer(ReplayServer):
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.whole = []

    def fetch(self, entity):
        self.whole.append(entity)
        return super().fetch(entity)


def test_new_day_downloads_only_new_rows(frames):
    clock = Clock()
    server = SpyServer(frames, start_day=8, seconds_per_day=10, clock=clock)
    feed = LiveFeed(server, clock=clock)
    assert feed.check() and feed.day == 8 and feed.stats["kind"] == "full download"
    clock.t += 35
    assert feed.check() and feed.day == 11 and feed.stats["kind"] == "new day"
    expected = cut_to_day(frames, 11)
    for t in ("Company_Valuation", "Sales", "Inventory", "Stock_Transfers"):
        assert same_rows(feed.frames[t], expected[t]), t
    for t in DAILY:
        assert t not in server.whole, t


def test_heartbeat_is_throttled(frames):
    clock = Clock()
    server = ReplayServer(frames, start_day=5, seconds_per_day=10, clock=clock)
    feed = LiveFeed(server, clock=clock)
    feed.check()
    asked = server.requests
    clock.t += 2
    assert feed.check(min_interval=5) is False and server.requests == asked


def test_round_and_step_for_ten_day_rounds(frames):
    server = ReplayServer(frames, start_day=23, seconds_per_day=10)
    d = server.latest()
    assert (d.day, int(d.round), int(d.step)) == (23, 3, 3)
    assert GameDay.from_row({"SIM_ROUND": "02", "SIM_STEP": "07"}).day == 17


def test_text_numbers_and_codes():
    df = clean(pd.DataFrame({"QUANTITY": ["950", ""], "STORAGE_LOCATION": ["03", "03N"], "SIM_ROUND": ["01", "02"]}))
    assert df["QUANTITY"].tolist() == [950, 0] and df["STORAGE_LOCATION"].tolist() == ["03", "03N"]
    assert day_filter(GameDay(13, "02", "03")) == "SIM_ROUND eq '02' and SIM_STEP eq '03'"
    assert "%20" in query_string({"$orderby": "SIM_ROUND desc"})


def test_chime_is_a_wav():
    assert alert_sound()[:4] == b"RIFF"
