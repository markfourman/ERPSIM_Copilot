"""What we typed in SAP that the OData feed may not show yet, plus a few remembered choices.

The feed lags the game: a PO placed now can take a while to appear. Without a record, the co-pilot keeps asking for
it and you end up with extra small POs (games 3 and 4, Nov 27). So the app keeps a small JSON file per team in
history/:

- pos: POs you marked as placed ({"day", "qty": {product: units}, "vendor"}); counted as on order until the feed
  shows them (model.GameState.pending_pos).
- actions: every "I typed this" click ({"day", "kind", "at"}), to count changes per game day: two price changes in
  one day undo each other before you can see what the first did.
- disruptions: the disruptions you ticked in a live/practice game, so a restart doesn't lose them. The demo file's
  sample disruptions are never saved here and never carried into a live game.
- ui: display choices (dark mode).
"""
from __future__ import annotations

import json
import time
from pathlib import Path

EMPTY = {"pos": [], "actions": [], "disruptions": {}, "game_key": "", "last_day": 0}


def _path(history_dir: Path, team: str) -> Path:
    return Path(history_dir) / f"pending_team{(team or 'C').upper()[:1]}.json"


def load(history_dir: Path, team: str) -> dict:
    try:
        data = json.loads(_path(history_dir, team).read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001 - no file yet / unreadable
        data = {}
    out = {k: (list(v) if isinstance(v, list) else dict(v) if isinstance(v, dict) else v) for k, v in EMPTY.items()}
    for k in out:
        if isinstance(data.get(k), type(out[k])):
            out[k] = data[k]
    return out


def save(history_dir: Path, team: str, data: dict) -> None:
    p = _path(history_dir, team)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, indent=1), encoding="utf-8")


def start_game(data: dict, game_key: str) -> dict:
    """A different game (new feed URL or a restarted game) starts with a clean ledger."""
    if data.get("game_key") != game_key:
        data = {k: (list(v) if isinstance(v, list) else dict(v) if isinstance(v, dict) else v) for k, v in EMPTY.items()}
        data["game_key"] = game_key
    return data


def add_po(data: dict, day: int, qty: dict, vendor: str = "V04") -> dict:
    data.setdefault("pos", []).append({"day": int(day), "qty": {k: int(v) for k, v in qty.items() if v and v > 0},
                                       "vendor": vendor, "at": time.strftime("%H:%M:%S")})
    data["pos"] = data["pos"][-20:]
    return add_action(data, day, "PO")


def add_action(data: dict, day: int, kind: str) -> dict:
    data.setdefault("actions", []).append({"day": int(day), "kind": kind, "at": time.strftime("%H:%M:%S")})
    data["actions"] = data["actions"][-200:]
    return data


def actions_on(data: dict, day: int) -> list:
    return [a for a in data.get("actions", []) if int(a.get("day", -1)) == int(day)]


def repeats_today(data: dict, day: int) -> list:
    """Kinds of change made more than once in the same game day."""
    kinds = [a["kind"] for a in actions_on(data, day)]
    return sorted({k for k in kinds if kinds.count(k) > 1})


# ---------------------------------------------------------------- display choices (one file, not per team)
def load_ui(history_dir: Path) -> dict:
    try:
        return json.loads((Path(history_dir) / "ui_prefs.json").read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {}


def save_ui(history_dir: Path, prefs: dict) -> None:
    p = Path(history_dir) / "ui_prefs.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(prefs, indent=1), encoding="utf-8")
