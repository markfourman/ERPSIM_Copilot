"""Small remembered things in history/: display choice (dark mode) and the decision log (what you typed, when)."""
from __future__ import annotations

import json
import time
from pathlib import Path


def _read(p: Path) -> dict:
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001 - no file yet / unreadable
        return {}


def _write(p: Path, data) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, indent=1), encoding="utf-8")


def load_ui(history_dir: Path) -> dict:
    return _read(Path(history_dir) / "ui_prefs.json")


def save_ui(history_dir: Path, prefs: dict) -> None:
    _write(Path(history_dir) / "ui_prefs.json", prefs)


def load_log(history_dir: Path) -> list:
    d = _read(Path(history_dir) / "decision_log.json")
    return d.get("entries", []) if isinstance(d, dict) else []


def add_entry(history_dir: Path, day: int, kind: str, text: str) -> list:
    entries = load_log(history_dir)
    entries.append({"day": int(day), "kind": kind, "text": text, "at": time.strftime("%H:%M:%S")})
    _write(Path(history_dir) / "decision_log.json", {"entries": entries[-500:]})
    return entries


def clear_log(history_dir: Path) -> None:
    _write(Path(history_dir) / "decision_log.json", {"entries": []})


def repeats_today(entries: list, day: int) -> list:
    """Kinds typed more than once on the same game day (two price changes in a day hide each other's effect)."""
    kinds = [e["kind"] for e in entries if e["day"] == day]
    return sorted({k for k in kinds if kinds.count(k) > 1})
