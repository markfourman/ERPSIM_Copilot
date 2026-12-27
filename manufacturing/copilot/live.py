"""Live mode: one tiny question every few seconds ("what is the latest game day?"), the whole game only on a new day.

OData cannot push; it is "fetch", like email. LiveFeed asks for ONE row (the newest Company_Valuation day).
Only when that day changes does it download the tables again. ReplayServer plays a saved game at a chosen pace
and answers the same questions, for practice and tests.
"""
from __future__ import annotations

import io
import math
import struct
import time
import wave
from functools import lru_cache

import pandas as pd

from .odata import REQUIRED, OPTIONAL, cut_to_day

DAY = "SIM_ELAPSED_STEPS"


class LiveFeed:
    def __init__(self, source, clock=time.time):
        self.source, self.clock = source, clock
        self.frames: dict = {}
        self.day = 0
        self.day_seen_at = None
        self.day_times: dict = {}
        self.last_check = self.last_ok = None
        self.error = ""
        self.stats = {"kind": "", "requests": 0, "bytes": 0}

    @property
    def replay(self) -> bool:
        return getattr(self.source, "replay", False)

    def peek(self) -> dict:
        """Before day 1 is over: read the small 'current' tables once (rules, supplier prices, recipes), so the
        day-1 plan uses this game's own conditions."""
        if getattr(self, "_peek", None) is None:
            try:
                self._peek = self.source.load(["Current_Game_Rules", "Current_Suppliers_Prices", "BOM_Changes",
                                               "Current_Pricing_Conditions"]) if not self.replay else {}
            except Exception:  # noqa: BLE001 - the day-1 plan works without it
                self._peek = {}
        return self._peek

    def reset(self):
        self.frames, self.day, self.last_check, self.day_times = {}, 0, None, {}

    def day_length(self, default: float = 60.0):
        if self.replay and hasattr(self.source, "seconds_per_day"):
            return float(self.source.seconds_per_day), "practice pace"
        days = sorted(self.day_times)
        gaps = sorted(g for g in (self.day_times[b] - self.day_times[a] for a, b in zip(days, days[1:]) if b == a + 1) if 5 <= g <= 900)
        if len(gaps) >= 2:
            return float(gaps[len(gaps) // 2]), f"measured over {len(gaps)} days"
        return float(default), "your setting (measuring…)"

    def seconds_left(self, default: float = 60.0):
        if self.replay and hasattr(self.source, "seconds_to_next_day"):
            return self.source.seconds_to_next_day()
        if self.day_seen_at is None:
            return None
        return max(0.0, self.day_length(default)[0] - (self.clock() - self.day_seen_at))

    def check(self, min_interval: float = 0.0) -> bool:
        """True when new data arrived (first download or a new game day). Raises on connection problems."""
        now = self.clock()
        if self.last_check is not None and now - self.last_check < min_interval:
            return False
        self.last_check = now
        try:
            latest = self.source.latest()
            changed = False
            if latest and (not self.frames or latest != self.day):
                r0, b0 = getattr(self.source, "requests", 0), getattr(self.source, "bytes", 0)
                self.frames = self.source.load()
                cv = self.frames.get("Company_Valuation")
                self.day = int(cv[DAY].max()) if cv is not None and not cv.empty else int(latest)
                self.day_seen_at = now
                self.day_times[self.day] = now
                self.stats = {"kind": "new day", "requests": getattr(self.source, "requests", 0) - r0,
                              "bytes": getattr(self.source, "bytes", 0) - b0}
                changed = True
        except Exception as e:
            self.error = f"{type(e).__name__}: {e}"[:300]
            raise
        self.error, self.last_ok = "", now
        return changed


class ReplayServer:
    """A saved game played back in real time."""
    replay = True

    def __init__(self, frames: dict, start_day: int = 1, seconds_per_day: float = 45.0, clock=time.time):
        self.all = frames
        cv = frames.get("Company_Valuation")
        self.last_day = int(cv[DAY].max()) if cv is not None and not cv.empty else 0
        self.start_day = max(1, min(int(start_day), self.last_day or 1))
        self.seconds_per_day = max(0.01, float(seconds_per_day))
        self.clock, self.t0 = clock, clock()
        self.requests = self.bytes = 0

    def today(self) -> int:
        if not self.last_day:
            return 0
        return min(self.last_day, self.start_day + int((self.clock() - self.t0) / self.seconds_per_day))

    def seconds_to_next_day(self):
        if self.today() >= self.last_day:
            return None
        return self.seconds_per_day - ((self.clock() - self.t0) % self.seconds_per_day)

    def latest(self):
        self.requests += 1
        self.bytes += 30
        return self.today() or None

    def load(self) -> dict:
        out = cut_to_day({t: self.all.get(t) for t in REQUIRED + OPTIONAL}, self.today())
        for df in out.values():
            self.requests += 1
            self.bytes += len(df.to_json(orient="records")) if df is not None and not df.empty else 30
        return {k: (v.copy() if v is not None else pd.DataFrame()) for k, v in out.items()}


@lru_cache(maxsize=1)
def alert_sound() -> bytes:
    rate, out = 22050, bytearray()
    for freq in (880, 1320):
        n = int(rate * 0.16)
        for i in range(n):
            fade = min(1.0, i / 300, (n - i) / 600)
            out += struct.pack("<h", int(11000 * fade * math.sin(2 * math.pi * freq * i / rate)))
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate); w.writeframes(bytes(out))
    return buf.getvalue()
