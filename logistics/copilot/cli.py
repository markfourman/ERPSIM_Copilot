"""Terminal use.

  python -m copilot.cli --replay sample_data/demo_game_team_C.xlsx --day 12 --dry-run   # every tool, no AI
  python -m copilot.cli --replay sample_data/demo_game_team_C.xlsx --day 12 --report    # today's status report
  python -m copilot.cli --watch                                    # live: the to-do list as each day arrives
  python -m copilot.cli --replay my_game.xlsx --watch --day 2 --seconds-per-day 5       # practise on a saved game
  python -m copilot.cli --metadata                                 # save the live feed's $metadata (column map)
  python -m copilot.cli "Should we order today?"                  # one question to the AI (needs the key)
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

from . import engine
from .config import load_settings
from .engine import TOOLS
from .live import LiveFeed, ReplayServer
from .memory import load_history, load_notes
from .model import GameState
from .odata import ExcelSource, ODataSource, cut_to_day, metadata_tables
from .report import status_report


def make_state_provider(settings, replay=None, day=None):
    dpr = settings.rules.days_per_round
    if replay:
        frames = ExcelSource(replay).load()
        if day:
            frames = cut_to_day(frames, day, dpr)
        return lambda: GameState(frames, settings, replay_day=day)
    feed = LiveFeed(ODataSource(settings.odata_url, settings.odata_user, settings.odata_password, days_per_round=dpr))

    def get_state():
        feed.check(min_interval=5)
        return GameState(feed.frames, settings)
    return get_state


def watch(s, a):
    dpr = s.rules.days_per_round
    if a.replay:
        source = ReplayServer(ExcelSource(a.replay).load(), start_day=a.day or 1, seconds_per_day=a.seconds_per_day,
                              days_per_round=dpr)
        every = min(a.every, max(0.05, a.seconds_per_day / 3))
    else:
        source = ODataSource(s.odata_url, s.odata_user, s.odata_password, days_per_round=dpr)
        every = a.every
    feed = LiveFeed(source)
    brief = None
    if a.brief and s.has_chat_key():
        from .agent import daily_brief as brief
    print("Watching the game. Ctrl + C to stop.")
    try:
        while True:
            try:
                new = feed.check()
            except Exception as e:
                print(f"{time.strftime('%H:%M:%S')}  can't reach the game server: {e}. Retrying.")
                new = False
            if new and feed.frames:
                st = GameState(feed.frames, s, replay_day=feed.day if feed.replay else None)
                snap = engine.snapshot(st)
                alerts = engine.daily_alerts(st)
                print(f"\n{time.strftime('%H:%M:%S')}  Day {st.day} (round {st.round}, day {st.day_in_round}) · "
                      f"{feed.stats['kind']}: {feed.stats['requests']} requests, {feed.stats['bytes'] / 1000:,.0f} KB")
                line = engine.brief_line(alerts, st.day)
                if brief:
                    ai, why = brief(s, engine.brief_facts(st, snap, alerts))
                    line = ai or f"{line}  ({why})"
                print("  " + line)
                for al in alerts:
                    print(f"  [{al['level']:>5}] {al['text']}")
                if st.day >= s.rules.rounds * dpr or (a.until and st.day >= a.until):
                    break
            time.sleep(every)
    except KeyboardInterrupt:
        pass


def main():
    ap = argparse.ArgumentParser(description="ERPsim Co-pilot (Logistics Sustainability)")
    ap.add_argument("question", nargs="*", help="ask one question and exit")
    ap.add_argument("--config", default=None)
    ap.add_argument("--replay", help="saved game workbook (one sheet per OData table)")
    ap.add_argument("--day", type=int, help="replay day; with --watch, the day to start on")
    ap.add_argument("--dry-run", action="store_true", help="print every engine tool, no AI call")
    ap.add_argument("--report", action="store_true", help="print today's status report")
    ap.add_argument("--watch", action="store_true", help="print the to-do list as each new game day arrives")
    ap.add_argument("--every", type=float, default=5)
    ap.add_argument("--seconds-per-day", type=float, default=60)
    ap.add_argument("--until", type=int)
    ap.add_argument("--brief", action="store_true", help="--watch: add a one-line AI brief each day (needs the key)")
    ap.add_argument("--metadata", action="store_true", help="save the live feed's $metadata and list its tables")
    ap.add_argument("--test-ai", action="store_true", help="check the Gemini key and find a model that answers")
    a = ap.parse_args()
    s = load_settings(a.config)
    if a.test_ai:
        from .agent import test_ai

        r = test_ai(s)
        print(f"Key found: {r.get('key_found')} · type: {r.get('key_type', '-')}")
        if r.get("warning"):
            print("WARNING:", r["warning"])
        if r.get("models_visible"):
            print("Flash models this key can see:", ", ".join(r["models_visible"]))
        for t in r["tried"]:
            print(f"  {t['model']}: " + (f"OK ({t.get('reply')})" if t["ok"] else f"failed - {t['error']}"))
        if r.get("key_problem"):
            print(r["key_problem"])
        if r["working"]:
            tip = "" if r["working"] == r["chosen_model"] else f"  ->  add COPILOT_MODEL={r['working']} to .env"
            print(f"WORKING MODEL: {r['working']}{tip}")
        else:
            print("No model answered. See docs/TROUBLESHOOTING.md (The Ask tab).")
        return
    if a.metadata:
        src = ODataSource(s.odata_url, s.odata_user, s.odata_password)
        xml = src.metadata()
        out = Path("history") / f"metadata_{time.strftime('%Y%m%d_%H%M')}.xml"
        out.parent.mkdir(exist_ok=True)
        out.write_text(xml, encoding="utf-8")
        print(f"Saved {out}")
        for name, cols in metadata_tables(xml).items():
            print(f"  {name}: {', '.join(cols)}")
        return
    if a.watch:
        watch(s, a)
        return
    get_state = make_state_provider(s, a.replay, a.day)
    if a.report:
        print(status_report(get_state()))
        return
    if a.dry_run:
        st = get_state()
        for name, (fn, _) in TOOLS.items():
            print(f"\n===== {name} =====")
            print(json.dumps(fn(st), indent=1, ensure_ascii=False, default=str)[:3000])
        return
    if not s.has_chat_key():
        raise SystemExit(f"Add {s.chat_key_name()} to .env (see README), or use --dry-run / --report.")
    from .agent import Copilot

    bot = Copilot(s, get_state, load_notes(s.memory_dir), load_history(s.history_dir, s))
    if a.question:
        print(bot.ask(" ".join(a.question))["answer"])
        return
    print("ERPsim Co-pilot. Ask a question (empty line to quit).")
    while True:
        q = input("\n> ").strip()
        if not q:
            break
        print(bot.ask(q)["answer"])


if __name__ == "__main__":
    main()
